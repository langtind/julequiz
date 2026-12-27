# /// script
# requires-python = ">=3.11"
# dependencies = ["soco", "segno"]
# ///
"""Julequiz: mobilside som spiller klipp på Sonos. Start med: uv run server.py"""

import json
import re
import socket
import subprocess
import threading
import time
import urllib.request
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segno
import soco
from soco.discovery import scan_network
from soco.exceptions import SoCoException
from soco.plugins.sharelink import ShareLinkPlugin

HERE = Path(__file__).parent
CLIPS = HERE / "klipp"
PORT = 8765
MAX_VOLUME = 60
QUIZ = json.loads((HERE / "quiz.json").read_text())

speakers: dict[str, soco.SoCo] = {}
started: set[str] = set()  # høyttalere quizen har spilt på
lock = threading.Lock()
plays = 0  # øker ved hver ny handling, så en gammel autostopp ikke treffer neste sang
live: dict = {}  # det telefonen viser: hvilket spørsmål som spiller, og sekunder igjen
CLIP_SECONDS = 30
LOCAL_SECONDS = 29  # klippene fra Apple er 29,9 sekunder
SOLO_SECONDS = 7  # hver sang i fasiten til miksen
playing: tuple[str, int | None] = ("", None)  # hva som spiller, og hvilket sekund det skal stoppe på
GUESSING = 10  # spørsmål 1–10 spilles før svaret, resten etterpå


def my_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))  # sender ingenting, velger bare nettverkskort
        return s.getsockname()[0]


def find_speakers() -> None:
    # Huset har flere Sonos-systemer; soco.discover() gir bare det første som svarer
    found = scan_network(multi_household=True, scan_timeout=1.0) or set()
    speakers.update({z.player_name: z for z in found if z.is_visible})


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def fetch_preview(track: int, target: Path) -> None:
    with urllib.request.urlopen(f"https://itunes.apple.com/lookup?id={track}&country=NO", timeout=20) as r:
        song = json.load(r)["results"][0]
    with urllib.request.urlopen(song["previewUrl"], timeout=30) as r:
        target.write_bytes(r.read())


def prepare_clips() -> None:
    """Spotify kan verken spille baklengs eller flere sanger samtidig, så de klippene lages på Mac-en."""
    CLIPS.mkdir(exist_ok=True)
    mp3 = ["-map_metadata", "-1", "-ar", "44100", "-b:a", "192k"]
    for n, q in enumerate(QUIZ, 1):
        target, solo = CLIPS / f"{n}-quiz.mp3", CLIPS / f"{n}-svar.mp3"
        tracks = q.get("mix") or ([q["track"]] if q.get("reverse") else [])
        if not tracks or (target.exists() and (solo.exists() or not q.get("mix"))):
            continue
        sources = [CLIPS / f"{n}-{k}.m4a" for k in range(len(tracks))]
        for track, source in zip(tracks, sources, strict=True):
            fetch_preview(track, source)
        inputs = [a for source in sources for a in ("-i", str(source))]
        if q.get("reverse"):
            ffmpeg(*inputs, "-vn", "-af", "areverse,loudnorm=I=-15", *mp3, str(target))
        else:
            count = len(tracks)
            level = "".join(f"[{k}:a]loudnorm=I=-18,aresample=44100[a{k}];" for k in range(count))
            joined = "".join(f"[a{k}]" for k in range(count))
            ffmpeg(*inputs, "-filter_complex", f"{level}{joined}amix=inputs={count}:normalize=0,loudnorm=I=-15[m]", "-map", "[m]", *mp3, str(target))
            # Fasiten: hver sang alene, i samme rekkefølge som i svaret
            level = "".join(f"[{k}:a]atrim=0:{SOLO_SECONDS},afade=t=out:st={SOLO_SECONDS - 0.6}:d=0.6,loudnorm=I=-15,aresample=44100[a{k}];" for k in range(count))
            ffmpeg(*inputs, "-filter_complex", f"{level}{joined}concat=n={count}:v=0:a=1,apad=pad_dur=2[m]", "-map", "[m]", *mp3, str(solo))
        for source in sources:
            source.unlink()


