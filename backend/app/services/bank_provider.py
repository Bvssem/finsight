"""Bank provider interface + sandbox implementation.

A provider adapts one external bank API to FinSight's domain model. Sprint 5
ships the interface and a deterministic **sandbox** provider (no network, no
credentials): it synthesizes plausible Tunisian bank activity from the link's
``external_ref``, so the mobile app and the tests get reproducible data.

Adding a real bank later = implement :class:`BankProvider` and register it in
:data:`PROVIDERS`; nothing else changes (link/unlink/sync/rollback reuse the
same import machinery).
"""

from __future__ import annotations

import hashlib
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.tokens import utcnow

#: Direction of a bank movement, mapped onto FinSight transaction types.
DIRECTIONS: tuple[str, ...] = ("income", "expense")

#: Sandbox merchant pool (French labels, Tunisian context).
_SANDBOX_MERCHANTS: tuple[tuple[str, str], ...] = (
    ("Carrefour Market", "expense"),
    ("Monoprix", "expense"),
    ("Pharmacie Centrale", "expense"),
    ("STEG - Facture", "expense"),
    ("SONEDE - Facture", "expense"),
    ("Total Energies", "expense"),
    ("Uber", "expense"),
    ("Caf\u00e9 de la Place", "expense"),
    ("Amazon.tn", "expense"),
    ("Boulangerie Amina", "expense"),
    ("Salaire - Employeur", "income"),
    ("Virement re\u00e7u", "income"),
)

#: Amount ranges per direction (TND, millimes resolved by the service).
_SANDBOX_RANGES: dict[str, tuple[Decimal, Decimal]] = {
    "salary": (Decimal("1800.000"), Decimal("2600.000")),
    "bill": (Decimal("45.000"), Decimal("320.000")),
    "variable_expense": (Decimal("6.500"), Decimal("120.000")),
    "income": (Decimal("150.000"), Decimal("900.000")),
}


@dataclass(frozen=True, slots=True)
class BankTransaction:
    """One normalized movement returned by a provider."""

    external_id: str
    date: datetime
    amount: Decimal
    direction: str
    description: str


class BankProvider(ABC):
    """Contract every bank adapter must satisfy.

    Implementations MUST be side-effect free: fetching must not write to the
    database; the bank service owns all persistence (imports, transactions,
    dedupe, audit).
    """

    #: Stable identifier used in payloads (e.g. "sandbox").
    id: str
    #: Human-readable name shown in the mobile app.
    name: str

    @abstractmethod
    def fetch_transactions(
        self, *, external_ref: str, months: int, now: datetime | None = None
    ) -> list[BankTransaction]:
        """Return the movements of the last ``months`` months (newest last).

        Args:
            external_ref: the provider-side reference stored on the link.
            months: how many months of history to fetch (>= 1).
            now: injection point for deterministic tests.
        """


class SandboxBankProvider(BankProvider):
    """Deterministic fake bank (no network, no credentials).

    The stream of transactions depends ONLY on ``(external_ref, month)``:
    the same link always yields the same movements, so a second sync finds
    only duplicates and tests can assert exact amounts.
    """

    id = "sandbox"
    name = "Banque Sandbox (d\u00e9mo)"

    def fetch_transactions(
        self, *, external_ref: str, months: int, now: datetime | None = None
    ) -> list[BankTransaction]:
        now = now or utcnow()
        months = max(1, months)
        movements: list[BankTransaction] = []

        # Full months back, then the current (partial) month.
        for offset in range(months - 1, -1, -1):
            month_start = self._month_start(now, offset)
            days_in_month = self._days_in_month(month_start.year, month_start.month)
            rng = random.Random(self._seed(external_ref, month_start))

            # One salary at the end of the month (or of the elapsed part).
            last_day = days_in_month if offset > 0 else min(now.day, days_in_month)
            if last_day >= 27:
                movements.append(
                    self._movement(
                        external_ref, month_start, rng, 27, "salary", "Salaire - Employeur"
                    )
                )
            elif offset == 0 and last_day >= 5:
                # Partial month early in the cycle: a received transfer.
                movements.append(
                    self._movement(
                        external_ref, month_start, rng, 3, "income", "Virement re\u00e7u"
                    )
                )

            # 4 to 7 expenses spread over the elapsed part of the month.
            expense_merchants = [entry[0] for entry in _SANDBOX_MERCHANTS if entry[1] == "expense"]
            for _ in range(rng.randint(4, 7)):
                day = rng.randint(1, max(1, last_day))
                merchant = rng.choice(expense_merchants)
                movements.append(
                    self._movement(
                        external_ref, month_start, rng, day, "variable_expense", merchant
                    )
                )

        movements.sort(key=lambda movement: movement.date)
        return movements

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _month_start(now: datetime, offset: int) -> datetime:
        """First day of the month ``offset`` months before ``now`` (UTC)."""
        total = now.year * 12 + (now.month - 1) - offset
        year, mon0 = divmod(total, 12)
        return datetime(year, mon0 + 1, 1, tzinfo=UTC)

    @staticmethod
    def _seed(external_ref: str, month_start: datetime) -> int:
        digest = hashlib.sha256(
            f"{external_ref}:{month_start.year:04d}-{month_start.month:02d}".encode()
        )
        return int(digest.hexdigest()[:16], 16)

    @staticmethod
    def _days_in_month(year: int, month: int) -> int:
        if month == 12:
            next_first = datetime(year + 1, 1, 1, tzinfo=UTC)
        else:
            next_first = datetime(year, month + 1, 1, tzinfo=UTC)
        return (next_first - datetime(year, month, 1, tzinfo=UTC)).days

    def _movement(
        self,
        external_ref: str,
        month_start: datetime,
        rng: random.Random,
        day: int,
        range_key: str,
        description: str,
    ) -> BankTransaction:
        low, high = _SANDBOX_RANGES[range_key]
        amount = Decimal(rng.uniform(float(low), float(high))).quantize(Decimal("0.001"))
        direction = "income" if range_key in ("salary", "income") else "expense"
        when = month_start.replace(day=min(day, 28)) + timedelta(hours=rng.randint(8, 20))
        return BankTransaction(
            external_id=f"{self.id}:{external_ref}:{when.strftime('%Y%m%d%H%M')}",
            date=when,
            amount=amount,
            direction=direction,
            description=description,
        )


#: Provider registry. Real banks register here (Sprint 6+ / plugins).
PROVIDERS: dict[str, BankProvider] = {
    SandboxBankProvider.id: SandboxBankProvider(),
}


def provider_catalog() -> list[dict[str, str | bool]]:
    """The available providers, for GET /bank/providers."""
    return [
        {"id": provider.id, "name": provider.name, "sandbox": provider.id == "sandbox"}
        for provider in PROVIDERS.values()
    ]
