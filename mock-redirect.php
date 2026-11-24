<?php
/**
 * Mock-betalsida som spelar betalleverantör i redirect-läget.
 * Knapparna skickar tillbaka kunden till return_url med:
 *   &status=approved&transaction_id=TX1234   eller   &status=declined
 */
// Samma nyckel som i gatewayens inställningar. I verkligheten är det leverantören
// som skapar nyckeln, och butiken klistrar in den i sina inställningar.
// Nyckeln ligger i mock-config.php, som git ignorerar, så att den aldrig hamnar i repot.
$config = is_readable(__DIR__ . '/mock-config.php') ? require __DIR__ . '/mock-config.php' : [];
$secret = is_array($config) ? (string) ($config['shared_secret'] ?? '') : '';

if ('' === $secret) {
    // Utan nyckel kan inget signeras, så sidan avbryter i stället för att signera med en tom nyckel.
    http_response_code(500);
    exit('Mock-betalsidan saknar nyckel. Kopiera mock-config.example.php till mock-config.php.');
}
define('SHARED_SECRET', $secret);

$return_url = $_GET['return_url'] ?? '';
$order_id = $_GET['order_id'] ?? '?';
$amount = $_GET['amount'] ?? '?';
// Engångs-ID för betalförsöket. Skickas tillbaka till butiken, som bara godtar det en gång.
$attempt = $_GET['attempt'] ?? '';

// Skicka bara tillbaka till riktiga webbadresser (inte t.ex. javascript:).
$scheme = parse_url($return_url, PHP_URL_SCHEME); //parsar url
// Om scheme inte http/https, skicka 400.
if (!in_array($scheme, ['http', 'https'], true)) {
    http_response_code(400);
    exit('Ogiltig eller saknad return_url.');
}

// Verifiera att förfrågan kommer från butiken och inte har ändrats på vägen.
$signature = $_GET['signature'] ?? '';
$expected = hash_hmac('sha256', implode('|', [$order_id, $amount, $attempt, $return_url]), SHARED_SECRET);

if (!hash_equals($expected, $signature)) {
    http_response_code(400);
    echo 'Ogiltig förfrågan: signaturen stämmer inte. Ingen betalning har gjorts.';
    exit;
}

// Bygger länken tillbaka till butiken med resultatet.
function result_link($return_url, $params)
{
    $sep = (strpos($return_url, '?') === false) ? '?' : '&';
    // Escapas i mallen, när länken skrivs ut.
    return $return_url . $sep . http_build_query($params);
}

// Signerar resultatet: order, status, referens, belopp och försök.
// Ändras något av dem på vägen tillbaka blir signaturen ogiltig.
function sign_result($order_id, $status, $transaction_id, $amount, $attempt)
{
    $data = implode('|', [$order_id, $status, $transaction_id, $amount, $attempt]);
    return hash_hmac('sha256', $data, SHARED_SECRET);
}

function signed_link($return_url, $order_id, $status, $transaction_id, $amount, $attempt)
{
    return result_link($return_url, [
        'status' => $status,
        'transaction_id' => $transaction_id,
        'amount' => $amount,
        'attempt' => $attempt,
        'signature' => sign_result($order_id, $status, $transaction_id, $amount, $attempt),
    ]);
}

$approve_url = signed_link($return_url, $order_id, 'approved', 'TX' . random_int(1000, 9999), $amount);
$decline_url = signed_link($return_url, $order_id, 'declined', '', $amount);
?>
<!doctype html>
<html lang="sv">

<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Mock-betalsida</title>
    <style>
        body {
            font-family: sans-serif;
            max-width: 400px;
            margin: 60px auto;
            padding: 0 16px;
        }

        a {
            display: block;
            margin: 12px 0;
            padding: 14px;
            border-radius: 6px;
            text-align: center;
            text-decoration: none;
            color: #fff;
            font-weight: bold;
        }

        .approve {
            background: #2e7d32;
        }

        .decline {
            background: #c62828;
        }
    </style>
</head>

<body>
    <h1>Mock-betalning</h1>
    <p>Order <strong><?= htmlspecialchars($order_id) ?></strong><br>
        Belopp <strong><?= htmlspecialchars($amount) ?></strong></p>

    <a class="approve" href="<?= $approve_url ?>">Godkänn</a>
    <a class="decline" href="<?= $decline_url ?>">Neka</a>
</body>

</html>