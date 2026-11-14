from .click import bp as click_bp
from .typing_game import bp as typing_bp
from .quiz import bp as quiz_bp

# app.py enregistre tous ces blueprints
blueprints = [click_bp, typing_bp, quiz_bp]
