# Krokedil demo payments
Ett övningsbetalsätt för WooCommerce som kör mot en mock-betalleverantör. Pluginet visar hur en betalgateway hanterar olika svar, fel och säkerhet. Denna var gjord med hjälp av AI-assustent, Claude opus 4.8.

## Vad pluginet gör
Det här pluginet är en betallösning som kan hantera både inline-och-redirect flöden, även manuellt flöde. Detta plugin har funktion för att fungera både i blockkassan och shortcode-kassan. De tre lägen som finns är:

- **Manuellt:** inget API-anrop. Ordern sätts som *Pausad* och betalningen bekräftas manuellt.
- **Inline:** kunden stannar i kassan medan butikens server anropar betal-API:t.
- **Redirect:** kunden skickas till en betalsida och sedan tillbaka till butiken.

Varje utfall hanteras separat (godkänt, nekat, väntande, HTTP-fel, timeout och otolkbart svar) och ger en bestämd orderstatus och ordernotering, och en loggrad när **Loggning** är påslaget.

## Hur man laddar ned pluginet
1. Klona repot till pluginmappen. Kör från WordPress rotmapp: ```cd wp-content/plugins && git clone https://github.com/krokedil/Demo-payments-thyra.git```
2. Aktivera pluginet i WordPress under **Tillägg → Installerade tillägg**
3. Om du vill, ändra inställningarna under **WooCommerce → Inställningar → Betalningar → Krokedil Demo Payments**

## Hur man sätter upp mock-endpointen
Mock-endpointen finns i filerna mock-payment.php och mock-redirect.php

**Inline: `mock-payment.php`.** Svaret styrs av parametern `scenario`.
Tillgängliga scenarier: `approved`, `declined`, `pending`, `error500`, `error400`, `badjson` (200 med trasig JSON) och `timeout` (svarar efter 20 s, längre än gatewayens timeout på 15 s).

