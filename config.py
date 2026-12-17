import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-a-changer")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # --- Configuration de la session Flask ---
    SESSION_COOKIE_NAME = "triplay_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Cookie Secure uniquement en production (activable via variable d'env)
    SESSION_COOKIE_SECURE = os.getenv("SESSION_SECURE", "false").lower() == "true"
    # Durée de vie de la session : 2 heures
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