def play_spotify(zone: soco.SoCo, song: dict) -> None:
    """Legger sangen sist i køen og hopper til startstedet uten at introen høres."""
    position = ShareLinkPlugin(zone).add_share_link_to_queue(f"https://open.spotify.com/track/{song['spotify']}")
    group, was_muted = zone.group, zone.group.mute
    group.mute = True
    try:
        zone.play_mode = "NORMAL"
        zone.play_from_queue(position - 1)
        for _ in range(25):
            if zone.get_current_transport_info()["current_transport_state"] == "PLAYING":
                break
            time.sleep(0.2)
        if song["spotify"] not in zone.get_current_track_info()["uri"]:
            zone.stop()
            raise SoCoException("Spotify ville ikke spille dette sporet")
        if song["start"]:
            zone.seek(str(timedelta(seconds=song["start"])))
            time.sleep(0.4)
    finally:
        group.mute = was_muted


def clip_end(song: dict) -> int:
    """Sekundet klippet skal stoppe på: rett før tittelen synges, ellers etter 30 sekunder."""
    end = song["start"] + CLIP_SECONDS
    title = song.get("title_at", 0) - 1
    return min(end, title) if title > song["start"] else end


def follow(zone: soco.SoCo, marker: str, end: int | None, play: int) -> None:
    """Følger posisjonen på høyttaleren: teller ned til end, og merker når musikken er slutt av seg selv."""
    began = time.monotonic()
    while play == plays and time.monotonic() - began < 900:
        try:
            track = zone.get_current_track_info()
            if end is not None and marker in track["uri"]:
                h, m, s = map(int, track["position"].split(":"))
                left = max(0, end - (h * 3600 + m * 60 + s))
                if play == plays:
                    live["left"] = left
                if left == 0:
                    break
            state = zone.get_current_transport_info()["current_transport_state"]
            if time.monotonic() - began > 4 and state not in ("PLAYING", "TRANSITIONING"):
                break
        except (SoCoException, OSError, ValueError):
            pass  # et enkelt nettverksglipp skal ikke avlyse stoppet
        time.sleep(0.3 if end is not None else 1)
    with lock:
        if play == plays:
            if live.get("left") == 0:
                pause(zone)
            live.clear()


def start_following(zone: soco.SoCo) -> None:
    threading.Thread(target=follow, args=(zone, *playing, plays), daemon=True).start()


def pause(zone: soco.SoCo) -> None:
    if zone.get_current_transport_info()["current_transport_state"] in ("PLAYING", "TRANSITIONING"):
        zone.pause()


def coordinator(name: str) -> soco.SoCo:
    zone = speakers[name]
    return zone.group.coordinator if zone.group else zone


def rooms() -> list[dict]:
    """Høyttalerne som svarer, hvilket Sonos-system de hører til og hvem de er gruppert med nå."""
    found = []
    for name, zone in sorted(speakers.items()):
        try:
            socket.create_connection((zone.ip_address, 1400), timeout=1).close()
            found.append({"name": name, "system": zone.household_id, "group": coordinator(name).player_name})
        except (SoCoException, OSError):
            pass  # avslått eller sovende, f.eks. en Roam: resten skal virke likevel
    return found


def choose(names: list[str]) -> None:
    """Grupperer akkurat de valgte høyttalerne, så de spiller synkront."""
    chosen = [speakers[n] for n in names]
    if not chosen or len({z.household_id for z in chosen}) > 1:
        raise ValueError("Høyttalerne må høre til samme Sonos-system")
    lead = coordinator(names[0])
    if lead.player_name not in names:
        lead = chosen[0]
        lead.unjoin()
    members = {z.uid for z in lead.group.members}
    for zone in chosen:
        if zone.uid not in members:
            zone.join(lead)
    wanted = {z.uid for z in chosen}
    for zone in speakers.values():
        if zone.uid in members and zone.uid not in wanted:
            zone.unjoin()


