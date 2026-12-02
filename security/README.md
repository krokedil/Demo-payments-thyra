# security

Säkerhetsarbetet runt pluginet: offensiva skript, detektioner och rapport. Det här är inte
en del av betalfunktionen, utan verktyg för att testa och övervaka den. Pluginet självt är
målet och datakällan (se telemetrin i [../docs/telemetry.md](../docs/telemetry.md)).

## Innehåll

| Mapp | Vad |
|---|---|
| `attacks/` | Attackharness mot betalflödet (`run.py`) och, senare, `verify.py` som kontrollerar telemetrin. |
| `detections/` | Azure Sentinel: Terraform för workspace, DCR och tabell, plus detektionsregler. |

## attacks/run.py

Kör scenarier mot en körande butik och skriver `attacks/results/<run>.json`. Varje förfrågan
skickar `X-KDP-Run-Id: <run>-<scenario>`, så att säkerhetsloggen kan filtreras per scenario
på fältet `run`.

```sh
pip install requests
cd security
KDP_BASE_URL=https://thyra.krokedil.ngrok.io KDP_PRODUCT_ID=12 python3 attacks/run.py
```

Miljövariabler: `KDP_BASE_URL`, `KDP_PRODUCT_ID`, samt `KDP_WP_USER` + `KDP_WP_APP_PASSWORD`
(bara för `replay`-scenariot).

Scenarier: `baseline`, `tamper_status`, `enumerate`, `replay`, `card_testing`,
`card_testing_xff`, `race`.
