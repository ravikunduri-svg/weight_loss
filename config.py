import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class _Config:
    TELEGRAM_TOKEN: str = os.environ["TELEGRAM_TOKEN"]
    GROQ_API_KEY: str = os.environ["GROQ_API_KEY"]
    DATABASE_URL: str = os.environ["DATABASE_URL"]
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"

Config = _Config()
