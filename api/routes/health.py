from fastapi import APIRouter, HTTPException
from pymongo.errors import PyMongoError

from database import communes_col, get_db, mutations_col

router = APIRouter()


@router.get("/health")
def health():
    try:
        get_db().command("ping")
        n_mut = mutations_col().estimated_document_count()
        n_com = communes_col().estimated_document_count()
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail=f"MongoDB indisponible: {exc}") from exc

    return {
        "status": "ok",
        "db": "immo",
        "mutations": n_mut,
        "communes": n_com,
    }
