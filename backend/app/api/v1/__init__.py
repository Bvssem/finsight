"""API v1 aggregate blueprint (mounted at /api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")


@api_v1_bp.get("/health")
def health_check():
    """Liveness probe (unauthenticated; used by Docker and monitoring)
    ---
    tags: [System]
    responses:
      200:
        description: The API is reachable.
        schema:
          type: object
          properties:
            status: {type: string, example: ok}
    """
    return jsonify({"status": "ok"}), 200


# Sub-module blueprints (imported after api_v1_bp is defined).
from app.api.v1 import auth, budgets, categories, stats, transactions  # noqa: E402

api_v1_bp.register_blueprint(auth.bp)
api_v1_bp.register_blueprint(budgets.bp)
api_v1_bp.register_blueprint(categories.bp)
api_v1_bp.register_blueprint(transactions.bp)
api_v1_bp.register_blueprint(stats.bp)
