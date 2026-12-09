# runbooks

En runbook per regel: vad analytikern gör när larmet kommer. ADS-filen (`sentinel/rules/*.ads.md`)
förklarar *varför* regeln finns; runbooken är *hur* man hanterar ett larm i drift.

Alla runbooks följer samma steg: **Triage → Bekräfta sann positiv → Stäng falsk positiv →
Inneslutning → Eskalering.** KQL-frågorna är färdiga att klistra in i Sentinel → Logs; byt ut
`<client>`/`<order_id>` mot värdena från incidenten.

| Regel | Runbook | Allvarlighetsgrad |
|---|---|---|
| KDP-001 Signaturmanipulation | [KDP-001.md](KDP-001.md) | Medel |
| KDP-002 Replay / belopp | [KDP-002.md](KDP-002.md) | Hög |
| KDP-003 Card testing | [KDP-003.md](KDP-003.md) | Medel |
| KDP-004 Race / dubbelgodkännande | [KDP-004.md](KDP-004.md) | Hög |
| KDP-005 Enumerering | [KDP-005.md](KDP-005.md) | Medel |
| KDP-006 Avvikande nekandegrad | [KDP-006.md](KDP-006.md) | Medel |
| KDP-007 Eskalerande klient | [KDP-007.md](KDP-007.md) | Medel |

## En sak att veta om `client`

`client` är en **hash** av IP-adressen (`hash_hmac('sha256', REMOTE_ADDR, wp_salt())`), inte en
riktig IP – ett medvetet integritetsval (se [../../../docs/telemetry.md](../../../docs/telemetry.md)).
Den går att korrelera *inom* telemetrin, men för att faktiskt blockera en IP måste man matcha
tidsstämpeln mot webbserverns/omvänd-proxyns åtkomstlogg utanför det här systemet. Varje runbook
som säger "blockera källan" menar det steget.
