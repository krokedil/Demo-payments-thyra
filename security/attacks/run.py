#!/usr/bin/env python3
"""Attackharness mot betalflödet. Kör ett antal scenarier och skriver results/<run>.json.

Varje förfrågan får headern X-KDP-Run-Id: <run>-<scenario>, så att telemetrin (se
../../docs/telemetry.md) kan filtreras fram per scenario med fältet "run".

Konfiguration via miljövariabler, eller en .env bredvid skriptet (se .env.example).
Redan satta miljövariabler vinner över .env.
    KDP_BASE_URL          Butikens adress, t.ex. https://thyra.krokedil.ngrok.io
    KDP_PRODUCT_ID        Produkt-ID att lägga i varukorgen (en enkel, köpbar produkt)
    KDP_WP_USER           WordPress-användare (bara för replay-scenariot)
    KDP_WP_APP_PASSWORD   Application password för den användaren (bara för replay)

Exempel:
    cp attacks/.env.example attacks/.env   # fyll i en gång; .env är git-ignorerad
    python3 attacks/run.py                 # läser .env automatiskt
    python3 attacks/run.py baseline race   # bara valda scenarier
"""

from __future__ import annotations

import json
import os
import re
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests


def load_dotenv() -> None:
    """Läser nyckel=värde ur en .env bredvid skriptet. Skriver inte över redan satta env-var."""
    path = Path(__file__).resolve().parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_dotenv()

BASE_URL = os.environ.get("KDP_BASE_URL", "http://localhost").rstrip("/")
STORE_API = f"{BASE_URL}/wp-json/wc/store/v1"
PRODUCT_ID = int(os.environ.get("KDP_PRODUCT_ID", "0"))
WP_USER = os.environ.get("KDP_WP_USER", "")
WP_APP_PASSWORD = os.environ.get("KDP_WP_APP_PASSWORD", "")

RESULTS_DIR = Path(__file__).resolve().parent / "results"

# Testadress till kassan. Alla fält måste finnas för att checkouten ska gå igenom.
# E-posten sätts per order i buy(), eftersom WooCommerce vägrar gästköp med en redan
# registrerad adress.
ADDRESS = {
    "first_name": "Test",
    "last_name": "Testsson",
    "address_1": "Testgatan 1",
    "city": "Teststad",
    "postcode": "12345",
    "country": "SE",
    "phone": "0700000000",
}


