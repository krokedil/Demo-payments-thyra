# ADS: Manipulation av retur-signatur

Regel: [`01-manipulation-signature.kql`](01-manipulation-signature.kql)

## Hypotes
En angripare som ändrar i den signerade retur-URL:en ger upprepade `return_signature_invalid`
från samma `client`, utan något efterföljande `outcome_approved` (signaturen stoppar det).

## Mål
Upptäcka när någon ändrar i den signerade retur-URL:en (t.ex. byter `status` till `approved`) för
att försöka få en obetald order godkänd.

## Kategorisering
- CWE-347 Improper Verification of Cryptographic Signature.
- Ingen exakt MITRE ATT&CK-teknik; applikationslogik-attack.

## Strategi
Pluginet verifierar returens HMAC och loggar `return_signature_invalid` när den inte stämmer.
Ett enstaka fel kan vara en gammal länk; flera på kort tid från samma klient är ett försök att
knäcka eller gissa signaturen. Regeln larmar vid ≥ 3 per klient på 10 minuter.

## Teknisk kontext
Tabell `KDP_Payments_CL`. Fält: `event == "return_signature_invalid"`, `client`, `order_id`.
Själva verifieringen sker med `hash_equals()` i `handle_return()`; angreppet lyckas aldrig, men
försöket är signalen.

## Blinda fläckar och antaganden
- Ser bara försök som faktiskt når retur-endpointen.
- En angripare som bara gör ett försök per klient och sprider sig kommer under tröskeln (samma
  begränsning som övriga tröskelregler; se avvikelseregeln).

## Falska positiva
Låg. En gammal bokmärkt länk kan ge enstaka fel, därför ≥ 3 och inte ≥ 1.

## Validering
Scenariot `tamper_status` i `attacks/run.py` (kör tre gånger för att nå tröskeln). Testas av
`detections/kustainer/run_kql.py`.

## Prioritet
Medel–hög. Schemalagd regel (var 10:e minut). Ingen debitering sker, men tydligt uppsåt.

## Respons
1. Bekräfta mönstret: upprepade `return_signature_invalid` från en klient.
2. Kontrollera att inga av klientens ordrar faktiskt blev betalda (det ska de inte ha blivit).
3. Blockera källan; se över om något läckt den delade hemligheten om försöken verkar informerade.
