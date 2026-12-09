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

Varje regel ligger i `sentinel/rules/*.kql` med en ADS bredvid (`*.ads.md`, Palantirs Alerting
and Detection Strategy: mål, strategi, blinda fläckar, falska positiva, respons). Filen läses in i
Sentinel-regeln (i Terraform t.ex. med `file()`), så att testerna kör exakt samma fråga.

Beskrivningskolumnen är samma text som regelns `description` i Sentinel, så kod och moln matchar.

| # | Fil | Hot | Typ | Tröskel | Beskrivning |
|---|---|---|---|---|---|
| 1 | `01-manipulation-signature.kql` | Manipulation | Schemalagd, 10 min | ≥ 3 ogiltiga signaturer / klient | ≥ 3 ogiltiga retur-signaturer från samma klient / 10 min: någon manipulerar den HMAC-signerade retur-länken för att tvinga fram ett godkännande. Ett enstaka fel kan vara en gammal länk; tre på kort tid är ett försök. (CWE-347) |
| 2 | `02-replay-or-amount.kql` | Replay + beloppsmanipulation | NRT, hög sev | 1 träff räcker | Replay av en gammal betallänk (godkännande på en redan cancelled order) eller fel belopp med giltig signatur (`return_amount_mismatch`). Larmar direkt – här kan pengar ha hanterats fel. (CWE-294, CWE-345) |
| 3 | `03-card-testing.kql` | Card testing | Schemalagd, 15 min | ≥ 5 olika nekade ordrar / klient | ≥ 5 **olika** nekade ordrar från samma klient / 15 min: klassiskt card testing med stulna kort. Räknar unika ordrar, så samma order som nekas flera gånger blåser inte upp siffran. (OWASP OAT-001 Carding) |
| 4 | `04-race-double-approval.kql` | Race condition | NRT | ≥ 2 godkännanden / order inom 60 s | Samma order godkänns ≥ 2 gånger inom 60 s: race condition kring `is_paid()`-spärren. En normal order godkänns exakt en gång, så två inom en minut är alltid fel. (CWE-362, CWE-367 TOCTOU) |
| 5 | `05-enumeration-invalid-orders.kql` | Enumerering | Schemalagd, 10 min | ≥ 5 ogiltiga order-returer / klient | ≥ 5 ogiltiga order-returer från samma klient / 10 min: någon gissar order-id eller order-nycklar mot retur-endpointen. En riktig kund träffar aldrig en order som inte är dess egen. (CWE-639) |
| 6 | `06-decline-rate-anomaly.kql` | Distribuerad card testing | Schemalagd, 1 h | Avvikelse + ≥ 20 köp/timme | Lär sig butikens normala nekandegrad över 14 dygn och larmar på avvikande toppar. Fångar distribuerad card testing som sprids över många IP:n och därför hamnar under KDP-003:s tröskel per klient. Volymgolv (≥ 20 köp/timme) hindrar brus på lågtrafik. Kräver flera dygns baslinje. (OWASP OAT-001) |
| 7 | `07-escalating-client.kql` | Eskalerande klient (recon → manipulation) | Schemalagd, 15 min | ≥ 1 enumerering **och** ≥ 1 signaturfel / klient | Korrelationsregel: samma klient både gissar ordrar (`return_invalid_order`) och petar på signaturen (`return_signature_invalid`) inom 15 min. Slår *tidigare* än KDP-001/005 genom att korrelera två svagare signaler i stället för att vänta på en tröskel. En kund gör varken det ena eller det andra, så ett av varje räcker. (CWE-639, CWE-347) |

NRT (near-real-time) används för regel 2 och 4, eftersom de är kritiska och ska larma direkt.
Resten är schemalagda. Regel 6 är icke-tröskelbaserad och kräver en baseline över flera dygn.
Klassificering (CWE, MITRE, OWASP OAT) och trösklar står överst i varje `.kql`-fil.

## Allvarlighetsgrad

Skalan utgår från om pengar kan ha hanterats fel och hur snabbt det kräver svar:

