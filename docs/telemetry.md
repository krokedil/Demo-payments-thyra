# Säkerhetstelemetri

Pluginet skriver säkerhetshändelser till en loggfil, en JSON-rad per händelse. Syftet är att
kunna se attacker mot betalflödet i efterhand: replay, manipulation, enumerering, card testing
och race conditions.

Loggningen är på bara om konstanten `KDP_SECURITY_LOG` (sökväg till loggfilen) är satt.

## Fält som finns i alla händelser

| Fält | Exempel | Varför |
|---|---|---|
| `ts` | `2026-12-02T15:04:05.123Z` | När det hände. Millisekunder behövs för att se race, när flera anrop kommer samtidigt. |
| `event` | `return_received` | Vad som hände. |
| `order_id` | `123` | Vilken order det gäller. |
| `client` | `3f9a1c0d7e2b4a61` | Hash av kundens IP-adress. Visar att samma klient gör många försök, utan att IP-adressen sparas. |
| `run` | `20261202-race` | Bara vid testkörningar. Kommer från headern `X-KDP-Run-Id` och gör att ett scenario går att filtrera fram. Saknas i normal trafik. |

## Händelser

| Händelse | När | Extra fält | Hot |
|---|---|---|---|
| `checkout_started` | Kunden lägger ordern | `mode`, `amount` | Card testing |
| `redirect_issued` | Kunden skickas till betalsidan | `amount` | Manipulation |
| `return_received` | Kunden kommer tillbaka från betalsidan | `status` | Replay, race |
| `return_invalid_order` | Ordern finns inte, fel nyckel eller fel betalsätt | – | Enumerering |
| `return_signature_invalid` | Signaturen stämmer inte | `status` | Manipulation |
| `return_amount_mismatch` | Signaturen stämmer men beloppet är fel | `amount`, `expected` | Manipulation |
| `return_already_paid` | Ordern är redan betald | – | Replay, race |
| `outcome_approved` | Godkänd | `previous_status` | Race, replay |
| `outcome_pending` | Väntar på bekräftelse | `previous_status` | – |
| `outcome_declined` | Nekad | `previous_status` | Card testing |
| `outcome_error` | Tekniskt fel | `previous_status` | – |
| `outcome_unknown` | Okänt utfall | `previous_status` | Manipulation |

### Extra fält

- **`mode`**: `manual`, `inline` eller `redirect`.
- **`amount`**: beloppet. Card testing syns som många små belopp.
- **`expected`**: orderns riktiga belopp, att jämföra med `amount`.
- **`status`**: statusen som stod i retur-URL:en. Visar vad någon försökte sätta.
- **`previous_status`**: orderns status innan utfallet. Två `outcome_approved` för samma order
  betyder race. `outcome_approved` på en order som var `cancelled` eller `failed` betyder replay.

## Hur hoten syns i loggen

| Hot | Mönster |
|---|---|
| Replay | `return_already_paid`, eller `outcome_approved` med `previous_status` `cancelled`/`failed` |
| Manipulation | `return_signature_invalid` eller `return_amount_mismatch` |
| Enumerering | Många `return_invalid_order` från samma `client` |
| Card testing | Många `checkout_started` och `outcome_declined` från samma `client` |
| Race | Flera `outcome_approved` för samma `order_id` |

## Vad som inte loggas

| Loggas inte | Varför |
|---|---|
| IP-adress i klartext | Personuppgift. I stället loggas `client` = `hash_hmac('sha256', ip, wp_salt())`, avkortad. `wp_salt()` är en hemlig, sajtunik nyckel, så hashen går inte att vända genom att pröva alla IPv4-adresser – det kräver nyckeln. Räcker för att se att samma klient återkommer. |
| Order-nyckel och hela retur-URL:en | Nyckeln fungerar som ett lösenord till ordern. |
| Signatur och delad hemlighet | Behövs inte, och hemligheten får aldrig läcka. |
| Namn, e-post, adress | Personuppgifter som inte behövs för att upptäcka attacker. |

## Säkerhet i själva loggningen

- **JSON-kodning:** radbrytningar i en parameter kan inte skapa falska loggrader.
- **Låst skrivning (`LOCK_EX`):** samtidiga anrop blandar inte ihop raderna.
- **Loggfilen ligger utanför webbroten:** den kan inte laddas ner.
- **Fel ignoreras:** om loggen inte går att skriva kan kunden ändå betala.

## Följa loggen

```sh
tail -f logs/security.log | jq
```
