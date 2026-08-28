import os
from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

DB_NAME = os.getenv("MONGO_APP_DB", "immo")


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    uri = os.getenv("MONGO_URI")
    if not uri:
        raise RuntimeError("MONGO_URI est manquant. Copier .env.example vers .env")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


def get_db() -> Database:
    return get_client()[DB_NAME]


def mutations_col():
    return get_db()["mutations"]


def communes_col():
    return get_db()["communes"]
