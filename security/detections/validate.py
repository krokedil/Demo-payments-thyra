#!/usr/bin/env python3
"""Lokal validering av detektionsreglerna i sentinel/rules/.

Varje regel finns i en .kql-fil som körs på riktigt i Sentinel. Här speglas samma logik i
Python och körs mot säkerhetsloggen från en attackkörning, så att man kan kontrollera två
saker UTAN molnet:

  1. Ingen regel larmar på baseline (normal trafik)  -> inga falska positiva. Detta är kravet;
     bryts det blir exit-koden 1.
  2. Vilka regler som larmar på hela attackkörningen  -> rapporteras. Regel 2 (replay) kräver
     att replay-scenariot kördes med application password, och regel 4 (race) larmar bara om
     själva race-buggen faktiskt gick att vinna. Därför rapporteras de utan att tvinga fram fel.

Python-logiken och .kql-filen är två implementationer av samma regel. .kql:en är sanningen
som körs i Sentinel; den här filen är ett snabbt, molnfritt test av samma idé.

Användning:
    python3 detections/validate.py
    python3 detections/validate.py --log ../../../../logs/security.log
    KDP_SECURITY_LOG=.../security.log python3 detections/validate.py ../attacks/results/<run>.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent.parent / "attacks" / "results"


def parse_ts(value: str) -> datetime:
    """Loggens tidsstämpel, t.ex. 2026-12-02T14:35:48.599Z."""
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")


# ---------- Reglerna, speglade från sentinel/rules/*.kql ----------
# Varje regel tar loggrader och returnerar en lista med träffar (tom lista = inget larm).


def rule_signature(rows: list[dict]) -> list:
    """01: >= 3 return_signature_invalid per klient."""
    per_client = defaultdict(int)
    for r in rows:
        if r.get("event") == "return_signature_invalid":
            per_client[r.get("client")] += 1
    return [c for c, n in per_client.items() if n >= 3]


def rule_replay_or_amount(rows: list[dict]) -> list:
    """02: belopp stämmer inte, eller godkännande på en redan avbruten order.

    Bara previous_status == "cancelled". "failed" är UTE: en nekad och sedan ombetald order
    är ett giltigt flöde och skulle ge falsklarm.
    """
    return [
        r for r in rows
        if r.get("event") == "return_amount_mismatch"
        or (r.get("event") == "outcome_approved" and r.get("previous_status") == "cancelled")
    ]


def rule_card_testing(rows: list[dict]) -> list:
    """03: >= 5 olika nekade ordrar per klient."""
    orders = defaultdict(set)
    for r in rows:
        if r.get("event") == "outcome_declined":
            orders[r.get("client")].add(r.get("order_id"))
    return [c for c, o in orders.items() if len(o) >= 5]


def rule_race(rows: list[dict]) -> list:
    """04: >= 2 outcome_approved för samma order_id inom 60 sekunder."""
    times = defaultdict(list)
    for r in rows:
        if r.get("event") == "outcome_approved":
            times[r.get("order_id")].append(parse_ts(r["ts"]))
    hits = []
    for order_id, stamps in times.items():
        if len(stamps) >= 2 and (max(stamps) - min(stamps)).total_seconds() <= 60:
            hits.append(order_id)
    return hits


def rule_enumeration(rows: list[dict]) -> list:
    """05: >= 5 return_invalid_order per klient."""
    per_client = defaultdict(int)
    for r in rows:
        if r.get("event") == "return_invalid_order":
            per_client[r.get("client")] += 1
    return [c for c, n in per_client.items() if n >= 5]


# namn, funktion, .kql-fil, och om en utebliven träff ska räknas som fel
RULES = [
    ("Manipulation (signatur)", rule_signature, "01-manipulation-signature.kql", True),
    ("Replay / beloppsmanipulation", rule_replay_or_amount, "02-replay-or-amount.kql", False),
    ("Card testing", rule_card_testing, "03-card-testing.kql", True),
    ("Race (dubbelt godkännande)", rule_race, "04-race-double-approval.kql", False),
    ("Enumerering", rule_enumeration, "05-enumeration-invalid-orders.kql", True),
]


def load_results(path: Path | None) -> dict:
    if path is None:
        files = sorted(RESULTS_DIR.glob("*.json"))
        if not files:
            sys.exit(f"Inga results-filer i {RESULTS_DIR}. Kör attacks/run.py först.")
        path = files[-1]
    return json.loads(path.read_text(encoding="utf-8"))


def load_log(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        sys.exit(f"Hittar inte loggen: {path}. Ange --log eller sätt KDP_SECURITY_LOG.")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Validerar detektionsreglerna mot en attackkörning.")
    parser.add_argument("results", nargs="?", type=Path, help="attacks/results/<run>.json (nyaste om utelämnad)")
    parser.add_argument("--log", type=Path, default=os.environ.get("KDP_SECURITY_LOG"), help="sökväg till security.log")
    args = parser.parse_args(argv)

    results = load_results(args.results)
    run = results["run"]
    events = load_log(Path(args.log) if args.log else None)

    attack = [e for e in events if str(e.get("run", "")).startswith(f"{run}-")]
    baseline = [e for e in events if e.get("run") == f"{run}-baseline"]
    print(f"Run: {run}   attackrader: {len(attack)}   baselinerader: {len(baseline)}")

    ok = True
    for name, rule, kql, must_fire in RULES:
        false_positive = rule(baseline)
        fired = rule(attack)

        if false_positive:
            print(f"  ✗ {name}: LARMADE på baseline ({len(false_positive)}) – falsk positiv [{kql}]")
            ok = False
        elif fired:
            print(f"  ✓ {name}: larmade på attacken ({len(fired)} träff) [{kql}]")
        elif must_fire:
            print(f"  ✗ {name}: larmade INTE på attacken – kördes scenariot? [{kql}]")
            ok = False
        else:
            print(f"  ~ {name}: inget larm (kräver replay-läge resp. att race vanns) [{kql}]")

    print("OK" if ok else "FEL: detektionerna stämmer inte")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
