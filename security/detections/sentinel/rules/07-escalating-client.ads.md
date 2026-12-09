# ADS: Eskalerande klient (enumerering + manipulation)

Regel: [`07-escalating-client.kql`](07-escalating-client.kql)

## Hypotes
En angripare som sonderar butiken gör ofta mer än en sak: gissar ordrar (`return_invalid_order`)
och petar på retur-signaturen (`return_signature_invalid`). Samma `client` som gör båda inom kort
tid är ett riktat försök, inte en kund.

## Mål
Fånga ett riktat försök tidigt – innan tröskeln i KDP-001 (≥3 signaturfel) eller KDP-005 (≥5
ogiltiga ordrar) hinner nås – genom att korrelera två svagare signaler från samma klient.

## Kategorisering
- CWE-639 Authorization Bypass Through User-Controlled Key (enumerering).
- CWE-347 Improper Verification of Cryptographic Signature (manipulation).
- MITRE ATT&CK T1595 Active Scanning; OWASP OAT-014 Vulnerability Scanning.

## Strategi
En riktig kund träffar aldrig en annans order och petar aldrig på signaturen. Att en och samma
klient gör *båda* är starkt, även med bara en av varje. Regeln grupperar på `client` och kräver
minst en `return_invalid_order` och en `return_signature_invalid` inom fönstret.

## Teknisk kontext
Tabell `KDP_Payments_CL`. `countif` per händelsetyp, `make_set(event)` för analytikern. Fönster
15 minuter. Bygger på samma events som KDP-001 och KDP-005 – ingen ny telemetri.

## Blinda fläckar och antaganden
- Fångas inte om angriparen sprider de två händelserna över olika klienter/IP:n.
- Överlappar KDP-001/005 med flit: den här slår *tidigare* (på kombinationen), de slår *hårdare*
  (på upprepning). Räkna med att samma incident kan beröra flera regler.

## Falska positiva
Mycket låg. Kombinationen enumerering + signaturfel från samma klient har ingen legitim förklaring;
en enstaka gammal länk ger på sin höjd det ena, inte båda.

## Validering
Scenariot `citest-escalation` i CI-fixturen (en klient gör ett av varje). Vid en full `run.py`
kommer alla scenarier från samma käll-IP, så enumerering och manipulation delar `client` och regeln
slår. Testas av `detections/kustainer/run_kql.py`.

## Prioritet
Medel. Schemalagd (var 15:e minut). Tidig förvarning om ett riktat försök; eskalera om det följs av
fler regler för samma klient.

## Respons
1. Lista klientens händelser: både gissade ordrar och signaturförsök, i tidsordning.
2. Bekräfta att inget lyckades (nyckel + HMAC ska ha stoppat allt).
3. Blockera källan och höj uppmärksamheten – en klient som gör båda är ofta på väg mot mer.
