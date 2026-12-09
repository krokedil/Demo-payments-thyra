# shipper

Skickar säkerhetsloggen till ett redan uppsatt Azure Log Analytics / Sentinel (ad-lab), där
detektionsreglerna i [../detections/](../detections/) körs. För lokalt test utan moln, använd
[../detections/kustainer/](../detections/kustainer/) i stället.

## 1. Portaluppsättning (gör du själv, en gång)

Checklista. Pluginet och shippern rör inte molninfran – den här delen gör du i portalen.

- [ ] **Data collection endpoint (DCE):** Monitor → Data Collection Endpoints → Create, i samma
      region som workspacen. Notera **Logs Ingestion-URL:en**.
- [ ] **Egen tabell:** Log Analytics workspace → Tables → Create → New custom log (DCR-based).
      Namn: `KDP_Payments` (blir `KDP_Payments_CL`). Skapa en ny DCR och välj din DCE.
- [ ] **Exempel:** spara några rader från `security.log` som en JSON-array och ladda upp.
- [ ] **Transformation** (så att tidsstämpeln blir rätt):
      ```kusto
      source
      | extend TimeGenerated = todatetime(ts)
      | project-away ts
      ```
- [ ] **immutableId:** öppna DCR:en → JSON View, notera `immutableId` (börjar med `dcr-`).
      Stream-namnet är `Custom-KDP_Payments_CL` (samma som `STREAM` i `ship.py`).
- [ ] **Behörighet:** på DCR:en, Access control (IAM) → Add role assignment →
      **Monitoring Metrics Publisher** för ditt eget konto. Kan ta några minuter att slå igenom.
- [ ] **Daily cap** på workspacen om du inte redan har en.

## 2. Skicka loggen

```sh
pip install azure-identity azure-monitor-ingestion
cp .env.example .env          # fyll i dina värden; .env är git-ignorerad
az login
python3 ship.py            # följer loggen, skickar var 30:e sekund
python3 ship.py --once      # skickar det som finns och avslutar
```

`ship.py` läser `.env` bredvid skriptet automatiskt (`KDP_DCE_ENDPOINT`, `KDP_DCR_ID`,
`KDP_SECURITY_LOG`). Redan satta miljövariabler vinner över `.env`, så du kan också `export` dem.
Inga hemligheter i koden eller i `.env`: `DefaultAzureCredential` använder din `az login`. Skriptet
minns hur långt det hunnit i `<logg>.offset`, så en omstart skickar inte om allt.

## 3. Kontrollera

Kör `../attacks/run.py`, vänta några minuter och sök i Sentinel:

```kusto
KDP_Payments_CL
| sort by TimeGenerated desc
| take 20
```

Kolumnnamnen ska matcha det reglerna använder: `event`, `client`, `order_id`, `previous_status`
m.fl. (se [../detections/data-dictionary.md](../detections/data-dictionary.md)).

## 4. Lägg in reglerna

Sentinel → Analytics → Create:

- **KDP-002 och KDP-004:** NRT query rule (ska larma direkt).
- **Övriga:** Scheduled query rule, med samma intervall och tidsfönster som står överst i
  `.kql`-filen (t.ex. var 10:e minut över 10 minuter).
- Klistra in KQL från filen. Sätt allvarlighetsgrad och MITRE-taktik enligt regelns ADS.
- **Entity mapping:** mappa `client` som en anpassad entitet eller under Custom details. Den kan
  INTE mappas som IP, eftersom den är hashad (se telemetrin).

Kör sedan `run.py` igen och kontrollera att incidenterna dyker upp. Ta skärmbilder till rapporten.
