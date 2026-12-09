# security

Säkerhetsarbetet runt pluginet: offensiva skript, detektioner och rapport. Det här är inte
en del av betalfunktionen, utan verktyg för att testa och övervaka den. Pluginet självt är
målet och datakällan (se telemetrin i [../docs/telemetry.md](../docs/telemetry.md)). Dessa var gjorda med hjälp av AI-assistent, Claude opus 4.8.

## Innehåll

| Mapp | Vad |
|---|---|
| `attacks/` | `run.py` kör attackscenarier mot betalflödet, `verify.py` kontrollerar att telemetrin fångade dem. |
| `detections/` | Detektionsregler som kod (`.kql`), avsedda att köras i ett befintligt Azure Sentinel, plus lokal validering. |
| `shipper/` | Skickar säkerhetsloggen till Log Analytics/Sentinel (`ship.py`), för att köra reglerna på riktig data. |

## attacks/run.py

Kör scenarier mot en körande butik och skriver `attacks/results/<run>.json`. Varje förfrågan
skickar `X-KDP-Run-Id: <run>-<scenario>`, så att säkerhetsloggen kan filtreras per scenario
på fältet `run`.

```sh
pip install requests
cd security
KDP_BASE_URL=https://thyra.krokedil.ngrok.io KDP_PRODUCT_ID=52 python3 attacks/run.py
```

Miljövariabler: `KDP_BASE_URL`, `KDP_PRODUCT_ID`, samt `KDP_WP_USER` + `KDP_WP_APP_PASSWORD`
(bara för `replay`-scenariot). `KDP_PRODUCT_ID` måste peka på en enkel, köpbar produkt i lager.

Scenarier: `baseline`, `tamper_status`, `enumerate`, `replay`, `card_testing`,
`card_testing_xff`, `race`.

Varje scenario ger rader i säkerhetsloggen (`KDP_SECURITY_LOG`, i Docker `./logs/security.log`).
Ett normalt köp i `baseline` ser ut så här:

```json
{"ts":"2026-12-02T14:35:48.599Z","event":"checkout_started","order_id":566,"client":"c87290464ae7fce2","run":"20261202-143543-baseline","mode":"redirect","amount":"390.88"}
{"ts":"2026-12-02T14:35:48.600Z","event":"redirect_issued","order_id":566,"client":"c87290464ae7fce2","run":"20261202-143543-baseline","amount":"390.88"}
{"ts":"2026-12-02T14:35:50.712Z","event":"return_received","order_id":566,"client":"c87290464ae7fce2","run":"20261202-143543-baseline","status":"approved"}
{"ts":"2026-12-02T14:35:50.723Z","event":"outcome_approved","order_id":566,"client":"c87290464ae7fce2","run":"20261202-143543-baseline","previous_status":"pending"}
```

Följ loggen medan sviten kör:

```sh
tail -f ../../../../logs/security.log | jq
```

## attacks/verify.py

Regressionstest för telemetrin: läser nyaste `results/<run>.json` och säkerhetsloggen och
kontrollerar att varje scenario gav de händelser det ska ge (och inga otillåtna). Testar att
loggningen är rätt, inte att pluginet är sårbart.

```sh
KDP_SECURITY_LOG=../../../../logs/security.log python3 attacks/verify.py
```

```text
Run: 20261202-143404   logg: 52 rader
  ✓ baseline (12 rader)
  ✓ tamper_status (4 rader)
OK
```

Avslutar med exit-kod 1 om något scenario saknar förväntade händelser, så den kan köras i CI.
