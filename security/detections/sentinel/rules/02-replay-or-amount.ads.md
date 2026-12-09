# ADS: Replay eller beloppsmanipulation

Regel: [`02-replay-or-amount.kql`](02-replay-or-amount.kql)

## Hypotes
En angripare som spelar upp en gammal godkänd länk mot en avbruten order ger `outcome_approved`
med `previous_status=cancelled`. En som ändrar beloppet ger `return_amount_mismatch`.

## Mål
Upptäcka när en order godkänns på fel grund: antingen att en gammal, giltigt signerad "approved"-
länk spelas upp mot en order som inte längre är betald, eller att ett godkännande sker med ett
belopp som inte matchar ordern. Båda betyder att pengar kan ha hanterats fel.

## Kategorisering
- CWE-294 Authentication Bypass by Capture-replay (replay).
- CWE-345 Insufficient Verification of Data Authenticity (belopp).
- Ingen exakt MITRE ATT&CK-teknik; detta är en applikationslogik-attack.

## Strategi
Pluginet loggar `return_amount_mismatch` när signaturen stämmer men beloppet inte gör det, och
`previous_status` på varje utfall. En uppspelad länk syns som ett `outcome_approved` där ordern
redan var `cancelled`. Regeln larmar på endera.

## Teknisk kontext
Tabell `KDP_Payments_CL`. Fält: `event`, `previous_status`, `order_id`, `client`, `amount`,
`expected`. Signaturen verifieras med HMAC i `handle_return()`; den här regeln ser bara utfallen,
inte hemligheten.

## Blinda fläckar och antaganden
- Fångar inte replay mot en order som hunnit bli betald igen innan länken spelas upp (då stoppar
  `is_paid()` och inget `outcome_approved` skrivs).
- `previous_status == "failed"` är medvetet UTE: en nekad-och-sedan-ombetald order är ett giltigt
  flöde. Bara `cancelled`.
- Antar att telemetrin är på (`KDP_SECURITY_LOG` satt).

## Falska positiva
Låg risk. En legitim avbruten-och-ombetald order är ovanlig, men möjlig; verifieras i responsen.

## Validering
Scenariot `replay` i `attacks/run.py` framkallar den (kräver application password). Testas av
`detections/kustainer/run_kql.py`. Baseline innehåller "nekad, sedan godkänd" för att bevisa att
`failed` inte triggar.

## Prioritet
Hög. NRT-regel – ska larma direkt, eftersom pengar kan ha bytt ägare just nu.

## Respons
1. Öppna ordern och läs statushistoriken: var den `cancelled` före godkännandet?
2. Kontrollera om pengar faktiskt rört sig (`payment_complete`, transaktions-ID hos leverantören).
3. Håll eller återbetala ordern vid behov; eskalera till fraud/finance.
4. Vid bekräftad replay: blockera källan och se över att leverantören bara signerar ett godkännande
   en gång per betalning.
