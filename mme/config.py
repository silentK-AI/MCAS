from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
DATABASE_PATH = OUTPUT_DIR / "mme.sqlite3"
QUESTION_BANK_PATH = DATA_DIR / "question_bank.json"
PROPS_DOCX = BASE_DIR / "题目性质.docx"
MATH_DB = BASE_DIR / "math_db.json"
OVERRIDE_F = BASE_DIR / "questions_override.json"


class Config:
    SECRET_KEY = os.environ.get("MME_SECRET_KEY", "dev-mme-secret-change-me")
    JSON_AS_ASCII = False
    QUESTION_BANK_PATH = QUESTION_BANK_PATH
    DATABASE_PATH = DATABASE_PATH
    OUTPUT_DIR = OUTPUT_DIR
    DATA_DIR = DATA_DIR
