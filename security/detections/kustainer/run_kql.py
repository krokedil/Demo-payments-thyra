#!/usr/bin/env python3
"""Kör de RIKTIGA .kql-reglerna mot säkerhetsloggen i en lokal ADX-emulator (Kustainer).

Till skillnad från validate.py (som speglar reglerna i Python) kör det här exakt samma
KQL-frågor som Sentinel. Det är det faktiska regeltestet; validate.py är ett reservtest
för den som inte vill dra igång Docker.

Flöde:
  1. Läser security.log och en results/<run>.json (för att veta vilken körning som gäller).
  2. Laddar raderna i tabellen KDP_Payments_CL i emulatorn. Tidsstämplarna skjuts fram så att
     den senaste hamnar "nu", annars skulle reglernas ago(10m)/ago(15m) sålla bort gammal data.
  3. Kör varje rules/*.kql två gånger: mot HELA attackkörningen (ska larma) och mot bara
     baseline (ska vara tyst). Samma krav som validate.py, men med riktig KQL.

Förutsättning: emulatorn kör (docker compose -f detections/kustainer/docker-compose.yml up -d).

Användning:
    KDP_SECURITY_LOG=../../../../logs/security.log python3 detections/kustainer/run_kql.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
RULES_DIR = HERE.parent / "sentinel" / "rules"
RESULTS_DIR = HERE.parent.parent / "attacks" / "results"
KUSTO_URL = os.environ.get("KUSTO_URL", "http://localhost:8080").rstrip("/")
DB = "NetDefaultDB"
TABLE = "KDP_Payments_CL"

# Kolumnerna i tabellen, i ordning. Allt utom TimeGenerated och order_id är strängar.
COLUMNS = [
    ("TimeGenerated", "datetime"), ("event", "string"), ("order_id", "long"),
    ("client", "string"), ("run", "string"), ("status", "string"), ("mode", "string"),
    ("previous_status", "string"), ("amount", "string"), ("expected", "string"),
]

# Reglerna som måste larma på attacken (replay och race kräver särskilda förutsättningar).
# Lokalt saknas ofta replay-läge (WP-creds) och race vinns inte alltid, så de är inte tvingande.
# I CI körs i stället fasta testdata (fixtures/) som innehåller replay och race, och då sätts
# KDP_REQUIRE_ALL=1 så att VARJE regel (utom anomaliregeln) måste larma – ett starkare test.
MUST_FIRE = {
    "01-manipulation-signature.kql": True,
    "02-replay-or-amount.kql": False,
    "03-card-testing.kql": True,
    "04-race-double-approval.kql": False,
    "05-enumeration-invalid-orders.kql": True,
    "07-escalating-client.kql": True,
}
REQUIRE_ALL = bool(os.environ.get("KDP_REQUIRE_ALL"))

# Avvikelseregeln kräver en baseline över flera dygn och går inte att testa på en kort körning.
SKIP = {"06-decline-rate-anomaly.kql"}


def kusto(endpoint: str, csl: str) -> dict:
    """Skickar ett kommando (mgmt) eller en fråga (query) till emulatorn."""
    try:
        r = requests.post(f"{KUSTO_URL}/v1/rest/{endpoint}", json={"db": DB, "csl": csl}, timeout=30)
    except requests.exceptions.ConnectionError:
        sys.exit(f"Når inte emulatorn på {KUSTO_URL}. Kör: docker compose -f detections/kustainer/docker-compose.yml up -d")
    if r.status_code >= 300:
        sys.exit(f"Kusto-fel ({r.status_code}): {r.text[:300]}")
    return r.json()


def rows_of(result: dict) -> list:
    """Raderna ur ett v1-queryresultat (första tabellen är resultatet)."""
    return result["Tables"][0]["Rows"]


def literal(column: str, value) -> str:
    """Ett KQL-värde för datatable-raden."""
    if column == "TimeGenerated":
        return f"datetime({value.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3]}Z)"
    if column == "order_id":
        return str(int(value)) if value not in (None, "") else "long(null)"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def ingest(events: list[dict]) -> None:
    """Ersätter tabellen med raderna. Tidsstämplarna skjuts fram så senaste blir nu."""
    stamps = [datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%S.%fZ") for e in events]
    offset = datetime.now(timezone.utc).replace(tzinfo=None) - max(stamps)

    lines = []
    for event, ts in zip(events, stamps):
        values = []
        for name, _type in COLUMNS:
            raw = ts + offset if name == "TimeGenerated" else event.get(name, "")
            values.append(literal(name, raw))
        lines.append("  " + ", ".join(values))

    header = ", ".join(f"{name}:{typ}" for name, typ in COLUMNS)
    body = ",\n".join(lines)
    kusto("mgmt", f".set-or-replace {TABLE} <|\ndatatable({header})\n[\n{body}\n]")


def rule_meta(query: str) -> tuple[str, str]:
    """Plockar 'Hot' och 'Typ' ur regelns header-kommentar (raderna som börjar med //)."""
    hot = typ = "–"
    for line in query.splitlines():
        stripped = line.strip()
        if not stripped.startswith("//"):
            break  # förbi headern
        text = stripped[2:].strip()
        low = text.lower()
        if low.startswith("hot:") and hot == "–":
            hot = text[4:].strip()
        elif low.startswith("typ:") and typ == "–":
            typ = text[4:].strip()

    def short(value: str, limit: int) -> str:
        value = value.split(" – ")[0].split(". ")[0].strip()  # första meningen/leden
        return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"

    return short(hot, 48), short(typ, 32)


def write_github_summary(run: str, n_attack: int, n_baseline: int, results: list, ok: bool) -> None:
    """Skriver en utförlig markdown-sammanfattning till GitHub Actions jobbsammanfattning, i CI."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return

    passed = sum(1 for r in results if r[3].startswith("✓"))
    failed = sum(1 for r in results if r[3].startswith("✗"))
    skipped = sum(1 for r in results if "överhoppad" in r[3])
    optional = sum(1 for r in results if r[3].startswith("~") and "överhoppad" not in r[3])

    lines = [
        "## KDP detektionsregler – testresultat",
        "",
        f"### {'✅ OK' if ok else '❌ FEL'}",
        "",
        f"**{passed} godkända · {failed} fel · {optional} valfria · {skipped} överhoppade** "
        f"av {len(results)} regler.",
        f"Körning `{run}` · attackrader: **{n_attack}** · baselinerader: **{n_baseline}**.",
        "",
        "Varje regel måste larma på attackdatan och vara tyst på baseline. "
        "`Larm på attack` = antal rader regeln gav; `Tyst på baseline` = ✓ om noll träffar.",
        "",
        "| Regel | Hot | Typ | Larm på attack | Tyst på baseline | Resultat |",
        "|---|---|---|---|---|---|",
    ]
    for name, fired, false_positive, verdict, query in results:
        hot, typ = rule_meta(query)
        attack_col = "–" if fired is None else str(fired)
        base_col = "–" if false_positive is None else ("✓" if false_positive == 0 else f"✗ ({false_positive})")
        lines.append(f"| `{name}` | {hot} | {typ} | {attack_col} | {base_col} | {verdict} |")

    lines += ["", "### Frågorna som kördes", ""]
    for name, _fired, _fp, _verdict, query in results:
        lines += [f"<details><summary><code>{name}</code></summary>", "", "```kql", query.strip(), "```", "</details>", ""]

    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Kör rules/*.kql mot loggen i Kustainer.")
    parser.add_argument("results", nargs="?", type=Path, help="attacks/results/<run>.json (nyaste om utelämnad)")
    parser.add_argument("--log", type=Path, default=os.environ.get("KDP_SECURITY_LOG"), help="sökväg till security.log")
    args = parser.parse_args(argv)

    results_path = args.results
    if results_path is None:
        files = sorted(RESULTS_DIR.glob("*.json"))
        results_path = files[-1] if files else sys.exit(f"Inga results-filer i {RESULTS_DIR}.")
    run = json.loads(results_path.read_text(encoding="utf-8"))["run"]

    log_path = Path(args.log) if args.log else None
    if not log_path or not log_path.exists():
        sys.exit(f"Hittar inte loggen: {log_path}. Ange --log eller sätt KDP_SECURITY_LOG.")
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    attack = [e for e in events if str(e.get("run", "")).startswith(f"{run}-")]
    baseline = [e for e in events if e.get("run") == f"{run}-baseline"]
    print(f"Run: {run}   emulator: {KUSTO_URL}   attackrader: {len(attack)}   baselinerader: {len(baseline)}")

    ok = True
    results = []  # (namn, larm-på-attack, larm-på-baseline, verdikt) – matar sammanfattningen
    for kql_file in sorted(RULES_DIR.glob("*.kql")):
        query = kql_file.read_text(encoding="utf-8")
        name = kql_file.name

        if name in SKIP:
            print(f"  ~ {name}: avvikelseregel – kräver lång baseline, testas inte här")
            results.append((name, None, None, "~ överhoppad (kräver baseline)", query))
            continue

        ingest(attack)
        fired = len(rows_of(kusto("query", query)))
        ingest(baseline)
        false_positive = len(rows_of(kusto("query", query)))

        if false_positive:
            print(f"  ✗ {name}: LARMADE på baseline ({false_positive}) – falsk positiv")
            results.append((name, fired, false_positive, "✗ falsk positiv på baseline", query))
            ok = False
        elif fired:
            print(f"  ✓ {name}: larmade på attacken ({fired} rader)")
            results.append((name, fired, false_positive, "✓ godkänd", query))
        elif MUST_FIRE.get(name) or REQUIRE_ALL:
            print(f"  ✗ {name}: larmade INTE på attacken – kördes scenariot?")
            results.append((name, fired, false_positive, "✗ larmade inte på attacken", query))
            ok = False
        else:
            print(f"  ~ {name}: inget larm (kräver replay-läge resp. att race vanns)")
            results.append((name, fired, false_positive, "~ inget larm (valfritt scenario)", query))

    write_github_summary(run, len(attack), len(baseline), results, ok)

    print("OK" if ok else "FEL: detektionerna stämmer inte")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