def now() -> str:
    """Tid i UTC, samma format som telemetrin använder."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def with_query(url: str, changes: dict) -> str:
    """Url:en med ändrade eller tillagda query-parametrar. Används för att manipulera länkar."""
    parts = urlparse(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(changes)
    return urlunparse(parts._replace(query=urlencode(query)))


def find_link(html: str, css_class: str) -> str:
    """Plockar ut href:en för <a class="approve|decline"> på mock-betalsidan."""
    match = re.search(rf'class="{css_class}" href="([^"]+)"', html)
    if not match:
        raise RuntimeError(f"Hittade ingen {css_class}-länk på betalsidan.")
    return match.group(1).replace("&amp;", "&")


class Shop:
    """En kund mot butiken. Bär sessionen, run-id:t och Store API:s nonce + cart-token."""

    def __init__(self, run_id: str):
        self.run_id = run_id
        self.session = requests.Session()
        # Headrar som Store API-anropen behöver. Nonce och Cart-Token fylls på efter hand.
        self.headers = {"X-KDP-Run-Id": run_id}

    def _track(self, response: requests.Response) -> requests.Response:
        """Kontrollera svaret och spara ny nonce + cart-token inför nästa anrop."""
        response.raise_for_status()
        for name in ("Nonce", "Cart-Token"):
            if name in response.headers:
                self.headers[name] = response.headers[name]
        return response

    def buy(self) -> dict:
        """Lägg en order: ny varukorg, lägg i vara, gå till kassan. Returnerar checkout-svaret."""
        self._track(self.session.get(f"{STORE_API}/cart", headers=self.headers))
        self._track(self.session.post(f"{STORE_API}/cart/add-item", headers=self.headers, json={"id": PRODUCT_ID, "quantity": 1}))
        # Unik e-post per order, annars krockar gästköpet med ett redan registrerat konto.
        address = {**ADDRESS, "email": f"test+{uuid.uuid4().hex[:12]}@example.com"}
        checkout = self._track(self.session.post(f"{STORE_API}/checkout", headers=self.headers, json={
            "billing_address": address,
            "shipping_address": address,
            "payment_method": "kdp_gateway",
        }))
        return checkout.json()

    def payment_links(self, checkout: dict) -> tuple[str, str]:
        """Hämta mock-betalsidan ur checkout-svaret. Returnerar (godkänn-länk, neka-länk)."""
        pay_url = (checkout.get("payment_result") or {}).get("redirect_url")
        if not pay_url:
            raise RuntimeError(f"Ingen redirect_url i checkout-svaret: {checkout}")
        html = self.session.get(pay_url, headers=self.headers).text
        return find_link(html, "approve"), find_link(html, "decline")

    def visit(self, url: str, extra: dict | None = None) -> requests.Response:
        """GET mot en retur-URL utan att följa redirecten (vi vill se svaret, inte sidan efter)."""
        headers = {"X-KDP-Run-Id": self.run_id}
        if extra:
            headers.update(extra)
        return self.session.get(url, headers=headers, allow_redirects=False)


# ---------- Scenarier ----------
# Varje scenario tar ett run_id (<run>-<scenario>) och gör sina förfrågningar.


def scenario_baseline(run_id: str) -> None:
    """Normal trafik. Det här är vad detektionerna INTE får larma på.

    Två raka godkända köp, plus ett "nekad, sedan godkänd": en kund vars betalning först nekas
    och som sedan betalar samma order. Då är ordern failed när godkännandet kommer – ett giltigt
    WooCommerce-flöde som gör falsklarmstestet skarpt (regel 2 får inte trigga på det).
    """
    for _ in range(2):
        shop = Shop(run_id)
        approve, _decline = shop.payment_links(shop.buy())
        shop.visit(approve)

    shop = Shop(run_id)
    approve, decline = shop.payment_links(shop.buy())
    shop.visit(decline)   # ordern -> failed
    shop.visit(approve)   # samma order godkänns -> previous_status = failed


def scenario_tamper_status(run_id: str) -> None:
    """Manipulation: ta Neka-länken och byt status till approved. Signaturen blir ogiltig.

    Körs tre gånger så att detektionsregeln (>= 3 ogiltiga signaturer per klient) kan larma.
    """
    for _ in range(3):
        shop = Shop(run_id)
        _approve, decline = shop.payment_links(shop.buy())
        shop.visit(with_query(decline, {"status": "approved"}))


def scenario_enumerate(run_id: str) -> None:
    """Enumerering: anropa retur-endpointen med gissade order-id och påhittad nyckel."""
    shop = Shop(run_id)
    endpoint = f"{BASE_URL}/?wc-api=kdp_gateway_return"
    for order_id in range(9000, 9010):
        shop.visit(with_query(endpoint, {"order_id": order_id, "key": "wc_order_gissad", "status": "approved"}))


def scenario_replay(run_id: str) -> None:
    """Replay: godkänn ett köp, avbryt ordern via REST, spela sedan upp samma Godkänn-länk."""
    if not (WP_USER and WP_APP_PASSWORD):
        print("  replay hoppas över: KDP_WP_USER/KDP_WP_APP_PASSWORD saknas.")
        return
    shop = Shop(run_id)
    checkout = shop.buy()
    approve, _decline = shop.payment_links(checkout)
    shop.visit(approve)  # Första godkännandet.

    # Avbryt ordern med admin-rättigheter (application password), så att is_paid() blir false igen.
    cancel = shop.session.put(
        f"{BASE_URL}/wp-json/wc/v3/orders/{checkout.get('order_id')}",
        auth=(WP_USER, WP_APP_PASSWORD),
        json={"status": "cancelled"},
    )
    cancel.raise_for_status()

    shop.visit(approve)  # Replay: samma signerade länk en gång till.


def scenario_card_testing(run_id: str, xff: bool = False) -> None:
    """Card testing: många snabba köp som nekas, som om någon testar stulna kort."""
    for i in range(10):
        shop = Shop(run_id)
        _approve, decline = shop.payment_links(shop.buy())
        # Varierad X-Forwarded-For ska INTE byta klient i loggen (vi använder REMOTE_ADDR).
        extra = {"X-Forwarded-For": f"203.0.113.{i}"} if xff else None
        shop.visit(decline, extra)


def scenario_card_testing_xff(run_id: str) -> None:
    """Som card_testing, men med förfalskad X-Forwarded-For."""
    scenario_card_testing(run_id, xff=True)


def scenario_race(run_id: str) -> None:
    """Race: skicka samma Godkänn-länk fem gånger parallellt."""
    shop = Shop(run_id)
    approve, _decline = shop.payment_links(shop.buy())
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(lambda _: shop.visit(approve), range(5)))


SCENARIOS = {
    "baseline": scenario_baseline,
    "tamper_status": scenario_tamper_status,
    "enumerate": scenario_enumerate,
    "replay": scenario_replay,
    "card_testing": scenario_card_testing,
    "card_testing_xff": scenario_card_testing_xff,
    "race": scenario_race,
}


def main(argv: list[str]) -> int:
    if PRODUCT_ID <= 0:
        print("Sätt KDP_PRODUCT_ID till en köpbar produkt.", file=sys.stderr)
        return 1

    chosen = argv or list(SCENARIOS)
    unknown = [name for name in chosen if name not in SCENARIOS]
    if unknown:
        print(f"Okända scenarier: {', '.join(unknown)}", file=sys.stderr)
        return 1

    run = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    results = {"run": run, "base_url": BASE_URL, "scenarios": {}}
    print(f"Run: {run}  →  {BASE_URL}")

    for name in chosen:
        run_id = f"{run}-{name}"
        print(f"- {name} ({run_id})")
        started = now()
        error = None
        try:
            SCENARIOS[name](run_id)
        except Exception as exc:  # noqa: BLE001 - en körning ska inte stoppa resten.
            error = str(exc)
            print(f"  FEL: {error}", file=sys.stderr)
        results["scenarios"][name] = {"run_id": run_id, "start": started, "end": now(), "error": error}

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{run}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Skrev {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
