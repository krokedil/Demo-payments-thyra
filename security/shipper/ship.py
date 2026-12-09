#!/usr/bin/env python3
"""Skickar säkerhetsloggen till Azure Monitor / Log Analytics (tabellen KDP_Payments_CL),
där detektionsreglerna i ../detections/ körs i Sentinel.

Skillnad mot ../detections/kustainer/: Kustainer är för lokalt test utan moln. Den här
shippern skickar raderna till ett RIKTIGT, redan uppsatt Log Analytics/Sentinel (ad-lab).

Inga hemligheter i koden: DefaultAzureCredential använder din `az login`. Skriptet kommer ihåg
hur långt i loggen det hunnit i en offset-fil, så omstart inte skickar om allt.

Miljövariabler:
    KDP_DCE_ENDPOINT   Logs Ingestion-URL:en från din Data Collection Endpoint.
    KDP_DCR_ID         DCR:ns immutableId (börjar med dcr-).
    KDP_SECURITY_LOG   Sökväg till security.log.

Körning (se README.md för portaluppsättningen först):
    pip install azure-identity azure-monitor-ingestion
    az login
    python3 ship.py            # följer loggen, skickar var 30:e sekund
    python3 ship.py --once      # skickar det som finns och avslutar
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.monitor.ingestion import LogsIngestionClient

STREAM = "Custom-KDP_Payments_CL"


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


def env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Saknar miljövariabeln {name}. Se README.md eller fyll i .env.")
    return value


def ship_once(client: LogsIngestionClient, rule_id: str, log: Path, state: Path) -> int:
    """Skickar de hela rader som tillkommit sedan förra gången. Returnerar antal skickade rader."""
    offset = int(state.read_text()) if state.exists() else 0
    data = log.read_bytes()[offset:]

    end = data.rfind(b"\n")  # skicka bara kompletta rader; en halvskriven rad väntar till nästa varv
    if end == -1:
        return 0

    chunk = data[: end + 1]
    rows = [json.loads(line) for line in chunk.decode("utf-8").splitlines() if line.strip()]
    if rows:
        client.upload(rule_id=rule_id, stream_name=STREAM, logs=rows)
        print(f"Skickade {len(rows)} rader")
    state.write_text(str(offset + end + 1))
    return len(rows)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Skickar security.log till Log Analytics.")
    parser.add_argument("--once", action="store_true", help="skicka en gång och avsluta")
    parser.add_argument("--interval", type=int, default=30, help="sekunder mellan varje varv (loop-läge)")
    args = parser.parse_args(argv)

    load_dotenv()
    endpoint = env("KDP_DCE_ENDPOINT")
    rule_id = env("KDP_DCR_ID")
    log = Path(env("KDP_SECURITY_LOG"))
    state = log.with_name(log.name + ".offset")  # kommer ihåg var vi slutade

    if not log.exists():
        sys.exit(f"Hittar inte loggen: {log}")

    client = LogsIngestionClient(endpoint, DefaultAzureCredential())

    if args.once:
        ship_once(client, rule_id, log, state)
        return 0

    print(f"Följer {log} → {STREAM}. Avbryt med Ctrl+C.")
    while True:
        ship_once(client, rule_id, log, state)
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
