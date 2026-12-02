# detections

Detektionsregler för betalflödet, som kod. Reglerna är KQL och körs i ett befintligt
Azure Sentinel mot tabellen `KDP_Payments_CL`, dit säkerhetsloggen (se
[../../docs/telemetry.md](../../docs/telemetry.md)) skickas. `validate.py` kör samma logik
lokalt mot loggen, så att man kan testa reglerna utan molnet.

## Tabellen

`KDP_Payments_CL` har en kolumn per fält i loggraderna, plus `TimeGenerated` (från `ts`):

| Kolumn | Typ | Från loggfältet |
|---|---|---|
| `TimeGenerated` | datetime | `ts` |
| `event` | string | `event` |
| `order_id` | int | `order_id` |
| `client` | string | `client` (hash av IP) |
| `run` | string | `run` (bara vid testkörningar) |
| `status`, `mode`, `previous_status`, `amount`, `expected` | string | respektive fält |

## Reglerna

Varje regel ligger i `sentinel/rules/*.kql` och är kopplad till ett hot. Filen läses in i
Sentinel-regeln (i Terraform t.ex. med `file()`), så att testerna kör exakt samma fråga.

| # | Fil | Hot | Typ | Tröskel |
|---|---|---|---|---|
| 1 | `01-manipulation-signature.kql` | Manipulation | Schemalagd, 10 min | ≥ 3 ogiltiga signaturer / klient |
| 2 | `02-replay-or-amount.kql` | Replay + beloppsmanipulation | NRT, hög sev | 1 träff räcker |
| 3 | `03-card-testing.kql` | Card testing | Schemalagd, 15 min | ≥ 5 olika nekade ordrar / klient |
| 4 | `04-race-double-approval.kql` | Race condition | NRT | ≥ 2 godkännanden / order inom 60 s |
| 5 | `05-enumeration-invalid-orders.kql` | Enumerering | Schemalagd, 10 min | ≥ 5 ogiltiga order-returer / klient |

NRT (near-real-time) används för regel 2 och 4, eftersom de är kritiska och ska larma direkt.
Resten är schemalagda. Trösklarna och MITRE-mappningen står överst i varje `.kql`-fil.

### Entity mapping

Mappa `client` och `order_id` som entiteter på varje regel, så att Sentinel kan korrelera
incidenter. Observera: `client` är en **hash** av IP-adressen, inte en riktig IP, så den kan
inte mappas som en IP-entitet och går inte att slå upp i threat intel. Ska ett larm kunna leda
till blockering av en faktisk IP måste den loggas separat (ett medvetet val att inte göra här,
av integritetsskäl – se telemetrin).

### Om XFF-kringgående

Card testing-scenariot kan skicka en förfalskad `X-Forwarded-For` för att se ut som många IP:n.
Det finns ingen egen regel för det, och det är meningen: `client` byggs från `REMOTE_ADDR`, så
rotationen ändrar ingenting i loggen och regel 3 (card testing) fångar försöket ändå. Att inte
förlita sig på en förfalskbar header är skyddet.

## validate.py

```sh
cd security
KDP_SECURITY_LOG=../../../../logs/security.log python3 detections/validate.py
```

- **Krav (ger exit 1 om det bryts):** ingen regel får larma på `baseline`.
- **Rapport:** vilka regler som larmade på attacken. Regel 2 kräver att `replay` kördes med
  application password, och regel 4 larmar bara om race-buggen faktiskt gick att vinna – därför
  tvingar de inte fram fel när de är tysta.

Python-logiken i `validate.py` speglar `.kql`-filerna. KQL:en är sanningen som körs i Sentinel;
`validate.py` är det snabba, molnfria testet av samma idé.
