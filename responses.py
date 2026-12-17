"""Fonctions de réponse commune pour l'API TriPlay.

Toutes les routes JSON doivent renvoyer l'un de ces deux formats :
  - succès : {"ok": true, "data": ...}
  - erreur : {"ok": false, "error": ...}
"""
from flask import jsonify


def success_response(data, status=200):
    """Réponse de succès au format commun."""
    return jsonify({"ok": True, "data": data}), status


def error_response(error, status=400):
    """Réponse d'erreur au format commun (sans détails internes)."""
    return jsonify({"ok": False, "error": error}), status