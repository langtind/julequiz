# /// script
# requires-python = ">=3.11"
# ///
"""Sjekker quiz.json uten å spille noe. Kjør: uv run sjekk.py"""

import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any


def fetch(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=15) as r:
        return json.load(r)


def spotify(track: str) -> str:
    return fetch(f"https://open.spotify.com/oembed?url=https://open.spotify.com/track/{track}")["title"]


def apple(track: int) -> str:
    song = fetch(f"https://itunes.apple.com/lookup?id={track}&country=NO")["results"][0]
    return f"{song['artistName']} – {song['trackName']}" + ("" if song.get("previewUrl") else " (MANGLER SMAKEBIT)")


def check(q: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors = [f"mangler «{k}»" for k in ("q", "options", "answer", "fact") if k not in q]
    if len(q.get("options", [])) > 3:
        errors.append("har flere enn tre alternativer")
    if q.get("mix"):
        if len(q["mix"]) != 4:
            errors.append("«mix» må ha fire sanger")
    else:
        errors += [f"mangler «{k}»" for k in ("spotify", "start") if k not in q]
    if q.get("reverse") and "track" not in q:
        errors.append("«reverse» trenger «track»")
    if "title_at" in q and q["title_at"] - 1 <= q.get("start", 0):
        errors.append("«title_at» må være minst to sekunder etter «start»")
    songs = []
    sources = [(spotify, q["spotify"])] if "spotify" in q else []
    sources += [(apple, t) for t in q.get("mix") or ([q["track"]] if "track" in q else [])]
    for look_up, track in sources:
        try:
            songs.append(f"{look_up.__name__}: {look_up(track)}")
            if "MANGLER" in songs[-1]:
                errors.append(f"Apple-sporet {track} har ingen smakebit")
        except (OSError, LookupError, ValueError) as e:
            errors.append(f"fant ikke {look_up.__name__}-sporet {track} ({e})")
    return errors, songs


quiz = json.loads((Path(__file__).parent / "quiz.json").read_text())
failed = False
if not 1 <= len(quiz) <= 20:
    print(f"FEIL: quizen har {len(quiz)} spørsmål, men må ha 1–20")
    failed = True
with ThreadPoolExecutor(8) as pool:
    for n, (q, (errors, songs)) in enumerate(zip(quiz, pool.map(check, quiz), strict=True), 1):
        print(f"{n:2} {q.get('answer', '?')}")
        for song in songs:
            print(f"     {song}")
        for error in errors:
            print(f"     FEIL: {error}")
        failed = failed or bool(errors)
print("Feil funnet" if failed else "Alt i orden")
sys.exit(failed)
