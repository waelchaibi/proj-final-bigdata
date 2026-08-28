import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from routes import aggregations, communes, health, mutations

app = FastAPI(
    title="API Prix immobilier Hérault (DVF)",
    description=(
        "Partie 1 : données MongoDB, agrégations métier et lectures. "
        "Le CRUD d'écriture (POST/PUT/DELETE) et le frontend sont la partie 2."
    ),
    version="1.0.0",
)

origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(aggregations.router)
app.include_router(mutations.router)
app.include_router(communes.router)
