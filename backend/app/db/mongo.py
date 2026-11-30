"""MongoDB connection management.

The client/database pair is stored on ``app.extensions["mongo"]`` so that
multiple application instances (e.g. tests) keep isolated connections.
"""

from __future__ import annotations

from flask import Flask, current_app
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.db.schema import ensure_schema


def init_db(app: Flask) -> None:
    """Connect to MongoDB, verify reachability and ensure the schema.

    Raises:
        RuntimeError: if the server cannot be reached — the API refuses to
            start without its database.
    """
    client: MongoClient = MongoClient(
        app.config["MONGO_URI"],
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        appName="finsight-api",
    )
    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        raise RuntimeError(
            f"Cannot reach MongoDB (MONGO_URI={app.config['MONGO_URI']!r}): {exc}"
        ) from exc

    db = client[app.config["MONGO_DB_NAME"]]
    ensure_schema(db)
    app.extensions["mongo"] = {"client": client, "db": db}


def get_db() -> Database:
    """Return the database for the current application."""
    try:
        return current_app.extensions["mongo"]["db"]  # type: ignore[no-any-return]
    except KeyError as exc:
        raise RuntimeError(
            "MongoDB is not initialized for this application. Call init_db() first."
        ) from exc
