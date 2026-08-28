#!/usr/bin/env python3
"""Télécharge, nettoie et importe le DVF Hérault (département 34, millésime 2024).

Une ligne CSV n'est PAS une transaction : id_mutation est répété dès qu'une
vente porte sur plusieurs lots/parcelles. Ce script regroupe les lignes
avant insertion, sinon tous les prix au m² sont faux.

Usage (depuis la racine du projet, Docker déjà démarré) :

    docker compose run --rm api python /db/import_dvf.py
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import os
import statistics
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from pymongo import MongoClient

DVF_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/2024/departements/34.csv.gz"
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
CAPTURES_DIR = Path(os.getenv("CAPTURES_DIR", "/rapport/captures"))
GZ_PATH = DATA_DIR / "34.csv.gz"

RESIDENTIAL_TYPES = {"Maison", "Appartement"}
PRIX_M2_MIN = 200.0
PRIX_M2_MAX = 15000.0

# Si le filtre strict descend sous ce seuil, on élargit (VEFA + bornes prix).
MIN_DOCS = 10_000


def log(msg: str) -> None:
    print(msg, flush=True)


def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_int(value: str | None) -> int | None:
    f = parse_float(value)
    if f is None:
        return None
    return int(f)


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def download_dataset() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if GZ_PATH.exists() and GZ_PATH.stat().st_size > 0:
        log(f"Dataset déjà présent : {GZ_PATH} ({GZ_PATH.stat().st_size} octets)")
        return
    log(f"Téléchargement {DVF_URL}")
    urllib.request.urlretrieve(DVF_URL, GZ_PATH)
    log(f"Téléchargé : {GZ_PATH} ({GZ_PATH.stat().st_size} octets)")


def read_rows() -> list[dict]:
    log("Lecture du CSV gzippé…")
    with gzip.open(GZ_PATH, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    log(f"Lignes CSV (hors en-tête) : {len(rows):,}".replace(",", " "))
    return rows


def first_non_empty(rows: list[dict], key: str) -> str | None:
    for row in rows:
        val = (row.get(key) or "").strip()
        if val:
            return val
    return None


def build_local(row: dict) -> dict:
    lon = parse_float(row.get("longitude"))
    lat = parse_float(row.get("latitude"))
    return {
        "type_local": (row.get("type_local") or "").strip() or None,
        "surface_reelle_bati": parse_float(row.get("surface_reelle_bati")),
        "nombre_pieces_principales": parse_int(row.get("nombre_pieces_principales")),
        "id_parcelle": (row.get("id_parcelle") or "").strip() or None,
        "longitude": lon,
        "latitude": lat,
    }


def type_principal(locaux: list[dict]) -> str:
    types = [loc["type_local"] for loc in locaux if loc.get("type_local") in RESIDENTIAL_TYPES]
    if not types:
        return "Autre"
    # Le type le plus fréquent parmi Maison / Appartement
    return max(set(types), key=types.count)


def location_from_locaux(locaux: list[dict]) -> dict | None:
    for loc in locaux:
        lon, lat = loc.get("longitude"), loc.get("latitude")
        if lon is not None and lat is not None:
            return {"type": "Point", "coordinates": [lon, lat]}
    return None


def surface_residentielle(locaux: list[dict]) -> float:
    total = 0.0
    for loc in locaux:
        if loc.get("type_local") in RESIDENTIAL_TYPES:
            s = loc.get("surface_reelle_bati")
            if s and s > 0:
                total += s
    return total


def group_mutations(rows: list[dict]) -> tuple[dict[str, list[dict]], dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    empty_id = 0
    for row in rows:
        mid = (row.get("id_mutation") or "").strip()
        if not mid:
            empty_id += 1
            continue
        groups[mid].append(row)

    sizes = [len(v) for v in groups.values()]
    n_multi = sum(1 for s in sizes if s > 1)
    inspection = {
        "lignes_csv": len(rows),
        "lignes_sans_id_mutation": empty_id,
        "mutations_distinctes": len(groups),
        "mutations_sur_plusieurs_lignes": n_multi,
        "pct_mutations_multi_lignes": round(100.0 * n_multi / len(groups), 1) if groups else 0,
        "lignes_par_mutation_moyenne": round(statistics.mean(sizes), 2) if sizes else 0,
        "lignes_par_mutation_max": max(sizes) if sizes else 0,
    }
    return groups, inspection


def naive_mean_prix_m2(rows: list[dict]) -> tuple[float | None, int]:
    """Moyenne ligne à ligne — FAUSSE : valeur_fonciere est le prix total répété."""
    values = []
    for row in rows:
        if (row.get("nature_mutation") or "").strip() != "Vente":
            continue
        if (row.get("type_local") or "").strip() not in RESIDENTIAL_TYPES:
            continue
        valeur = parse_float(row.get("valeur_fonciere"))
        surface = parse_float(row.get("surface_reelle_bati"))
        if not valeur or valeur <= 0 or not surface or surface <= 0:
            continue
        prix = valeur / surface
        if PRIX_M2_MIN <= prix <= PRIX_M2_MAX:
            values.append(prix)
    if not values:
        return None, 0
    return statistics.mean(values), len(values)


def assemble_mutation(id_mutation: str, rows: list[dict], allow_vefa: bool) -> dict | None:
    natures_ok = {"Vente"}
    if allow_vefa:
        natures_ok.add("Vente en l'état futur d'achèvement")

    nature = first_non_empty(rows, "nature_mutation") or ""
    if nature not in natures_ok:
        return None

    valeurs = [parse_float(r.get("valeur_fonciere")) for r in rows]
    valeurs = [v for v in valeurs if v is not None and v > 0]
    if not valeurs:
        return None
    # Le prix total est répété : on prend une seule valeur (la première non nulle).
    valeur_fonciere = valeurs[0]

    locaux = [build_local(r) for r in rows]
    if not any(loc.get("type_local") in RESIDENTIAL_TYPES for loc in locaux):
        return None

    surface = surface_residentielle(locaux)
    if surface <= 0:
        return None

    prix_m2 = valeur_fonciere / surface
    if not allow_vefa and not (PRIX_M2_MIN <= prix_m2 <= PRIX_M2_MAX):
        return None
    if allow_vefa and not (100.0 <= prix_m2 <= 20000.0):
        return None

    date_mut = parse_date(first_non_empty(rows, "date_mutation"))
    if date_mut is None:
        return None

    code_commune = first_non_empty(rows, "code_commune")
    nom_commune = first_non_empty(rows, "nom_commune")
    if not code_commune or not nom_commune:
        return None

    return {
        "_id": id_mutation,
        "date_mutation": date_mut,
        "nature_mutation": nature,
        "valeur_fonciere": valeur_fonciere,
        "code_commune": code_commune,
        "nom_commune": nom_commune,
        "code_postal": first_non_empty(rows, "code_postal"),
        "code_departement": first_non_empty(rows, "code_departement") or "34",
        "surface_totale_bati": round(surface, 1),
        "prix_m2": round(prix_m2, 1),
        "type_principal": type_principal(locaux),
        "nb_lignes_source": len(rows),
        "locaux": locaux,
        "location": location_from_locaux(locaux),
    }


def build_communes(mutations: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for mut in mutations:
        code = mut["code_commune"]
        bucket = acc.setdefault(
            code,
            {
                "_id": code,
                "nom_commune": mut["nom_commune"],
                "code_departement": mut.get("code_departement") or "34",
                "nb_mutations": 0,
                "sum_lon": 0.0,
                "sum_lat": 0.0,
                "n_geo": 0,
            },
        )
        bucket["nb_mutations"] += 1
        loc = mut.get("location")
        if loc and loc.get("coordinates"):
            bucket["sum_lon"] += loc["coordinates"][0]
            bucket["sum_lat"] += loc["coordinates"][1]
            bucket["n_geo"] += 1

    docs = []
    for bucket in acc.values():
        centroid = None
        if bucket["n_geo"] > 0:
            centroid = {
                "type": "Point",
                "coordinates": [
                    round(bucket["sum_lon"] / bucket["n_geo"], 6),
                    round(bucket["sum_lat"] / bucket["n_geo"], 6),
                ],
            }
        docs.append(
            {
                "_id": bucket["_id"],
                "nom_commune": bucket["nom_commune"],
                "code_departement": bucket["code_departement"],
                "nb_mutations": bucket["nb_mutations"],
                "centroid": centroid,
            }
        )
    return docs


def insert_all(mutations: list[dict], communes: list[dict]) -> tuple[int, int]:
    uri = os.getenv("MONGO_URI")
    db_name = os.getenv("MONGO_APP_DB", "immo")
    if not uri:
        raise SystemExit("MONGO_URI manquant")

    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client[db_name].command("ping")
    db = client[db_name]

    log("Purge des collections mutations / communes…")
    db.mutations.delete_many({})
    db.communes.delete_many({})

    log(f"Insertion de {len(mutations):,} mutations…".replace(",", " "))
    if mutations:
        db.mutations.insert_many(mutations, ordered=False)
    log(f"Insertion de {len(communes):,} communes…".replace(",", " "))
    if communes:
        db.communes.insert_many(communes, ordered=False)

    n_mut = db.mutations.count_documents({})
    n_com = db.communes.count_documents({})
    log(f"Comptage final : mutations={n_mut}  communes={n_com}")
    client.close()
    return n_mut, n_com


def write_stats(stats: dict) -> None:
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    path = CAPTURES_DIR / "import_stats.json"
    path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Stats écrites : {path}")


def main() -> int:
    download_dataset()
    rows = read_rows()
    groups, inspection = group_mutations(rows)
    log(
        f"id_mutation : {inspection['mutations_distinctes']} mutations distinctes, "
        f"{inspection['mutations_sur_plusieurs_lignes']} sur plusieurs lignes "
        f"({inspection['pct_mutations_multi_lignes']} %), "
        f"max {inspection['lignes_par_mutation_max']} lignes / mutation"
    )

    naive_avg, naive_n = naive_mean_prix_m2(rows)

    mutations = []
    allow_vefa = False
    for mid, group_rows in groups.items():
        doc = assemble_mutation(mid, group_rows, allow_vefa=False)
        if doc:
            mutations.append(doc)

    if len(mutations) < MIN_DOCS:
        log(
            f"Filtre strict : {len(mutations)} documents (< {MIN_DOCS}). "
            "Élargissement : VEFA + bornes prix 100–20 000 €/m²."
        )
        allow_vefa = True
        mutations = []
        for mid, group_rows in groups.items():
            doc = assemble_mutation(mid, group_rows, allow_vefa=True)
            if doc:
                mutations.append(doc)

    correct_prices = [m["prix_m2"] for m in mutations]
    correct_avg = statistics.mean(correct_prices) if correct_prices else None
    ecart_pct = None
    if naive_avg and correct_avg:
        ecart_pct = round(100.0 * (naive_avg - correct_avg) / correct_avg, 1)

    log(
        f"Mutations retenues : {len(mutations)} | "
        f"prix_m2 naïf (par ligne)={naive_avg and round(naive_avg, 1)} "
        f"({naive_n} lignes) | "
        f"prix_m2 correct (par mutation)={correct_avg and round(correct_avg, 1)} | "
        f"écart={ecart_pct} %"
    )

    communes = build_communes(mutations)
    n_mut, n_com = insert_all(mutations, communes)

    stats = {
        "source": DVF_URL,
        "filtre": {
            "nature_mutation": "Vente"
            + (" + VEFA" if allow_vefa else ""),
            "types": sorted(RESIDENTIAL_TYPES),
            "prix_m2_min": 100.0 if allow_vefa else PRIX_M2_MIN,
            "prix_m2_max": 20000.0 if allow_vefa else PRIX_M2_MAX,
            "vefa_inclus": allow_vefa,
        },
        "inspection_id_mutation": inspection,
        "naive_vs_correct": {
            "explication": (
                "Le naïf divise le prix TOTAL de la vente (répété sur chaque ligne) "
                "par la surface de CHAQUE lot. Le correct groupe par id_mutation, "
                "prend la valeur une fois et divise par la somme des surfaces "
                "Maison/Appartement."
            ),
            "prix_m2_moyen_naif": round(naive_avg, 1) if naive_avg else None,
            "nb_lignes_naif": naive_n,
            "prix_m2_moyen_correct": round(correct_avg, 1) if correct_avg else None,
            "nb_mutations_correct": len(mutations),
            "ecart_pct": ecart_pct,
        },
        "inserted": {"mutations": n_mut, "communes": n_com},
    }
    write_stats(stats)

    if n_mut < MIN_DOCS:
        log(f"ERREUR : moins de {MIN_DOCS} documents importés ({n_mut})")
        return 1
    log("Import terminé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
