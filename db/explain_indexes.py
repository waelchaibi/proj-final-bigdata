#!/usr/bin/env python3
"""Mesure explain("executionStats") avant / après l'index code_commune.

Requête démontrée (la plus fréquente côté lecture filtrée) :

    db.mutations.find({ code_commune: "34172" })   # Montpellier

Usage :

    docker compose run --rm api python /db/explain_indexes.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from pymongo import MongoClient

CAPTURES = Path(os.getenv("CAPTURES_DIR", "/rapport/captures"))
COMMUNE = "34172"  # Montpellier — volume élevé, COLLSCAN visible


def dump(name: str, payload: dict) -> None:
    CAPTURES.mkdir(parents=True, exist_ok=True)
    path = CAPTURES / name
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"Écrit {path}", flush=True)


def winning_plan(explain: dict) -> str:
    wp = explain.get("queryPlanner", {}).get("winningPlan", {})
    stages = []

    def walk(node: dict) -> None:
        stage = node.get("stage")
        if stage:
            stages.append(stage)
        for key in ("inputStage",):
            child = node.get(key)
            if isinstance(child, dict):
                walk(child)
        for child in node.get("inputStages") or []:
            walk(child)

    walk(wp)
    return " → ".join(stages) if stages else json.dumps(wp)


def summary(explain: dict) -> dict:
    stats = explain.get("executionStats", {})
    return {
        "winningPlan": winning_plan(explain),
        "nReturned": stats.get("nReturned"),
        "totalDocsExamined": stats.get("totalDocsExamined"),
        "totalKeysExamined": stats.get("totalKeysExamined"),
        "executionTimeMillis": stats.get("executionTimeMillis"),
    }


def main() -> None:
    uri = os.getenv("MONGO_URI")
    db_name = os.getenv("MONGO_APP_DB", "immo")
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    col = client[db_name]["mutations"]
    filt = {"code_commune": COMMUNE}

    print("Suppression de idx_code_commune s'il existe…", flush=True)
    try:
        col.drop_index("idx_code_commune")
    except Exception as exc:  # noqa: BLE001 — index absent au premier run
        print(f"  (pas d'index à supprimer : {exc})", flush=True)

    before = col.database.command(
        "explain",
        {"find": col.name, "filter": filt},
        verbosity="executionStats",
    )
    before_sum = summary(before)
    print("AVANT :", before_sum, flush=True)
    dump("explain_before.json", {"query": filt, "summary": before_sum, "raw": before})

    print("Création de idx_code_commune { code_commune: 1 }…", flush=True)
    col.create_index("code_commune", name="idx_code_commune")

    after = col.database.command(
        "explain",
        {"find": col.name, "filter": filt},
        verbosity="executionStats",
    )
    after_sum = summary(after)
    print("APRÈS :", after_sum, flush=True)
    dump("explain_after.json", {"query": filt, "summary": after_sum, "raw": after})

    print("Création de idx_date_mutation { date_mutation: 1 }…", flush=True)
    col.create_index("date_mutation", name="idx_date_mutation")

    # Index de la carte : $near sur /mutations/near échoue sans 2dsphere.
    print("Création de idx_location_2dsphere { location: 2dsphere }…", flush=True)
    col.create_index([("location", "2dsphere")], name="idx_location_2dsphere")

    comparison = {
        "query": 'db.mutations.find({ code_commune: "34172" })',
        "index": "{ code_commune: 1 }",
        "before": before_sum,
        "after": after_sum,
        "docs_examined_delta": (before_sum.get("totalDocsExamined") or 0)
        - (after_sum.get("totalDocsExamined") or 0),
    }
    dump("explain_comparison.json", comparison)
    print("Comparaison :", comparison, flush=True)
    client.close()


if __name__ == "__main__":
    main()