| Grad | Kriterium | Regler |
|---|---|---|
| **Hög** | Pengar kan ha bytt ägare fel just nu; kräver omedelbar respons (NRT). | KDP-002, KDP-004 |
| **Medel** | Tydligt uppsåt eller pågående bedrägeri/spaning, men inte sekundkritiskt. | KDP-001, KDP-003, KDP-005, KDP-006 |
| **Låg** | Enstaka avvikelse utan direkt risk; följs upp vid tillfälle. | (ingen i dag) |

Därför är KDP-002 (replay) hög och KDP-005 (enumerering) medel: replay betyder att en betalning
redan kan ha gått fel, medan enumerering är spaning som ännu inte lett till skada.

## Process och dokument

Detektionerna följer en livscykel: hypotes (överst i ADS) → data → test → regel → validering →
dokumentation → granskning (PR). Stödjande dokument:

- Backlog: ett GitHub-ärende per detektion, skapat från mallen `.github/ISSUE_TEMPLATE/detection.md`.
- [CHANGELOG.md](CHANGELOG.md) — vad som ändrats i varje regel och när.
- [TUNING.md](TUNING.md) — varför trösklarna ser ut som de gör.
- [data-dictionary.md](data-dictionary.md) — varje telemetrifält och vilka regler som använder det.
- `sentinel/rules/*.ads.md` — en ADS per regel (*varför* regeln finns).
- [runbooks/](runbooks/) — en runbook per regel (*hur* ett larm hanteras: triage, TP/FP, respons).

## Täckningsmatris

Vad pluginet **förhindrar** respektive vad som bara **upptäcks**. Replay och race förhindras inte
fullt ut av koden – de kan hända – så där är detektionen det enda skyddet.

| Hot | Händelse i telemetrin | Regel | Förhindras av koden? | Upptäcks | Testas |
|---|---|---|---|---|---|
| Manipulation (signatur) | `return_signature_invalid` | 1 | ✓ (HMAC avvisar) | ✓ | ✓ run_kql |
| Beloppsmanipulation | `return_amount_mismatch` | 2 | ✓ (beloppskontroll) | ✓ | ~ (angripare kan ej signera fel belopp) |
| Replay | `outcome_approved` + `previous_status=cancelled` | 2 | ~ (`is_paid` bara om redan betald) | ✓ | ✓ replay-läge |
| Enumerering | `return_invalid_order` | 5 | ✓ (order-nyckel) | ✓ | ✓ run_kql |
| Card testing | `outcome_declined` | 3 | ✗ (nekas, men info läcker) | ✓ | ✓ run_kql |
| Distribuerad card testing | nekandegrad över tid | 6 | ✗ | ✓ | ~ (kräver lång baseline) |
| Race | ≥ 2 `outcome_approved` / order | 4 | ✗ (`is_paid` ej atomär) | ✓ | ~ (om racet vinns) |

Status: ✓ fungerar/testat, ~ villkorat eller ej fullt testbart lokalt, ✗ ej (med flit eller känd lucka).

## Blinda fläckar

- **Tröskelregler (1, 3, 5) kringgås genom spridning över många IP:n.** Varje `client` hamnar då
  under tröskeln. Regel 6 (avvikelse på butiksnivå) finns just för att fånga det, men är trögare
  och kräver inlärd baseline.
- **`client` bakom proxy/NAT.** Delar en proxy IP får många kunder samma `client` – både risk för
  falsklarm (regel 3/5) och för att en angripare göms bland riktiga kunder.
- **Allt bygger på `REMOTE_ADDR`.** Det är rätt (inte förfalskbart som XFF), men betyder att vi
  inte ser den verkliga klienten bakom en betrodd proxy om proxyn inte är korrekt konfigurerad.
- **Replay/race förhindras inte i koden.** Detektionen är sista linjen; den riktiga åtgärden är
  engångssignering (replay) och atomär `is_paid`-kontroll (race). Se avsnittet Säkerhet i
  [plugin-README](../../README.md).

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

## Falska positiva

En falsk positiv är en regel som larmar på legitim trafik. Tre nivåer att leta på:

1. **Före drift** — `kustainer/run_kql.py` kräver att ingen regel larmar på `baseline`. Fångas en
   FP där når den aldrig Sentinel.
