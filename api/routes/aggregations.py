from fastapi import APIRouter, Query

from database import mutations_col
from models import AggResponse
from pipelines import (
    pipeline_price_by_commune,
    pipeline_price_evolution,
    pipeline_top_expensive_communes,
)

router = APIRouter(prefix="/agg", tags=["agrégations"])


@router.get("/price-by-commune", response_model=AggResponse)
def price_by_commune():
    """Quel est le prix moyen au m² par commune dans l'Hérault en 2024 ?"""
    results = list(mutations_col().aggregate(pipeline_price_by_commune()))
    return AggResponse(
        question="Quel est le prix moyen au m² par commune dans l'Hérault en 2024 ?",
        count=len(results),
        results=results,
    )


@router.get("/top-expensive-communes", response_model=AggResponse)
def top_expensive_communes(
    min_mutations: int = Query(20, ge=1, description="Volume minimal de ventes par commune"),
    limit: int = Query(10, ge=1, le=50),
):
    """Quelles sont les 10 communes les plus chères (prix moyen au m²) ?"""
    results = list(
        mutations_col().aggregate(pipeline_top_expensive_communes(min_mutations, limit))
    )
    return AggResponse(
        question=(
            "Quelles sont les communes les plus chères de l'Hérault "
            f"(prix moyen au m², au moins {min_mutations} ventes) ?"
        ),
        count=len(results),
        results=results,
    )


@router.get("/price-evolution", response_model=AggResponse)
def price_evolution():
    """Quelle est l'évolution mensuelle du prix moyen au m² dans l'Hérault ?"""
    results = list(mutations_col().aggregate(pipeline_price_evolution()))
    return AggResponse(
        question="Quelle est l'évolution mensuelle du prix moyen au m² dans l'Hérault ?",
        count=len(results),
        results=results,
    )
