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
from app.api.v1 import (  # noqa: E402
    accounting,
    accounts,
    admin,
    assets,
    assistant,
    auth,
    bank,
    branches,
    budgets,
    categories,
    documents,
    entities,
    expense_reports,
    imports,
    journal,
    ml,
    notifications,
    receipts,
    reports,
    scope,
    stats,
    sync,
    transactions,
    users,
)

api_v1_bp.register_blueprint(accounts.bp)
api_v1_bp.register_blueprint(accounting.bp)
api_v1_bp.register_blueprint(admin.bp)
api_v1_bp.register_blueprint(assets.bp)
api_v1_bp.register_blueprint(assistant.bp)
api_v1_bp.register_blueprint(auth.bp)
api_v1_bp.register_blueprint(bank.bp)
api_v1_bp.register_blueprint(branches.bp)
api_v1_bp.register_blueprint(budgets.bp)
api_v1_bp.register_blueprint(categories.bp)
api_v1_bp.register_blueprint(documents.bp)
api_v1_bp.register_blueprint(entities.bp)
api_v1_bp.register_blueprint(expense_reports.bp)
api_v1_bp.register_blueprint(imports.bp)
api_v1_bp.register_blueprint(journal.bp)
api_v1_bp.register_blueprint(ml.bp)
api_v1_bp.register_blueprint(notifications.bp)
api_v1_bp.register_blueprint(receipts.bp)
api_v1_bp.register_blueprint(reports.bp)
api_v1_bp.register_blueprint(scope.bp)
api_v1_bp.register_blueprint(stats.bp)
api_v1_bp.register_blueprint(sync.bp)
api_v1_bp.register_blueprint(transactions.bp)
api_v1_bp.register_blueprint(users.bp)
