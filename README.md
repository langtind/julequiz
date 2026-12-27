# Julequiz

En norsk musikkquiz for julefesten. Quizlederen leser spørsmålene høyt og styrer alt fra telefonen, musikken spilles på Sonos, og lagene svarer på papir.

- 16 spørsmål for alle aldre, med alternativer, svar og litt bakgrunn
- Klippene starter på et godt sted i sangen og stopper før tittelen synges
- Svaret er skjult til du trykker på det
- Spiller synkront på flere høyttalere
- Én sang spilles baklengs, og i finalen spilles fire sanger oppå hverandre

## Du trenger

- En Mac på samme nett som høyttalerne. Linux bør også virke, men er ikke testet.
- Sonos, med Spotify lagt til som musikktjeneste i Sonos-appen
- [uv](https://docs.astral.sh/uv/) og [ffmpeg](https://ffmpeg.org/): `brew install uv ffmpeg`

## Kom i gang

```sh
caffeinate -i uv run server.py
```

`caffeinate` hindrer at Mac-en sovner. På Linux dropper du det.

1. Skann QR-koden i terminalen med telefonen.
2. Velg høyttalere øverst på siden.
3. Skriv ut svararkene fra `/svarark`, i liggende A4. Hver utskrift gir to ark.
4. Prøv noen klipp før gjestene kommer.

Første oppstart trenger internett for å lage klippene til spørsmål 15 og 16.

## Lag din egen quiz

Spørsmålene ligger i `quiz.json`. Start serveren på nytt når du har endret noe.

Raskest er å la en kodeagent gjøre det. Åpne mappen i for eksempel Claude Code eller Codex og skriv: «Lag en quiz om 80-tallet for 20 voksne». Fremgangsmåten står i `AGENTS.md`.

Gjør du det selv, sjekker `uv run sjekk.py` at alt er riktig fylt ut og at sangene finnes, uten å spille noe.

| Felt | Betydning |
|---|---|
| `q`, `answer`, `fact` | Spørsmål, svar og bakgrunn |
| `options` | Opptil tre alternativer, eller `[]` |
| `spotify` | ID-en i sporets Spotify-lenke, etter `/track/` |
| `start` | Sekundet avspillingen starter på |
| `title_at` | Valgfritt: sekundet tittelen synges. Klippet stopper ett sekund før. |
| `reverse`, `track` | `true` og en Apple-ID: klippet spilles baklengs |
| `mix` | Fire Apple-ID-er som spilles samtidig. Erstatter `spotify` og `start`. |

Apple-ID-en er tallet etter `i=` i en sanglenke fra Apple Music. Bytter du sang i `reverse` eller `mix`, må du slette de gamle filene for spørsmålet i `klipp/`.

Noe er fast i koden:

- Spørsmål 1–10 spiller et klipp på opptil 30 sekunder før svaret. Resten er ment å spilles etter svaret og stopper ikke selv, bortsett fra `reverse` og `mix`.
- Rundene er på fem spørsmål, og det er plass til fire. Navnene står i `ROUND` i `kontroll.html`.
- Svararket har 16 linjer.

## Hvis noe ikke virker

- **Siden åpnes ikke:** Telefonen må være på samme wifi som Mac-en. Sjekk også brannmuren, port 8765.
- **En høyttaler mangler:** Slå den på og start serveren på nytt.
- **«Spotify ville ikke spille dette sporet»:** Finn en annen utgave av sangen og bytt ID-en.

## Sikkerhet

Serveren har ingen innlogging. Alle på nettet ditt kan åpne siden og styre høyttalerne, så ikke gjør porten tilgjengelig fra internett.

## Rettigheter

Koden har [MIT-lisens](LICENSE).

Musikken følger ikke med. Sangene spilles fra din egen Spotify-konto, og klippene i `klipp/` lages på din maskin fra Apples 30-sekunders smakebiter. Ikke del dem videre.

Skriften er [Young Serif](https://github.com/noirblancrouge/YoungSerif), under [SIL Open Font License](font-OFL.txt). Prosjektet er ikke tilknyttet Sonos, Spotify eller Apple.