def act(body: dict) -> dict:
    global plays, playing
    kind, name = body["do"], body.get("speaker", "")
    if kind == "find":
        find_speakers()
        return {"speakers": rooms()}
    if kind in ("play", "resume", "stop", "group"):
        plays += 1
        live.clear()
    zone = coordinator(name)
    if kind == "group":
        if zone.uid in started:
            pause(zone)
        choose(body["names"])
        return {"speakers": rooms(), "volume": coordinator(body["names"][0]).group.volume}
    if kind == "play":
        n = int(body["n"])
        song = QUIZ[n - 1]
        live.update(n=n, starting=True)
        started.add(zone.uid)
        special = bool(body.get("reverse"))
        if song.get("mix") or (special and song.get("reverse")):
            clip = f"{n}-{'quiz' if special else 'svar'}.mp3"
            zone.play_uri(f"http://{my_ip()}:{PORT}/klipp/{clip}", title=f"Julequiz, spørsmål {n}")
            playing = clip, LOCAL_SECONDS if special else SOLO_SECONDS * len(song["mix"])
            live["left"] = playing[1]
        else:
            play_spotify(zone, song)
            playing = song["spotify"], clip_end(song) if n <= GUESSING else None
            if n <= GUESSING:
                live["left"] = clip_end(song) - song["start"]
        start_following(zone)
        live.pop("starting", None)
    elif kind == "pause":
        if live:
            plays += 1  # avslutter autostoppet, "continue" starter det igjen
            pause(zone)
            live["paused"] = True
    elif kind == "continue":
        if live.pop("paused", None):
            plays += 1
            zone.play()
            start_following(zone)
    elif kind == "resume":
        if QUIZ[int(body["n"]) - 1]["spotify"] not in zone.get_current_track_info()["uri"]:
            raise ValueError("Spill sangen først")
        zone.play()
        live["n"] = int(body["n"])
        playing = playing[0], None
        start_following(zone)
    elif kind == "stop":
        # Rører bare høyttalere quizen selv har startet
        if zone.uid in started:
            pause(zone)
    elif kind == "volume":
        step = max(-5, min(5, int(body["step"])))
        now = zone.group.volume
        zone.group.volume = max(0, min(max(MAX_VOLUME, now), now + step))
    elif kind != "status":
        raise ValueError("Ukjent handling")
    return {"volume": zone.group.volume, "state": zone.get_current_transport_info()["current_transport_state"]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def send(self, data: bytes, kind: str, status: int = 200, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # høyttaleren avbrøt fordi klippet ble stoppet

    def do_GET(self) -> None:
        clip = re.fullmatch(r"/klipp/(\d+-(?:quiz|svar)\.mp3)", self.path)
        if self.path.split("?")[0] == "/":
            self.send((HERE / "kontroll.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/svarark":
            self.send((HERE / "svarark.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/font.woff2":
            self.send((HERE / "font.woff2").read_bytes(), "font/woff2", extra={"Cache-Control": "max-age=86400"})
        elif self.path == "/live":
            self.send(json.dumps(live).encode(), "application/json")
        elif self.path == "/quiz":
            self.send(json.dumps({"quiz": QUIZ, "speakers": rooms()}).encode(), "application/json")
        elif clip and (CLIPS / clip[1]).exists():
            data, extra, status = (CLIPS / clip[1]).read_bytes(), {"Accept-Ranges": "bytes"}, 200
            part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if part and int(part[1]) < len(data):
                a, b = int(part[1]), min(int(part[2] or len(data) - 1), len(data) - 1)
                extra["Content-Range"], status = f"bytes {a}-{b}/{len(data)}", 206
                data = data[a : b + 1]
            self.send(data, "audio/mpeg", status, extra)
        else:
            self.send(b"Finnes ikke", "text/plain", 404)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        # JSON-kravet hindrer at andre nettsider kan styre høyttalerne via nettleseren
        if self.path != "/do" or self.headers.get("Content-Type") != "application/json":
            return self.send(b"{}", "application/json", 400)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            with lock:
                result, status = act(body), 200
        except (SoCoException, OSError, LookupError, ValueError, TypeError) as e:  # vises på telefonen
            live.clear()
            result, status = {"error": f"{type(e).__name__}: {e}"}, 500
        self.send(json.dumps(result).encode(), "application/json", status)


if __name__ == "__main__":
    print("Gjør klar klippene …")
    prepare_clips()
    find_speakers()
    url = f"http://{my_ip()}:{PORT}"
    print("Sonos:", ", ".join(sorted(speakers)) or "fant ingen")
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    segno.make(url).terminal(compact=True)
    print(f"Åpne på telefonen: {url}\nSvarark til utskrift: {url}/svarark", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
