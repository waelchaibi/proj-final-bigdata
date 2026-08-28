from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pymongo.errors import DuplicateKeyError

from database import mutations_col
from models import MutationCreate, MutationUpdate

router = APIRouter(prefix="/mutations", tags=["mutations"])

# Champs renvoyés à la carte Leaflet (pas besoin des locaux détaillés).
CARTE_PROJECTION = {
    "nom_commune": 1,
    "date_mutation": 1,
    "valeur_fonciere": 1,
    "surface_totale_bati": 1,
    "prix_m2": 1,
    "type_principal": 1,
    "location": 1,
}


def prix_m2(valeur_fonciere: float, surface: float) -> Optional[float]:
    if not surface or surface <= 0:
        return None
    return round(valeur_fonciere / surface, 1)


@router.get("")
def list_mutations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
    code_commune: Optional[str] = Query(None, description="Filtre INSEE, ex. 34172"),
):
    """Liste paginée des mutations (index { code_commune: 1 }).

    Tri sur _id décroissant : pagination déterministe, et une mutation
    créée par le front apparaît en tête de liste.
    """
    filt = {}
    if code_commune:
        filt["code_commune"] = code_commune
    items = list(mutations_col().find(filt).sort("_id", -1).skip(skip).limit(limit))
    total = mutations_col().count_documents(filt)
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/near")
def mutations_near(
    lng: float = Query(..., ge=-180, le=180),
    lat: float = Query(..., ge=-90, le=90),
    rayon_m: int = Query(1500, ge=100, le=20000, description="Rayon en mètres"),
    limit: int = Query(200, ge=1, le=500),
):
    """Ventes à moins de `rayon_m` d'un point — utilisé par la carte Leaflet.

    $near exige l'index 2dsphere sur `location` (voir db/indexes.js),
    sinon MongoDB renvoie une erreur : c'est le seul index créé pour la carte.
    """
    filt = {
        "location": {
            "$near": {
                "$geometry": {"type": "Point", "coordinates": [lng, lat]},
                "$maxDistance": rayon_m,
            }
        }
    }
    items = list(mutations_col().find(filt, CARTE_PROJECTION).limit(limit))
    return {"centre": [lng, lat], "rayon_m": rayon_m, "count": len(items), "items": items}


@router.get("/{mutation_id}")
def get_mutation(mutation_id: str):
    doc = mutations_col().find_one({"_id": mutation_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Mutation introuvable")
    return doc


@router.post("", status_code=201)
def create_mutation(payload: MutationCreate):
    """Création d'une vente. `prix_m2` est recalculé côté serveur, jamais reçu."""
    doc = payload.model_dump()
    doc["_id"] = doc.pop("id_mutation")
    if doc["surface_totale_bati"] <= 0:
        raise HTTPException(status_code=422, detail="surface_totale_bati doit être > 0")
    doc["prix_m2"] = prix_m2(doc["valeur_fonciere"], doc["surface_totale_bati"])
    doc["nb_lignes_source"] = 1
    try:
        mutations_col().insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="id_mutation déjà existant")
    return doc


@router.put("/{mutation_id}")
def update_mutation(mutation_id: str, payload: MutationUpdate):
    """Mise à jour partielle : seuls les champs envoyés sont modifiés."""
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Aucun champ à mettre à jour")

    doc = mutations_col().find_one({"_id": mutation_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Mutation introuvable")

    doc.update(changes)
    if doc["surface_totale_bati"] <= 0:
        raise HTTPException(status_code=422, detail="surface_totale_bati doit être > 0")
    changes["prix_m2"] = prix_m2(doc["valeur_fonciere"], doc["surface_totale_bati"])

    mutations_col().update_one({"_id": mutation_id}, {"$set": changes})
    return mutations_col().find_one({"_id": mutation_id})


@router.delete("/{mutation_id}", status_code=204)
def delete_mutation(mutation_id: str):
    result = mutations_col().delete_one({"_id": mutation_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Mutation introuvable")
