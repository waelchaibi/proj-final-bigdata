from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class Local(BaseModel):
    type_local: Optional[str] = None
    surface_reelle_bati: Optional[float] = None
    nombre_pieces_principales: Optional[int] = None
    id_parcelle: Optional[str] = None
    longitude: Optional[float] = None
    latitude: Optional[float] = None


class GeoPoint(BaseModel):
    type: str = "Point"
    coordinates: list[float]


class Mutation(BaseModel):
    """Document tel que stocké dans la collection mutations (1 vente réelle)."""

    id: str = Field(alias="_id")
    date_mutation: datetime
    nature_mutation: str
    valeur_fonciere: float
    code_commune: str
    nom_commune: str
    code_postal: Optional[str] = None
    surface_totale_bati: float
    prix_m2: float
    type_principal: str
    nb_lignes_source: int
    locaux: list[Local] = []
    location: Optional[GeoPoint] = None

    model_config = {"populate_by_name": True}


class MutationCreate(BaseModel):
    """Schéma d'écriture — à brancher sur POST /mutations (partie 2, binôme)."""

    id_mutation: str
    date_mutation: datetime
    nature_mutation: str = "Vente"
    valeur_fonciere: float
    code_commune: str
    nom_commune: str
    code_postal: Optional[str] = None
    surface_totale_bati: float
    type_principal: str = "Appartement"
    locaux: list[Local] = []
    location: Optional[GeoPoint] = None


class MutationUpdate(BaseModel):
    """Schéma de mise à jour partielle — à brancher sur PUT/PATCH (partie 2)."""

    valeur_fonciere: Optional[float] = None
    surface_totale_bati: Optional[float] = None
    nom_commune: Optional[str] = None
    code_postal: Optional[str] = None
    type_principal: Optional[str] = None
    locaux: Optional[list[Local]] = None


class Commune(BaseModel):
    id: str = Field(alias="_id")
    nom_commune: str
    code_departement: str = "34"
    nb_mutations: int = 0
    centroid: Optional[GeoPoint] = None

    model_config = {"populate_by_name": True}


class AggItem(BaseModel):
    code_commune: Optional[str] = None
    nom_commune: Optional[str] = None
    prix_m2_moyen: Optional[float] = None
    nb_mutations: Optional[int] = None
    centroid: Optional[GeoPoint] = None
    annee: Optional[int] = None
    mois: Optional[int] = None
    periode: Optional[str] = None


class AggResponse(BaseModel):
    question: str
    unite: str = "EUR/m2"
    count: int
    results: list[dict[str, Any]]
