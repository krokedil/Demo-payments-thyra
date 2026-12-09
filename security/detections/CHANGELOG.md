# CHANGELOG — detektionsregler

Varje regel har ett ID (`KDP-00N-namn`) och en version överst i sin `.kql`. Här står vad som
ändrats och varför. Finjustering av trösklar loggas i [TUNING.md](TUNING.md).

## 2026-12-09

### Lagt till
- **KDP-007-escalating-client v1.0** — korrelationsregel: samma klient som både enumererar
  (`return_invalid_order`) och manipulerar signaturer (`return_signature_invalid`) inom 15 min.
  Slår tidigare än KDP-001/005 genom att korrelera två svagare signaler. Ingen ny telemetri.
- Testdatan (`kustainer/fixtures/`) fick scenariot `citest-escalation`, och `run_kql.py` kräver
  att KDP-007 larmar.

## 2026-12-08

### Lagt till
- **KDP-006-decline-rate-anomaly v1.0** — icke-tröskelbaserad regel (`series_decompose_anomalies`)
  på butikens nekandegrad, för distribuerad card testing som går under tröskelreglerna.
- **`false-positives.kql`** — färdiga frågor för att jaga och mäta falska positiva (FP-frekvens,
  vad reglerna skulle larma på i skarp drift via `isempty(run)`, datadrivna trösklar, proxy/NAT).
- ADS (`*.ads.md`) för alla sex regler: hypotes, strategi, blinda fläckar, falska positiva, respons.
- Ärlig klassificering i varje regel (CWE, MITRE där det passar, OWASP OAT för card testing).
- Täckningsmatris och blinda fläckar-avsnitt i README.

### Ändrat
- **KDP-002-replay-or-amount v1.0 → v1.1** — tog bort `previous_status == "failed"`. En nekad och
  sedan ombetald order är ett giltigt flöde och gav falsklarm. Bara `cancelled` kvar. Se TUNING.
- **KDP-004-race-double-approval v1.0 → v1.1** — grupperar bara på `order_id` (inte `order_id,
  client`), annars missas ett race där de parallella returerna kommer från olika klienter.
- **KDP-006-decline-rate-anomaly v1.0 → v1.1** — volymgolv `Total >= 20` per timme. En lugn timme
  med ett par köp kunde ge hög andel nekade på slump och larma utan orsak; golvet kräver volym
  innan en avvikelse räknas. Se TUNING.

## 2026-12-02

### Lagt till
- **KDP-001 v1.0** manipulation (ogiltig signatur), **KDP-002 v1.0** replay/belopp,
  **KDP-003 v1.0** card testing, **KDP-004 v1.0** race, **KDP-005 v1.0** enumerering.
- Lokal validering: `kustainer/run_kql.py` (riktig KQL) och `validate.py` (reservtest).
