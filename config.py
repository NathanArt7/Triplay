import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-a-changer")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
