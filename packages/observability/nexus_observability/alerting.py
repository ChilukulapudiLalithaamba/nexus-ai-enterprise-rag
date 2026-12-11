"""Lightweight alerting abstraction with thresholds, cooldown and deduplication."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Protocol


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    ACTIVE = "active"
    RESOLVED = "resolved"


@dataclass
class Alert:
    id: str
    rule: str
    severity: AlertSeverity
    message: str
    status: AlertStatus = AlertStatus.ACTIVE
    fingerprint: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    resolved_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AlertRule:
    name: str
    severity: AlertSeverity
    threshold: float
    cooldown_minutes: int = 15
    description: str = ""


class AlertStore(Protocol):
    def add(self, alert: Alert) -> None: ...
    def list_active(self) -> list[Alert]: ...
    def resolve(self, fingerprint: str) -> None: ...


class InMemoryAlertStore:
    def __init__(self) -> None:
        self._alerts: list[Alert] = []

    def add(self, alert: Alert) -> None:
        self._alerts.append(alert)

    def list_active(self) -> list[Alert]:
        return [a for a in self._alerts if a.status == AlertStatus.ACTIVE]

    def resolve(self, fingerprint: str) -> None:
        now = datetime.now(UTC)
        for alert in self._alerts:
            if alert.fingerprint == fingerprint and alert.status == AlertStatus.ACTIVE:
                alert.status = AlertStatus.RESOLVED
                alert.resolved_at = now

    def all(self) -> list[Alert]:
        return list(self._alerts)


class AlertEvaluator:
    """Evaluate simple threshold conditions and deduplicate active alerts."""

    def __init__(self, store: AlertStore | None = None, cooldown_minutes: int = 15) -> None:
        self.store = store or InMemoryAlertStore()
        self.cooldown_minutes = cooldown_minutes
        self._last_fired: dict[str, datetime] = {}

    def _fingerprint(self, rule: str, scope: str = "global") -> str:
        return f"{rule}:{scope}"

    def should_fire(self, fingerprint: str, now: datetime | None = None) -> bool:
        now = now or datetime.now(UTC)
        last = self._last_fired.get(fingerprint)
        if last is not None and now - last < timedelta(minutes=self.cooldown_minutes):
            return False
        # Deduplicate against active alerts with the same fingerprint.
        return all(alert.fingerprint != fingerprint for alert in self.store.list_active())

    def fire(
        self,
        *,
        rule: str,
        severity: AlertSeverity,
        message: str,
        scope: str = "global",
        metadata: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> Alert | None:
        now = now or datetime.now(UTC)
        fingerprint = self._fingerprint(rule, scope)
        if not self.should_fire(fingerprint, now):
            return None
        alert = Alert(
            id=uuid.uuid4().hex,
            rule=rule,
            severity=severity,
            message=message,
            fingerprint=fingerprint,
            created_at=now,
            metadata=metadata or {},
        )
        self.store.add(alert)
        self._last_fired[fingerprint] = now
        return alert

    def resolve(self, fingerprint: str) -> None:
        self.store.resolve(fingerprint)

    def active_alerts(self) -> list[Alert]:
        return self.store.list_active()


__all__ = [
    "Alert",
    "AlertEvaluator",
    "AlertRule",
    "AlertSeverity",
    "AlertStatus",
    "AlertStore",
    "InMemoryAlertStore",
]
