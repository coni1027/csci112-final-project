import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "fmcg_distribution")

if not MONGODB_URI:
    raise RuntimeError("MONGODB_URI is missing. Add it to the project's .env file.")

client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=10000)
db = client[MONGODB_DATABASE]

def test_connection():
    return client.admin.command("ping")