**Redirect: `mock-redirect.php`.** En betalsida med knapparna Godkänn och Neka.
1. Kopiera `mock-config.example.php` till `mock-config.php`.
2. Skapa en nyckel, till exempel med `openssl rand -hex 32`, och lägg in den som `shared_secret` i `mock-config.php`.
   Undvik tecken som `'` och `\`, eftersom de kan förstöra PHP-strängen.
   `mock-config.php` ignoreras av git, så nyckeln hamnar aldrig i repot.
3. Klistra in samma nyckel i inställningen **Delad hemlighet**.
4. Sätt endpoint-URL:en till filens adress, utan `scenario`.

## Manuell testlista

Kör listan efter ändringar i betalflödet, både i shortcode-kassan och i blockkassan. Använd en
testprodukt och mock-endpointsen ovan. Inga riktiga betalningar genomförs.

### Förberedelser

- [ ] Gatewayen är aktiverad under **WooCommerce → Inställningar → Betalningar → Krokedil Demo Payments** och **Loggning** är ikryssad.
- [ ] Mock-endpointsen svarar på en adress som WordPress-servern når, till exempel sajtens egen adress följt av `/wp-content/plugins/Demo-payments-thyra/mock-payment.php`.
- [ ] **Delad hemlighet** i inställningarna är samma som `shared_secret` i `mock-config.php`.
- [ ] Varukorgen innehåller en testprodukt. Öppna shortcode-kassans sida och en sida med WooCommerce Checkout-blocket.

### Kör i vardera kassan

**Manuellt läge** (Läge: Manuellt)

- [ ] Lägg beställningen: kunden kommer till tack-sidan, ordern är *Pausad* och tack-sidan visar texten i inställningen **Instruktioner**.
- [ ] Ordermejlet *Beställning pausad* visar samma text, både som HTML-mejl och som textmejl.

**Inline-läge** (Läge: Inline, Endpoint-URL: `…/mock-payment.php?scenario=<scenario>`)

- [ ] `approved`: ordern blir *Behandlas* och leverantörens referens (`TX…`) sparas som transaktions-ID.
- [ ] `pending`: ordern blir *Pausad* och kunden kommer till tack-sidan.
- [ ] `declined`: kunden stannar i kassan med ett felmeddelande och ordern blir *Misslyckad*.
- [ ] `error500` och `error400`: kunden stannar i kassan med ett generellt felmeddelande och ordern blir *Misslyckad*.
- [ ] `badjson`: ordern blir *Pausad* med en notering om okänt utfall, och kunden kommer till tack-sidan.
- [ ] `timeout`: efter cirka 15 sekunder blir ordern *Pausad* med en notering om okänt utfall. Kunden kan inte betala igen direkt, för att undvika dubbel debitering.
- [ ] Tom eller ogiltig Endpoint-URL: kunden stannar i kassan och ordern blir *Misslyckad*.

**Redirect-läge** (Läge: Redirect, Endpoint-URL: `…/mock-redirect.php`)

- [ ] Lägg beställningen: webbläsaren skickas till mock-betalsidan, som visar rätt ordernummer och belopp.
- [ ] Välj **Godkänn**: kunden kommer till tack-sidan och ordern blir *Behandlas* med transaktions-ID.
- [ ] Gör en ny beställning och välj **Neka**: kunden kommer tillbaka till kassan med ett felmeddelande och ordern blir *Misslyckad*.
- [ ] Ändra `amount` i adressfältet på betalsidan och ladda om: betalsidan svarar med 400 och att signaturen inte stämmer.
- [ ] Ändra `status` i retur-adressen till butiken: ordern ändras inte och noteringen visar att en retur med ogiltig signatur avvisades.
- [ ] Ladda om retur-adressen efter en godkänd betalning: kunden kommer till tack-sidan och ordern behandlas inte en gång till.
- [ ] Töm **Delad hemlighet** och lägg en beställning: kunden stannar i kassan och ordern blir *Misslyckad*.

### Instruktioner, CSS och kompatibilitet

- [ ] Ändra **Instruktioner** till en text med en radbrytning och lite HTML, till exempel `<strong>`. Lägg en order i manuellt läge: den nya texten syns på tack-sidan och i HTML-mejlet, med radbrytningen och fetstilen.
- [ ] Töm **Instruktioner**: tack-sidan och mejlet visar ingen instruktion, och inga tomma rader eller taggar blir kvar.
- [ ] `assets/css/frontend.css` laddas i kassan men inte på andra sidor (kontrollera i webbläsarens nätverksflik eller i sidans källkod).
- [ ] **WooCommerce → Inställningar → Avancerat → Funktioner** visar pluginet som kompatibelt med både HPOS och blockkassan.
- [ ] Under **Tillägg** går det inte att avaktivera WooCommerce medan pluginet är aktivt, och pluginet kan inte aktiveras utan WooCommerce.

### Efter varje utfall

- [ ] Kontrollera orderanteckningarna och **WooCommerce → Status → Loggar** (källan `krokedil-demo-payments`).
- [ ] Ikonen i shortcode-kassan är högst 30 px hög (blockkassan visar ingen ikon).
- [ ] `wp-content/debug.log` innehåller inga nya fel eller varningar från pluginet.
- [ ] Webbläsarens konsol visar inga fel, i varken shortcode-kassan eller blockkassan.

## Säkerhet

Betalflöden är attackmål, så pluginet gör flera kontroller. Telemetrin beskrivs i
[docs/telemetry.md](docs/telemetry.md); detektionsregler och attacker finns i [security/](security/).

### Signering och verifiering (redirect)
- **Ut:** förfrågan till betalsidan signeras med HMAC-SHA256 över `order_id | amount | return_url`
  med den delade hemligheten. Ändras ett fält på vägen blir signaturen ogiltig.
- **Tillbaka:** `handle_return()` räknar om en HMAC över `order_id | status | reference | amount`
  och jämför med `hash_equals()` (konstant tid). Stämmer den inte ändras inget, och försöket loggas.

### Fler kontroller i returen
- **Order-nyckel** (`key_is_valid()`): ingen kan begära någon annans order genom att gissa order-id.
- **Rätt betalsätt:** returen godtas bara om ordern faktiskt använder den här gatewayen.
- **Beloppskontroll:** även med giltig signatur jämförs beloppet med orderns summa, så en 390 kr-order
  inte kan betalas som 1 kr. Avviker beloppet blir utfallet `okänt` (on-hold), inte godkänt.
- **Idempotens:** en redan betald order hanteras inte en andra gång (t.ex. när kunden laddar om).
- **Saknad hemlighet:** utan delad hemlighet verifieras och godkänns ingenting.

### Indata, utdata och hemligheter
- Query-parametrar saneras (`sanitize_text_field( wp_unslash( … ) )`) och typkontrolleras; utdata
  escapas (`esc_html`/`esc_url`/`wp_kses`, `htmlspecialchars()` i mock-sidan utanför WordPress).
- Ingen nonce i returen, med flit — anropet kommer från leverantören, inte ett formulär på sajten;
  skyddet är i stället order-nyckeln plus HMAC-signaturen.
- Den delade hemligheten ligger i git-ignorerade `mock-config.php` och syns aldrig i loggar.

### Telemetri
`KDP_Security_Events::emit()` skriver JSON-rader om säkerhetshändelser till konstanten
`KDP_SECURITY_LOG` (se [docs/telemetry.md](docs/telemetry.md)). IP:n loggas som
`hash_hmac('sha256', ip, wp_salt())` — hashad med en sajtunik nyckel, inte i klartext. `LOCK_EX`
hindrar att parallella anrop blandar ihop rader, loggen ligger utanför webbroten, och ett skrivfel
stoppar aldrig ett köp.

## phpcs och PHPStan

Installera utvecklingsberoendena med `composer install`. Kör sedan, i pluginmappen:

```sh
./vendor/bin/phpcs              # WordPress-standarden, regler i phpcs.xml.dist
./vendor/bin/phpcbf             # rättar formateringsfel automatiskt
./vendor/bin/phpstan analyse    # PHPStan, inställningar i phpstan.neon.dist
```

phpcs undantar alla filer som matchar `mock-*.php` (`mock-payment.php`, `mock-redirect.php`,
`mock-config.php`, `mock-config.example.php` och `assets/html/mock-redirect.php`), eftersom de körs utanför WordPress.
Inga regler i WordPress-standarden är avstängda. Där en regel inte passar finns en
`// phpcs:ignore` med en kort motivering i koden.
PHPStan använder WordPress- och WooCommerce-stubs och körs på nivå 9.

