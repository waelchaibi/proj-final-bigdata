"""Pipelines d'agrégation métier — source unique utilisée par l'API.

Les mêmes pipelines sont dupliqués en mongosh dans /db/aggregations.js
pour la démo orale.

Filtre commun : on ne calcule un prix au m² que sur des mutations
résidentielles déjà nettoyées à l'import (prix_m2 renseigné).
"""

MATCH_VALID = {
    "prix_m2": {"$gte": 200, "$lte": 15000},
    "surface_totale_bati": {"$gt": 0},
    "valeur_fonciere": {"$gt": 0},
}

LOOKUP_COMMUNE = {
    "$lookup": {
        "from": "communes",
        "localField": "_id",
        "foreignField": "_id",
        "as": "commune",
    }
}

PROJECT_COMMUNE = {
    "$project": {
        "_id": 0,
        "code_commune": "$_id",
        "nom_commune": "$commune.nom_commune",
        "prix_m2_moyen": {"$round": ["$prix_m2_moyen", 1]},
        "nb_mutations": 1,
        "centroid": "$commune.centroid",
    }
}


def pipeline_price_by_commune() -> list[dict]:
    """Q1 — Prix moyen au m² par commune, enrichi via $lookup communes."""
    return [
        {"$match": MATCH_VALID},
        {
            "$group": {
                "_id": "$code_commune",
                "prix_m2_moyen": {"$avg": "$prix_m2"},
                "nb_mutations": {"$sum": 1},
            }
        },
        LOOKUP_COMMUNE,
        {"$unwind": "$commune"},
        PROJECT_COMMUNE,
        {"$sort": {"nom_commune": 1}},
    ]


def pipeline_top_expensive_communes(min_mutations: int = 20, limit: int = 10) -> list[dict]:
    """Q2 — Top N communes les plus chères (volume minimal pour éviter les biais)."""
    return [
        {"$match": MATCH_VALID},
        {
            "$group": {
                "_id": "$code_commune",
                "prix_m2_moyen": {"$avg": "$prix_m2"},
                "nb_mutations": {"$sum": 1},
            }
        },
        {"$match": {"nb_mutations": {"$gte": min_mutations}}},
        LOOKUP_COMMUNE,
        {"$unwind": "$commune"},
        PROJECT_COMMUNE,
        {"$sort": {"prix_m2_moyen": -1}},
        {"$limit": limit},
    ]


def pipeline_price_evolution() -> list[dict]:
    """Q3 — Évolution mensuelle du prix moyen au m² dans l'Hérault."""
    return [
        {"$match": MATCH_VALID},
        {
            "$group": {
                "_id": {
                    "annee": {"$year": "$date_mutation"},
                    "mois": {"$month": "$date_mutation"},
                },
                "prix_m2_moyen": {"$avg": "$prix_m2"},
                "nb_mutations": {"$sum": 1},
            }
        },
        {
            "$project": {
                "_id": 0,
                "annee": "$_id.annee",
                "mois": "$_id.mois",
                "periode": {
                    "$concat": [
                        {"$toString": "$_id.annee"},
                        "-",
                        {
                            "$cond": [
                                {"$lt": ["$_id.mois", 10]},
                                {"$concat": ["0", {"$toString": "$_id.mois"}]},
                                {"$toString": "$_id.mois"},
                            ]
                        },
                    ]
                },
                "prix_m2_moyen": {"$round": ["$prix_m2_moyen", 1]},
                "nb_mutations": 1,
            }
        },
        {"$sort": {"annee": 1, "mois": 1}},
    ]