2. **I Sentinel** — klassificera varje stängd incident (`True / Benign / False Positive`) med orsak,
   så FP-frekvensen blir mätbar över tid.
3. **I rådata** — färdiga jaktfrågor i [false-positives.kql](false-positives.kql).

Viktigaste hävstången: **testtrafik har ett värde i kolumnen `run`, verklig trafik har tomt `run`.**
Med `where isempty(run)` ser man vad en regel skulle larma på i skarp drift utan att testkörningarna
grumlar bilden — och kan sätta trösklar på verklig data (p95/max) i stället för att gissa. Vanligaste
FP-orsaken är proxy/NAT, där många äkta kunder delar en `client`-hash och ser ut som en angripare;
sådana kandidater listas av en fråga i filen och kan föras till en undantagslista. Varje ändring av
en tröskel loggas i [TUNING.md](TUNING.md) och höjer regelns version.

## Testa reglerna

Två sätt. Båda har samma krav: ingen regel får larma på `baseline` (exit 1 om den gör det), och
reglerna ska larma på attacken. Regel 2 kräver att `replay` kördes med application password, och
regel 4 larmar bara om race-buggen faktiskt gick att vinna, så de tvingar inte fram fel när de är tysta.

### kustainer/run_kql.py — det riktiga testet

Kör de faktiska `.kql`-filerna i en lokal Azure Data Explorer-emulator (Kustainer), alltså exakt
samma frågespråk som Sentinel, utan moln. Det här är regeltestet som gäller.

```sh
cd security
docker compose -f detections/kustainer/docker-compose.yml up -d     # starta emulatorn
KDP_SECURITY_LOG=../../../../logs/security.log python3 detections/kustainer/run_kql.py
```

Krockar port 8080 lokalt (t.ex. med phpMyAdmin) startar inte emulatorn. Kör då på en annan port
och peka testet dit med `KUSTO_URL`:

```sh
docker run -d --name kdp-kustainer -p 8081:8080 -e ACCEPT_EULA=Y \
  mcr.microsoft.com/azuredataexplorer/kustainer-linux:latest
KUSTO_URL=http://localhost:8081 KDP_SECURITY_LOG=../../../../logs/security.log \
  python3 detections/kustainer/run_kql.py
```

I CI är 8080 ledig, så den committade `docker-compose.yml` använder den utan ändring.

Skriptet laddar loggen i tabellen `KDP_Payments_CL`, skjuter fram tidsstämplarna så att
reglernas `ago(...)`-fönster träffar datan, och kör varje regel mot attacken (ska larma) och
mot bara baseline (ska vara tyst).

### CI — automatiskt vid varje PR

Samma test körs i GitHub Actions ([.github/workflows/detections.yml](../../.github/workflows/detections.yml))
vid varje PR som rör `security/detections/`. Workflowen startar Kustainer, laddar in fasta testdata
från [kustainer/fixtures/](kustainer/fixtures/) och kör `run_kql.py` med `KDP_REQUIRE_ALL=1`.

Skillnad mot den lokala körningen: fixturen innehåller även `replay` och `race`, så med
`KDP_REQUIRE_ALL=1` måste **varje** regel (utom anomaliregeln 6) larma – inte bara de som går att
köra lokalt utan WP-creds. Race-scenariot i fixturen har dessutom två godkännanden på samma order
från *olika* klienter, vilket bevisar att KDP-004 grupperar på `order_id` (v1.1). Testdatan är
deterministisk och ligger i repot, så testet är inte beroende av en live-logg.

```sh
# kör CI-testet lokalt mot samma fixtures
cd security
docker compose -f detections/kustainer/docker-compose.yml up -d
KDP_REQUIRE_ALL=1 python3 detections/kustainer/run_kql.py \
  detections/kustainer/fixtures/run.json --log detections/kustainer/fixtures/events.jsonl
```

### validate.py — reservtest utan Docker

```sh
cd security
KDP_SECURITY_LOG=../../../../logs/security.log python3 detections/validate.py
```

`validate.py` speglar reglerna i Python. Det är snabbt och kräver ingen Docker, men är en andra
implementation som kan glida isär från `.kql`-filerna. Använd det bara när emulatorn inte är igång;
`run_kql.py` är sanningen.
