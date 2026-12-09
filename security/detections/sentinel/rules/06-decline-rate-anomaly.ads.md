# ADS: Avvikelse i nekandegrad (distribuerad card testing)

Regel: [`06-decline-rate-anomaly.kql`](06-decline-rate-anomaly.kql)

## Hypotes
Distribuerad card testing höjer butikens nekandegrad över det inlärda normalläget, även när varje
enskild `client` ligger under tröskeln i regel 3.

## Mål
Upptäcka distribuerad card testing: en angripare som sprider försöken över många IP:n så att varje
enskild klient hamnar under regel 3:s tröskel, men som sammantaget höjer butikens nekandegrad.

## Kategorisering
- OWASP OAT-001 Carding (distribuerad variant).

## Strategi
Titta på butiken som helhet i stället för per klient. `series_decompose_anomalies` lär sig ett
normalmönster för andelen nekade betalningar per timme och flaggar plötsliga toppar. Icke-
tröskelbaserad: den jämför mot inlärt normalläge, inte mot ett fast tal, och kringgås därför inte
genom att hålla sig under en gräns per IP.

## Teknisk kontext
Tabell `KDP_Payments_CL`. `make-series` över `outcome_approved`/`outcome_declined` i 1-timmessteg,
`series_divide` för kvoten, `series_decompose_anomalies(..., 2.5)`, filtrerar `Flags == 1` (toppar).

## Blinda fläckar och antaganden
- **Kräver en baseline över flera dygn.** Utan ett inlärt normalmönster är resultatet meningslöst.
- Långsam att reagera (timupplösning); fångar trender, inte enskilda minuter.
- En angripare som höjer nekandegraden långsamt över lång tid kan smyga under avvikelsegränsen.

## Falska positiva
Måttlig. En kampanj, ett trasigt betalsätt eller en helgtopp kan höja nekandegraden legitimt.
Kräver att en analytiker tolkar sammanhanget.

## Validering
Testas INTE av `run_kql.py`/`validate.py` på en kort attackkörning – den behöver tidsserien.
Validera genom att generera baseline-trafik över flera dygn och sedan köra ett distribuerat
`card_testing` från flera källor.

## Prioritet
Medel. Schemalagd (en gång i timmen). Komplement till regel 3, inte ersättning.

## Respons
1. Bekräfta toppen: är den bred (många klienter) och tät i tid?
2. Uteslut legitima orsaker (kampanj, trasigt betalsätt).
3. Vid bekräftad distribuerad carding: samarbeta med leverantören, överväg hårdare kassakontroll.
