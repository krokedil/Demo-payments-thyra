# ADS: Race – dubbelt godkännande

Regel: [`04-race-double-approval.kql`](04-race-double-approval.kql)

## Hypotes
Parallella returer mot samma order ger ≥ 2 `outcome_approved` för samma `order_id` inom 60 sekunder.

## Mål
Upptäcka när samma order godkänns mer än en gång inom kort tid, vilket betyder att parallella
returer hunnit förbi `is_paid()`-spärren innan ordern hann markeras som betald.

## Kategorisering
- CWE-362 Race Condition, CWE-367 TOCTOU.
- Ej MITRE/OWASP OAT; applikationslogik-brist.

## Strategi
En normal order godkänns exakt en gång. Två eller fler `outcome_approved` för samma `order_id`
inom 60 sekunder är alltid onormalt. Regeln grupperar enbart på `order_id` – grupperar man även
på `client` missas racet om de parallella anropen kommer från olika klienter.

## Teknisk kontext
Tabell `KDP_Payments_CL`. Fält: `event == "outcome_approved"`, `order_id`, `client` (samlas i
`make_set` för analytikern), tidsstämpel.

## Blinda fläckar och antaganden
- Fångar bara race som faktiskt ledde till dubbla godkännanden; ett race som tappades på annat
  sätt syns inte här.
- Antar att klockan/tidsstämplarna är tillräckligt fina (telemetrin loggar millisekunder).

## Falska positiva
Mycket låg. Ett andra godkännande inom 60 s för samma order är i praktiken alltid fel.

## Validering
Scenariot `race` i `attacks/run.py` (5 parallella returer). Larmar bara om race-buggen faktiskt
gick att vinna, därför rapporteras den utan att tvinga fram fel i testet.

## Prioritet
Hög. NRT-regel – ska larma direkt, eftersom det kan innebära dubbel leverans eller felaktig
bokföring.

## Respons
1. Öppna ordern: hur många gånger `payment_complete` kördes, drogs lagret flera gånger?
2. Rätta ordern (lager, ev. återbetalning av dubbletter).
3. Eskalera till utveckling: `is_paid()`-kontrollen behöver göras atomär (lås per order).
