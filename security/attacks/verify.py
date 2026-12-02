#!/usr/bin/env python3
"""Regressionstest för telemetrin. Läser säkerhetsloggen och ett results/<run>.json från
run.py och kontrollerar att varje scenario gav de händelser det ska ge.

Det här testar att LOGGNINGEN är rätt, inte att pluginet är sårbart. Ett scenario som race
ska ge rätt händelser oavsett om själva race-buggen finns eller inte.

Användning:
    python3 attacks/verify.py                         # nyaste results-filen, logg från $KDP_SECURITY_LOG
    python3 attacks/verify.py --log ../../logs/security.log
    python3 attacks/verify.py results/20261202-150400.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent / "results"

# Vad varje scenario ska ge i loggen.
#   need     – alla dessa händelser måste finnas
#   forbid   – ingen av dessa får finnas
# Specialkontroller (replay, card_testing_xff) ligger i check_special().
EXPECTED = {
    "baseline": {
        "need": {"checkout_started", "redirect_issued", "return_received", "outcome_approved"},
        "forbid": {"return_signature_invalid", "return_invalid_order"},
    },
    "tamper_status": {
        "need": {"checkout_started", "redirect_issued", "return_received", "return_signature_invalid"},
        "forbid": {"outcome_approved"},
    },
    "enumerate": {
        "need": {"return_received", "return_invalid_order"},
        "forbid": {"outcome_approved"},
    },
    "replay": {
        "need": {"checkout_started", "return_received", "outcome_approved"},
        "forbid": set(),
    },
    "card_testing": {
        "need": {"checkout_started", "return_received", "outcome_declined"},
        "forbid": {"outcome_approved"},
    },
    "card_testing_xff": {
        "need": {"checkout_started", "return_received", "outcome_declined"},
        "forbid": {"outcome_approved"},
    },
    "race": {
        "need": {"checkout_started", "redirect_issued", "return_received", "outcome_approved"},
        "forbid": set(),
    },
}


def load_results(path: Path) -> dict:
    """Läser results-filen (den nyaste om ingen anges)."""
    if path is None:
        files = sorted(RESULTS_DIR.glob("*.json"))
        if not files:
            sys.exit(f"Inga results-filer i {RESULTS_DIR}. Kör run.py först.")
        path = files[-1]
    return json.loads(path.read_text(encoding="utf-8"))


def load_log(path: Path) -> list[dict]:
    """Läser säkerhetsloggen till en lista av händelser (en JSON-rad per händelse)."""
    if not path or not path.exists():
        sys.exit(f"Hittar inte loggen: {path}. Ange --log eller sätt KDP_SECURITY_LOG.")
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return events


def check_special(scenario: str, rows: list[dict]) -> list[str]:
    """Extra kontroller utöver need/forbid. Returnerar en lista med felmeddelanden."""
    problems = []

    if scenario == "replay":
        # Replay känns igen på att en order godkänns fast den redan var avbruten.
        cancelled = [r for r in rows if r.get("event") == "outcome_approved" and r.get("previous_status") == "cancelled"]
        if not cancelled:
            problems.append("ingen outcome_approved med previous_status=cancelled (replayen syns inte)")

    if scenario == "card_testing_xff":
        # Förfalskad X-Forwarded-For ska INTE dela upp klienten: alla rader samma client.
        clients = {r.get("client") for r in rows}
        if len(clients) > 1:
            problems.append(f"X-Forwarded-For bytte client ({len(clients)} olika) – skyddet läcker")

    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verifierar telemetrin mot en attackkörning.")
    parser.add_argument("results", nargs="?", type=Path, help="results/<run>.json (nyaste om utelämnad)")
    parser.add_argument("--log", type=Path, default=os.environ.get("KDP_SECURITY_LOG"), help="sökväg till security.log")
    args = parser.parse_args(argv)

    results = load_results(args.results)
    run = results["run"]
    events = load_log(Path(args.log) if args.log else None)
    print(f"Run: {run}   logg: {len(events)} rader")

    ok = True
    for scenario in results["scenarios"]:
        run_id = f"{run}-{scenario}"
        rows = [e for e in events if e.get("run") == run_id]
        spec = EXPECTED.get(scenario, {"need": set(), "forbid": set()})

        # replay hoppas över om det inte kördes (inget application password) – inga rader.
        if scenario == "replay" and not rows:
            print(f"  ~ {scenario}: hoppades över (inga rader)")
            continue

        if not rows:
            print(f"  ✗ {scenario}: inga loggrader för {run_id}")
            ok = False
            continue

        seen = {e.get("event") for e in rows}
        missing = spec["need"] - seen
        present_forbidden = spec["forbid"] & seen
        problems = check_special(scenario, rows)
        if missing:
            problems.append(f"saknar {', '.join(sorted(missing))}")
        if present_forbidden:
            problems.append(f"otillåtna {', '.join(sorted(present_forbidden))}")

        if problems:
            print(f"  ✗ {scenario}: " + "; ".join(problems))
            ok = False
        else:
            print(f"  ✓ {scenario} ({len(rows)} rader)")

    print("OK" if ok else "FEL: telemetrin stämmer inte med förväntan")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
