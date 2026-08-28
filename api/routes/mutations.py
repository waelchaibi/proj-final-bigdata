from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import mutations_col

router = APIRouter(prefix="/mutations", tags=["mutations"])


@router.get("")
def list_mutations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
    code_commune: Optional[str] = Query(None, description="Filtre INSEE, ex. 34172"),
):
    """Liste paginée des mutations (lecture). POST/PUT/DELETE : partie 2."""
    filt = {}
    if code_commune:
        filt["code_commune"] = code_commune
    cursor = mutations_col().find(filt).skip(skip).limit(limit)
    items = list(cursor)
    total = mutations_col().count_documents(filt)
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/{mutation_id}")
def get_mutation(mutation_id: str):
    doc = mutations_col().find_one({"_id": mutation_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Mutation introuvable")
    return doc
