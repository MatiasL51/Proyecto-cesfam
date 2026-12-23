from functools import lru_cache
from django.conf import settings
from pymongo import MongoClient


@lru_cache(maxsize=1)
def get_mongo_db():
    if not settings.MONGO_URL:
        raise RuntimeError("Falta configurar MONGO_URL en el entorno.")
    client = MongoClient(settings.MONGO_URL, serverSelectionTimeoutMS=5000)
    return client[settings.MONGO_DB_NAME]