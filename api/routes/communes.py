from fastapi import APIRouter, HTTPException, Query

from database import communes_col

router = APIRouter(prefix="/communes", tags=["communes"])


@router.get("")
def list_communes(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=400),
):
    items = list(communes_col().find().sort("nom_commune", 1).skip(skip).limit(limit))
    total = communes_col().estimated_document_count()
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/{code_commune}")
def get_commune(code_commune: str):
    doc = communes_col().find_one({"_id": code_commune})
    if not doc:
        raise HTTPException(status_code=404, detail="Commune introuvable")
    return doc
