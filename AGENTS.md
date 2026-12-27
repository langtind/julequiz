# Julequiz: veiledning for kodeagenter

Quizlederen styrer `kontroll.html` fra telefonen. `server.py` spiller musikken på Sonos. Lagene svarer på papir. Feltene i `quiz.json` og de faste grensene er beskrevet i `README.md`; les den først.

## Få den opp

```sh
command -v uv ffmpeg            # mangler noe: brew install uv ffmpeg
uv run sjekk.py                 # sjekker quiz.json og alle sangene, uten lyd
caffeinate -i uv run server.py  # kjør i bakgrunnen, den stopper ikke selv
```

Serveren skriver ut høyttalerne den fant og adressen til telefonen. Gi brukeren adressen og `/svarark`. Spotify må allerede være lagt til i Sonos-appen, og det må brukeren gjøre selv.

## Lag en ny quiz

1. Spør om det som mangler: tema, aldersspenn og hvor mange spørsmål (1–20). Ikke spør om resten, bare foreslå.
2. Skriv spørsmålene i `quiz.json`. Rekkefølgen betyr noe:
   - 1–10: klippet spilles **før** svaret. Bruk «hvilken sang» og «hvem synger».
   - 11 og utover: sangen spilles **etter** svaret. Bruk kunnskapsspørsmål.
   - `reverse` og `mix` virker hvor som helst, men passer best til slutt.
3. Finn sangene og starttidene, se under. Ikke gjett ID-er, tider eller fakta.
4. Tilpass `ROUND` i `kontroll.html` til temaet, ett navn per fem spørsmål. Er det ikke 16 spørsmål, endrer du også antall linjer i begge kolonnene i `svarark.html`.
5. Har du byttet sanger i `reverse` eller `mix`, sletter du `klipp/<nummer>-*.mp3`. Flytter du et slikt spørsmål, sletter du filene for både gammelt og nytt nummer.
6. Kjør `uv run sjekk.py`, rett alle feil, og se at sangtitlene i utskriften er de du mente.
7. Start serveren på nytt. `quiz.json` leses bare ved oppstart, mens HTML-filene leses hver gang.

### Finn sanger

- **Spotify-ID:** søk på nettet etter `open.spotify.com/track` med artist og tittel. `sjekk.py` viser tittelen, men ikke artisten, så kontroller artisten på sporsiden.
- **Apple-ID**, til `reverse` og `mix`: bruk `trackId` herfra:
  ```sh
  curl -s "https://itunes.apple.com/search?term=wham+last+christmas&entity=song&country=NO&limit=5"
  ```
- **Starttid:** tidsstemplet sangtekst ligger i `syncedLyrics` herfra:
  ```sh
  curl -s "https://lrclib.net/api/search?track_name=Last+Christmas&artist_name=Wham"
  ```
  Velg treffet der `duration` passer med Spotify-sporet, ellers stemmer ikke tidene. Ikke kopier sangtekst inn i prosjektet.

### Velg gode klipp

- Er tittelen svaret, setter du `title_at` til sekundet den synges første gang etter `start`. La det være minst 12 sekunder mellom dem.
- Start der det kjente partiet begynner, ikke midt i en linje.
- Til `mix`: velg fire sanger med tydelig forskjellige stemmer. Unngå sanger som alt er brukt i quizen.
- Svaralternativene skal være troverdige, og riktig svar skal ikke alltid stå på samme plass.

## Test

- **Spør før du lager lyd.** Noen kan være hjemme, og avspilling avbryter det høyttaleren spiller. Avtal hvilken høyttaler du får bruke.
- Test hver sang på Sonos. At `sjekk.py` finner et Spotify-spor, betyr ikke at Sonos får spille det. Feiler det, finner du en annen utgave.
  ```sh
  curl -s localhost:8765/quiz | python3 -c "import json,sys; print([r['name'] for r in json.load(sys.stdin)['speakers']])"
  curl -s localhost:8765/do -H 'Content-Type: application/json' -d '{"do":"play","speaker":"Stue","n":1}'
  curl -s localhost:8765/live
  curl -s localhost:8765/do -H 'Content-Type: application/json' -d '{"do":"stop","speaker":"Stue"}'
  ```
  `/live` viser sekunder igjen. For `reverse` og `mix` legger du til `"reverse":true` for å spille selve quizklippet; uten spilles fasiten.
- Du kan ikke høre resultatet. Be brukeren lytte gjennom klippene, særlig `mix`.
- Etter kodeendringer: `uvx ruff check .`

## Hvis du endrer koden

- `act()` tar imot alle kommandoer, én om gangen bak `lock`. `follow()` teller ned og stopper klippet. `plays` øker ved hver handling, slik at en gammel nedtelling ikke stopper neste sang.
- Et hus kan ha flere Sonos-systemer. Bruk derfor `scan_network(multi_household=True)`, ikke `soco.discover()`. Høyttalere i ulike systemer kan ikke grupperes.
- En høyttaler kan forsvinne når som helst, for eksempel en Roam som sovner. Det må ikke stoppe de andre.
- `/do` krever `Content-Type: application/json`. Det hindrer at andre nettsider styrer høyttalerne, så behold det.

## Ikke gjør dette

- Ikke legg `klipp/` eller andre lydfiler i git. De er opphavsrettslig beskyttet.
- Ikke last ned musikk fra YouTube eller Spotify.
- Ikke gjør serveren tilgjengelig fra internett. Den har ingen innlogging.
