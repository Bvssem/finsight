"""Notification module schemas (Sprint 8; anomaly alerts in Task 8).

A notification is a short, user-scoped message produced by the backend
(budget alerts when a month's spend crosses a budget's warning threshold
or its limit; anomaly alerts when a freshly created expense is flagged by
the median/MAD detector). Items are immutable; reading only flips
``read_at``. Preferences live in a separate per-user settings document so
toggling them never touches the notification history.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class NotificationPublic(BaseModel):
    """Notification representation in API responses."""

    id: str
    type: str
    title: str
    body: str
    data: dict[str, Any]
    read_at: datetime | None
    created_at: datetime


def notification_public(document: dict[str, Any]) -> dict[str, Any]:
    """Serialize a notification document."""
    return NotificationPublic(
        id=str(document["_id"]),
        type=document["type"],
        title=document["title"],
        body=document["body"],
        data=document.get("data") or {},
        read_at=document.get("read_at"),
        created_at=document["created_at"],
    ).model_dump(mode="json")


class NotificationListQuery(BaseModel):
    """Validated query parameters for GET /notifications."""

    unread_only: bool = False
    limit: int = Field(default=20, ge=1, le=100)


class NotificationSettingsPublic(BaseModel):
    """Per-user notification preferences."""

    budget_alerts: bool
    weekly_report: bool
    anomaly_alerts: bool


def notification_settings_public(document: dict[str, Any]) -> dict[str, Any]:
    """Serialize a settings document (or the defaults when absent)."""
    return NotificationSettingsPublic(
        budget_alerts=document.get("budget_alerts", True),
        weekly_report=document.get("weekly_report", False),
        anomaly_alerts=document.get("anomaly_alerts", True),
    ).model_dump(mode="json")


class NotificationSettingsUpdate(BaseModel):
    """Payload for PUT /notifications/settings — at least one field required."""

    budget_alerts: bool | None = None
    weekly_report: bool | None = None
    anomaly_alerts: bool | None = None

    @model_validator(mode="after")
    def _require_one_field(self) -> NotificationSettingsUpdate:
        if (
            self.budget_alerts is None
            and self.weekly_report is None
            and self.anomaly_alerts is None
        ):
            raise ValueError("at least one field is required")
        return self
