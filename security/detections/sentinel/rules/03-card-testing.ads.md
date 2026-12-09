# ADS: Card testing

Regel: [`03-card-testing.kql`](03-card-testing.kql)

## Hypotes
En angripare som testar stulna kort ger många `outcome_declined` på olika `order_id` från samma
`client` på kort tid.

## Mål
Upptäcka när någon testar stulna kort mot butiken genom många snabba köp som nekas, för att hitta
vilka kortnummer som fungerar.

## Kategorisering
- OWASP OAT-001 Carding (rätt taxonomi – ett automatiserat bedrägerimönster, inte ett intrång).
- MITRE ATT&CK T1110 (Brute Force) ligger löst närmast men passar dåligt.

## Strategi
En enskild klient som genererar många nekade betalningar på kort tid beter sig inte som en kund.
Regeln räknar antalet olika nekade ordrar per klient inom ett fönster och larmar över en tröskel.

## Teknisk kontext
Tabell `KDP_Payments_CL`. Fält: `event == "outcome_declined"`, `order_id`, `client`. `dcount` på
`order_id` gör att samma order som nekas flera gånger inte blåser upp siffran. Fönster 15 minuter.

## Blinda fläckar och antaganden
- **Störst blind fläck:** en angripare som sprider försöken över många IP:n hamnar under tröskeln
  per `client`. Det fångas i stället av avvikelseregeln [`06-decline-rate-anomaly.kql`](06-decline-rate-anomaly.kql).
- Bakom en delad proxy kan många kunder få samma `client` och nå tröskeln tillsammans (falsk positiv).
- Antar att `client` är stabil, vilket den är (byggd från `REMOTE_ADDR`, inte en förfalskbar header).

## Falska positiva
Måttlig risk bakom NAT/proxy. Tröskeln ≥ 5 olika nekade ordrar är satt för att en vanlig kund som
gör om en misslyckad betalning ett par gånger inte ska larma.

## Validering
Scenariot `card_testing` (och `card_testing_xff`) i `attacks/run.py`. Testas av
`detections/kustainer/run_kql.py`. `card_testing_xff` bevisar att förfalskad `X-Forwarded-For` inte
delar upp klienten.

## Prioritet
Medel. Schemalagd regel (var 15:e minut); card testing är skadligt men inte sekundkritiskt.

## Respons
1. Lista klientens nekade ordrar och tidsmönstret.
2. Bekräfta carding (många olika kort/kunduppgifter, tätt i tid).
3. Rate-limit eller blockera källan; aktivera ev. hårdare kontroll (t.ex. CAPTCHA) i kassan.
4. Informera betalleverantören – upprepad carding kan påverka butikens anseende hos dem.