| Körsätt | Resultat |
|---|---|
| PHPStan på originalkoden | Klarar inte nivå 0 (89 fel). Klasserna låg inuti `kdp_init()`, så PHPStan hittade dem inte. |
| PHPStan efter kodändringar | Nivå 9, 0 fel |


## Ofärdigt och kända begränsningar

Ärligt, eftersom det hör till ett säkerhetsarbete. Både replay och race *upptäcks* av
detektionsreglerna i [security/detections/](security/detections/) även där koden inte förhindrar dem.

- **Replay:** returens signatur innehåller ingen tidsstämpel eller engångsnyckel. En gammal, giltigt
  signerad "approved"-länk kan spelas upp igen om ordern hamnat i ett obetalt läge (t.ex. avbruten).
  En riktig leverantör ska bara kunna signera ett godkännande en gång.
- **Race / dubbelklick:** `is_paid()`-kontrollen i returen är inte atomär. Flera parallella returer
  kan hinna förbi den innan ordern hunnit sättas som betald, vilket kan ge dubbla godkännanden.
  Inget serversideskydd mot två samtidiga betalförsök.
- **Inga webhooks:** om kunden stänger fliken efter betalning i redirect-läget får butiken aldrig veta det.
- **Mock-filerna hör inte hemma i produktion** (`mock-redirect.php`, `mock-payment.php`): de spelar
  betalleverantör och innehåller testlogik; de ska aldrig följa med till en riktig butik.
