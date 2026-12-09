# ADS: Enumerering av ordrar

Regel: [`05-enumeration-invalid-orders.kql`](05-enumeration-invalid-orders.kql)

## Hypotes
En angripare som gissar order-id och order-nycklar ger upprepade `return_invalid_order` från
samma `client`.

## Mål
Upptäcka när någon gissar order-id och order-nycklar mot retur-endpointen för att komma åt eller
manipulera andras ordrar.

## Kategorisering
- CWE-639 Authorization Bypass Through User-Controlled Key (order-nyckeln är kontrollen).
- MITRE ATT&CK T1595 Active Scanning.
- OWASP OAT-014 Vulnerability Scanning ligger närmast.

## Strategi
En riktig kund träffar aldrig en order som inte är dess egen. Pluginet loggar
`return_invalid_order` när ordern inte finns, nyckeln är fel eller betalsättet är ett annat.
Flera sådana från samma klient är enumerering. Regeln larmar vid ≥ 5 per klient på 10 minuter.

## Teknisk kontext
Tabell `KDP_Payments_CL`. Fält: `event == "return_invalid_order"`, `client`. Åtkomsten stoppas av
`key_is_valid()` i pluginet; regeln ser de misslyckade försöken.

## Blinda fläckar och antaganden
- Fångar inte en angripare som sprider gissningarna över många IP:n (tröskel per klient).
- Ser bara träffar mot retur-endpointen, inte annan enumerering.

## Falska positiva
Låg. En kund kan råka ladda en gammal länk en gång, men inte fem olika ogiltiga ordrar.

## Validering
Scenariot `enumerate` i `attacks/run.py` (10 gissningar). Testas av
`detections/kustainer/run_kql.py`.

## Prioritet
Medel. Schemalagd regel (var 10:e minut). Spaning snarare än skada, men förvarnar om riktade försök.

## Respons
1. Lista klientens gissade order-id och tidsmönster.
2. Bekräfta att inga gissningar lyckades (det ska de inte ha gjort – nyckeln stoppar dem).
3. Rate-limit eller blockera källan; höj uppmärksamheten på den klienten.
