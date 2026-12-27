"""Import service: CSV/Excel parsing, validated bulk creation, rollback,
duplicate detection and dry-run analysis (Phase 1).

Import rules (all-or-nothing for files):
  * a row is validated against the same TND money rules as the API;
  * if ANY row is invalid, NO transaction is created: the import is
    persisted with status ``failed`` and the first row errors, and the
    endpoint answers 422 (the UI shows the errors and the history);
  * a successful import can be rolled back: every transaction carrying the
    import's id is deleted and the import becomes ``rolled_back``.

Duplicate detection (Phase 1):
  * a duplicate row repeats the key (account, date, type, exact TND amount,
    category) of an EARLIER row of the same file or of an existing
    transaction of the same user — the note is deliberately not part of the
    key (bank exports vary it);
  * with ``skip_duplicates`` (the default) duplicate rows are skipped:
    ``counts.duplicates`` reports them and ``counts.skipped`` counts them;
  * with ``skip_duplicates=False`` every valid row is imported, duplicates
    included (``counts.duplicates`` still reports how many they were);
  * :meth:`analyze` runs the same pipeline as a dry run: nothing is
    persisted, no transaction is created, the report lists invalid rows and
    duplicates with their reason (``in_file`` / ``existing``).

Bank synchronization reuses this machinery through :meth:`create_from_rows`
(rows already normalized by the provider, duplicates skipped instead of
failing the import; the bank path dedupes on ``external_id``, not on the
duplicate key).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from bson import ObjectId
from flask import Request, current_app
from openpyxl import load_workbook

from app.constants import AuditAction, ErrorCode
from app.core.errors import ApiError
from app.core.money import parse_amount, to_decimal128
from app.core.tokens import utcnow
from app.repositories.accounts import AccountsRepository
from app.repositories.categories import CategoriesRepository
from app.repositories.expense_reports import ExpenseReportsRepository
from app.repositories.imports import ImportsRepository
from app.repositories.transactions import TransactionsRepository
from app.schemas.imports import (
    MAX_ROW_ERRORS_KEPT,
    DuplicateFinding,
    ImportAnalyzeResult,
    RowErrorPublic,
    import_public,
)
from app.services.audit_service import AuditService

#: Header aliases per logical column (English + French, case-insensitive).
_HEADER_ALIASES: dict[str, frozenset[str]] = {
    "date": frozenset({"date"}),
    "type": frozenset({"type"}),
    "amount": frozenset({"amount", "montant"}),
    "category": frozenset({"category", "categorie", "cat\u00e9gorie"}),
    "note": frozenset({"note", "notes", "libelle", "libell\u00e9", "description"}),
    "scope": frozenset({"scope", "portee", "port\u00e9e", "perimetre", "p\u00e9rim\u00e8tre"}),
    "latitude": frozenset({"latitude", "lat"}),
    "longitude": frozenset({"longitude", "lng", "long"}),
}

#: Transaction type aliases (English canonical + French).
_TYPE_ALIASES: dict[str, str] = {
    "income": "income",
    "revenu": "income",
    "revenus": "income",
    "expense": "expense",
    "depense": "expense",
    "d\u00e9pense": "expense",
    "depenses": "expense",
    "d\u00e9penses": "expense",
}

#: Transaction scope aliases (English canonical + French; task 9).
_SCOPE_ALIASES: dict[str, str] = {
    "personal": "personal",
    "personnel": "personal",
    "personnelle": "personal",
    "perso": "personal",
    "professional": "professional",
    "professionnel": "professional",
    "professionnelle": "professional",
    "pro": "professional",
}

MAX_NOTE_LENGTH = 500


class ParsedRow:
    """One validated row, ready to become a transaction document."""

    __slots__ = (
        "amount",
        "category_id",
        "date",
        "external_id",
        "latitude",
        "longitude",
        "note",
        "scope",
        "type",
    )

    def __init__(
        self,
        *,
        date: datetime,
        type: str,
        amount: Decimal,
        category_id: ObjectId | None,
        note: str | None,
        external_id: str | None = None,
        scope: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> None:
        self.date = date
        self.type = type
        self.amount = amount
        self.category_id = category_id
        self.note = note
        self.external_id = external_id
        self.scope = scope

        self.latitude = latitude
        self.longitude = longitude


class ImportService:
    """Business logic for file imports and their history."""

    def __init__(
        self,
        imports: ImportsRepository,
        transactions: TransactionsRepository,
        categories: CategoriesRepository,
        accounts: AccountsRepository,
        audit: AuditService,
        expense_reports: ExpenseReportsRepository | None = None,
    ) -> None:
        self._imports = imports
        self._transactions = transactions
        self._categories = categories
        self._accounts = accounts
        self._audit = audit
        # Phase 7: blocks rolling back an import whose transactions are
        # referenced by a non-rejected expense report. Optional so test/tool
        # construction sites stay simple; the app wiring always provides it.
        self._expense_reports = expense_reports

    # ------------------------------------------------------------- file import

    def create_from_upload(
        self,
        *,
        user_id: ObjectId,
        filename: str,
        data: bytes,
        account_id: ObjectId | None,
        request: Request,
        skip_duplicates: bool = True,
    ) -> dict[str, Any]:
        """Parse + import a CSV or Excel file (multipart upload).

        Args:
            skip_duplicates: skip rows duplicating an earlier row of the
                file or an existing transaction (default). ``False`` imports
                everything, duplicates included.

        Raises:
            ApiError: 413 file too large, 415 unsupported format, 422 row
                errors (the failed import is still recorded), 422 bad account.
        """
        max_bytes = current_app.config["IMPORT_MAX_FILE_BYTES"]
        if len(data) > max_bytes:
            raise ApiError(
                413,
                ErrorCode.IMPORT_FILE_TOO_LARGE,
                f"The file exceeds the {max_bytes // 1024} KiB import limit.",
            )

        source = self._detect_source(filename, data)
        rows = self._parse_rows(source, data)
        return self._import_rows(
            user_id=user_id,
            source=source,
            filename=filename,
            rows=rows,
            account_id=account_id,
            request=request,
            skip_duplicates=skip_duplicates,
        )

    def create_from_json(
        self,
        *,
        user_id: ObjectId,
        filename: str,
        content: str,
        account_id: ObjectId | None,
        request: Request,
        skip_duplicates: bool = True,
    ) -> dict[str, Any]:
        """Import CSV text sent as JSON (mobile paste/pick-as-text path)."""
        data = content.encode("utf-8")
        if not filename.lower().endswith(".csv"):
            filename = f"{filename}.csv"
        return self.create_from_upload(
            user_id=user_id,
            filename=filename,
            data=data,
            account_id=account_id,
            request=request,
            skip_duplicates=skip_duplicates,
        )

    # ------------------------------------------------------------ history ops

    def list(self, *, user_id: ObjectId, page: int, page_size: int) -> dict[str, Any]:
        documents, total = self._imports.list_for_user(user_id, page=page, page_size=page_size)
        return {
            "items": [import_public(document) for document in documents],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    def get(self, *, user_id: ObjectId, import_id: ObjectId) -> dict[str, Any]:
        document = self._imports.find_by_id_for_user(import_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Import not found.")
        return import_public(document)

    def rollback(
        self, *, user_id: ObjectId, import_id: ObjectId, request: Request
    ) -> dict[str, Any]:
        """Delete every transaction created by a completed import."""
        document = self._imports.find_by_id_for_user(import_id, user_id)
        if document is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Import not found.")
        if document["status"] == "rolled_back":
            raise ApiError(
                409,
                ErrorCode.IMPORT_ALREADY_ROLLED_BACK,
                "This import has already been rolled back.",
            )
        if document["status"] != "completed":
            raise ApiError(
                409,
                ErrorCode.IMPORT_NOT_ROLLABLE,
                "Only completed imports can be rolled back.",
            )

        # Phase 7: a transaction referenced by a non-rejected expense report
        # cannot be removed by a rollback either — remove it from the report
        # (or delete the report) first, exactly like a direct deletion.
        transaction_ids = self._transactions.ids_for_import(user_id, import_id)
        claims_blocked = (
            bool(transaction_ids)
            and self._expense_reports is not None
            and (
                self._expense_reports.count_non_rejected_for_transactions(user_id, transaction_ids)
                > 0
            )
        )
        if claims_blocked:
            raise ApiError(
                409,
                ErrorCode.TRANSACTION_IN_EXPENSE_REPORT,
                "The import contains a transaction that is part of an expense report.",
            )

        deleted = self._transactions.delete_by_import_for_user(user_id, import_id)
        updated = self._imports.mark_rolled_back(import_id, user_id)
        self._audit.log(
            AuditAction.IMPORT_ROLLBACK,
            user_id=user_id,
            request=request,
            import_id=str(import_id),
            source=document["source"],
            transactions_deleted=deleted,
        )
        return import_public(updated or document)

    # ------------------------------------------------- dry-run analysis (Phase 1)

    def analyze(
        self,
        *,
        user_id: ObjectId,
        filename: str,
        data: bytes,
        account_id: ObjectId | None,
        request: Request,
    ) -> dict[str, Any]:
        """Dry-run an import: validate and detect duplicates, persist nothing.

        Row-level problems are reported in the result (that is the point of
        the dry run); file-level problems still raise the same ``ApiError``
        as a real import (413 too large, 415 bad format, 422 empty / too
        many rows, 404 bad account).
        """
        max_bytes = current_app.config["IMPORT_MAX_FILE_BYTES"]
        if len(data) > max_bytes:
            raise ApiError(
                413,
                ErrorCode.IMPORT_FILE_TOO_LARGE,
                f"The file exceeds the {max_bytes // 1024} KiB import limit.",
            )
        source = self._detect_source(filename, data)
        rows = self._parse_rows(source, data)
        if not rows:
            raise ApiError(422, ErrorCode.IMPORT_EMPTY, "The file has a header but no rows.")

        if account_id:
            self._resolve_account(user_id, account_id)
        categories_by_name = self._category_index(user_id)

        invalid: list[dict[str, Any]] = []
        parsed: list[ParsedRow] = []
        positions: list[int] = []
        for position, raw in enumerate(rows, start=2):
            try:
                parsed.append(self._validate_row(raw, categories_by_name))
                positions.append(position)
            except ApiError as exc:
                invalid.append(
                    {
                        "row": position,
                        "field": exc.details[0]["field"] if exc.details else None,
                        "message": exc.message,
                    }
                )

        findings = self._find_duplicates(
            user_id=user_id,
            parsed=parsed,
            positions=positions,
            account_id=account_id,
            categories_by_name=categories_by_name,
        )
        result = ImportAnalyzeResult(
            rows=len(rows),
            valid=len(parsed),
            invalid=[RowErrorPublic(**item) for item in invalid],
            duplicates=[DuplicateFinding(**finding) for finding in findings],
            fresh=len(parsed) - len(findings),
        ).model_dump(mode="json")
        self._audit.log(
            AuditAction.IMPORT_ANALYZE,
            user_id=user_id,
            request=request,
            filename=filename,
            source=source,
            rows=len(rows),
            invalid=len(invalid),
            duplicates=len(findings),
        )
        return result

    # --------------------------------------------------------- provider import

    def create_from_rows(
        self,
        *,
        user_id: ObjectId,
        source: str,
        filename: str,
        rows: Sequence[ParsedRow],
        account_id: ObjectId | None,
        request: Request,
    ) -> dict[str, Any] | None:
        """Persist provider rows (bank sync). Duplicate ``external_id`` rows
        are skipped, not fatal.

        Returns the import document, or ``None`` when every row was a
        duplicate (nothing imported: no history entry).
        """
        fresh_rows = rows
        skipped = 0
        external_ids = [row.external_id for row in rows if row.external_id is not None]
        if external_ids:
            existing = self._transactions.existing_external_ids(user_id, external_ids)
            fresh_rows = [row for row in rows if row.external_id not in existing]
            skipped = len(rows) - len(fresh_rows)
        if not fresh_rows and skipped > 0:
            return None

        account = self._resolve_account(user_id, account_id) if account_id else None
        now = utcnow()
        documents = [
            self._transaction_document(
                user_id=user_id,
                row=row,
                account_id=account_id,
                import_id=None,  # set below once the import id exists
                now=now,
            )
            for row in fresh_rows
        ]
        record = self._new_import_record(
            user_id=user_id,
            source=source,
            filename=filename,
            account_id=account_id,
            account=account,
            status="completed",
            counts={"rows": len(rows), "imported": len(documents), "skipped": skipped},
            now=now,
        )
        inserted = self._imports.insert(record)
        import_id = inserted["_id"]
        for document in documents:
            document["import_id"] = import_id
        self._transactions.insert_many(documents)
        self._audit.log(
            AuditAction.IMPORT_CREATE,
            user_id=user_id,
            request=request,
            import_id=str(import_id),
            source=source,
            rows=len(rows),
            imported=len(documents),
            skipped=skipped,
        )
        return inserted

    # ------------------------------------------------------------------ parsing

    @staticmethod
    def _detect_source(filename: str, data: bytes) -> str:
        """Decide ``csv`` or ``excel`` from the extension AND the magic bytes."""
        lower = filename.lower()
        zip_magic = data.startswith(b"PK\x03\x04")
        if lower.endswith((".xlsx", ".xlsm")):
            if not zip_magic:
                raise ApiError(415, ErrorCode.IMPORT_INVALID_FILE, "Not a valid Excel file.")
            return "excel"
        if lower.endswith(".csv") or lower.endswith(".txt"):
            return "csv"
        # Unknown extension: sniff — zip means Excel, readable text means CSV.
        if zip_magic:
            return "excel"
        if ImportService._is_probably_csv(data):
            return "csv"
        raise ApiError(
            415, ErrorCode.IMPORT_INVALID_FILE, "Only .csv and .xlsx files are supported."
        )

    @staticmethod
    def _is_probably_csv(data: bytes) -> bool:
        if b"\x00" in data:
            return False
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return True

    def _parse_rows(self, source: str, data: bytes) -> Sequence[dict[str, str]]:
        """Read the file into raw row dicts keyed by logical column name."""
        if source == "csv":
            text = data.decode("utf-8-sig")  # tolerate a BOM from Excel exports
            reader = csv.reader(io.StringIO(text))
            raw_rows = [row for row in reader if any(cell.strip() for cell in row)]
        else:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheet = workbook.worksheets[0]
            raw_rows = [
                ["" if cell is None else str(cell) for cell in row]
                for row in sheet.iter_rows(values_only=True)
                if any(str(cell).strip() for cell in row if cell is not None)
            ]
            workbook.close()

        if not raw_rows:
            raise ApiError(422, ErrorCode.IMPORT_EMPTY, "The file is empty.")

        max_rows = current_app.config["IMPORT_MAX_ROWS"]
        if len(raw_rows) - 1 > max_rows:
            raise ApiError(
                422,
                ErrorCode.IMPORT_TOO_MANY_ROWS,
                f"Imports accept at most {max_rows} rows.",
            )

        headers = self._map_headers(raw_rows[0])
        return [
            {logical: row[index] if index < len(row) else "" for logical, index in headers.items()}
            for row in raw_rows[1:]
        ]

    @staticmethod
    def _map_headers(header_row: Sequence[str]) -> dict[str, int]:
        """Map the physical header cells to logical column names."""
        mapping: dict[str, int] = {}
        for index, cell in enumerate(header_row):
            normalized = cell.strip().lower()
            for logical, aliases in _HEADER_ALIASES.items():
                if normalized in aliases and logical not in mapping:
                    mapping[logical] = index
                    break
        missing = {"date", "type", "amount", "category"} - set(mapping)
        if missing:
            raise ApiError(
                415,
                ErrorCode.IMPORT_INVALID_FILE,
                "Missing column(s): " + ", ".join(sorted(missing)) + ".",
            )
        # Coordinates are optional, but a half-mapped pair can never validate:
        # reject the file up front instead of failing every row with a cryptic
        # "provided together" message.
        if ("latitude" in mapping) != ("longitude" in mapping):
            missing_pair = "longitude" if "latitude" in mapping else "latitude"
            raise ApiError(
                415,
                ErrorCode.IMPORT_INVALID_FILE,
                f"Missing column(s): {missing_pair} (coordinates come in pairs).",
            )
        return mapping

    # -------------------------------------------------------------- validation

    def _import_rows(
        self,
        *,
        user_id: ObjectId,
        source: str,
        filename: str,
        rows: Sequence[dict[str, str]],
        account_id: ObjectId | None,
        request: Request,
        skip_duplicates: bool = True,
    ) -> dict[str, Any]:
        if not rows:
            raise ApiError(422, ErrorCode.IMPORT_EMPTY, "The file has a header but no rows.")

        account = self._resolve_account(user_id, account_id) if account_id else None
        categories_by_name = self._category_index(user_id)

        errors: list[dict[str, Any]] = []
        parsed: list[ParsedRow] = []
        positions: list[int] = []
        for position, raw in enumerate(rows, start=2):  # row 1 is the header
            try:
                parsed.append(self._validate_row(raw, categories_by_name))
                positions.append(position)
            except ApiError as exc:
                errors.append(
                    {
                        "row": position,
                        "field": exc.details[0]["field"] if exc.details else None,
                        "message": exc.message,
                    }
                )
                # Keep scanning to count every error; only the first
                # MAX_ROW_ERRORS_KEPT are stored / returned.

        now = utcnow()
        if errors:
            record = self._new_import_record(
                user_id=user_id,
                source=source,
                filename=filename,
                account_id=account_id,
                account=account,
                status="failed",
                counts={"rows": len(rows), "imported": 0, "skipped": 0, "duplicates": 0},
                now=now,
            )
            record["row_errors"] = errors[:MAX_ROW_ERRORS_KEPT]
            inserted = self._imports.insert(record)
            self._audit.log(
                AuditAction.IMPORT_CREATE,
                user_id=user_id,
                request=request,
                import_id=str(inserted["_id"]),
                source=source,
                rows=len(rows),
                imported=0,
                failed=True,
            )
            raise ApiError(
                422,
                ErrorCode.IMPORT_ROW_ERRORS,
                f"{len(errors)} invalid row(s); nothing was imported.",
                details={
                    "import_id": str(inserted["_id"]),
                    "errors": errors[:MAX_ROW_ERRORS_KEPT],
                },
            )

        # Phase 1: duplicate detection (earlier rows of the same file and
        # existing transactions of this user share the duplicate key).
        findings = self._find_duplicates(
            user_id=user_id,
            parsed=parsed,
            positions=positions,
            account_id=account_id,
            categories_by_name=categories_by_name,
        )
        duplicate_rows = {finding["row"] for finding in findings}
        kept = (
            list(zip(positions, parsed, strict=True))
            if not skip_duplicates
            else [
                pair
                for pair in zip(positions, parsed, strict=True)
                if pair[0] not in duplicate_rows
            ]
        )

        record = self._new_import_record(
            user_id=user_id,
            source=source,
            filename=filename,
            account_id=account_id,
            account=account,
            status="completed",
            counts={
                "rows": len(rows),
                "imported": len(kept),
                "skipped": len(rows) - len(kept) if skip_duplicates else 0,
                "duplicates": len(findings),
            },
            now=now,
        )
        inserted = self._imports.insert(record)
        documents = [
            self._transaction_document(
                user_id=user_id,
                row=row,
                account_id=account_id,
                import_id=inserted["_id"],
                now=now,
            )
            for _, row in kept
        ]
        self._transactions.insert_many(documents)
        self._audit.log(
            AuditAction.IMPORT_CREATE,
            user_id=user_id,
            request=request,
            import_id=str(inserted["_id"]),
            source=source,
            rows=len(rows),
            imported=len(kept),
            skip_duplicates=skip_duplicates,
            duplicates=len(findings),
        )
        return import_public(inserted)

    # ------------------------------------------- duplicate detection (Phase 1)

    def _find_duplicates(
        self,
        *,
        user_id: ObjectId,
        parsed: Sequence[ParsedRow],
        positions: Sequence[int],
        account_id: ObjectId | None,
        categories_by_name: dict[tuple[str, str], ObjectId],
    ) -> Sequence[dict[str, Any]]:
        """Flag rows duplicating an earlier row or an existing transaction.

        The duplicate key is ``(account_id, date, type, amount, category_id)``:
        same import account, same day, same direction, same exact TND amount
        (3 decimals) and same category. The note is deliberately excluded —
        bank exports frequently vary it. Later occurrences of a key inside
        the file are ``in_file`` duplicates (the first row is kept); keys
        already present in the user's transactions are ``existing``
        duplicates. The lookup is scoped by ``user_id``: another user's
        identical transaction is never a duplicate (IDOR safety).
        """
        names_by_id = {category_id: name for (_, name), category_id in categories_by_name.items()}
        seen: set[tuple[Any, ...]] = set()
        findings: list[dict[str, Any]] = []
        candidates: list[tuple[int, ParsedRow, tuple[Any, ...]]] = []
        for position, row in zip(positions, parsed, strict=True):
            key = (account_id, row.date, row.type, row.amount, row.category_id)
            if key in seen:
                findings.append(self._duplicate_finding(position, row, "in_file", names_by_id))
                continue
            seen.add(key)
            candidates.append((position, row, key))
        if candidates:
            distinct_dates = sorted({row.date for _, row, _ in candidates})
            existing = self._transactions.existing_duplicate_keys(user_id, distinct_dates)
            for position, row, key in candidates:
                if key in existing:
                    findings.append(self._duplicate_finding(position, row, "existing", names_by_id))
        findings.sort(key=lambda finding: finding["row"])
        return findings

    @staticmethod
    def _duplicate_finding(
        position: int,
        row: ParsedRow,
        reason: str,
        names_by_id: dict[ObjectId, str],
    ) -> dict[str, Any]:
        """One duplicate report entry (row numbers start at 2: 1 = header)."""
        return {
            "row": position,
            "reason": reason,
            "date": row.date,
            "type": row.type,
            "amount": f"{row.amount:.3f}",
            "category": names_by_id.get(row.category_id, "") if row.category_id else "",
            "note": row.note,
        }

    def _validate_row(
        self, raw: dict[str, str], categories_by_name: dict[tuple[str, str], ObjectId]
    ) -> ParsedRow:
        """Validate one raw row; raises ``ApiError`` with a field-level detail."""
        raw_type = (raw.get("type") or "").strip().lower()
        type_ = _TYPE_ALIASES.get(raw_type)
        if type_ is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "type must be income or expense",
                [{"field": "type"}],
            )

        raw_amount = (raw.get("amount") or "").strip().replace(",", ".")
        try:
            amount = parse_amount(raw_amount)
        except Exception as exc:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "amount is not a valid TND amount",
                [{"field": "amount"}],
            ) from exc

        raw_date = (raw.get("date") or "").strip()
        when = self._parse_date(raw_date)
        if when is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "date must be YYYY-MM-DD or DD/MM/YYYY",
                [{"field": "date"}],
            )

        category_name = (raw.get("category") or "").strip().lower()
        category_id = categories_by_name.get((type_, category_name))
        if category_id is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                f"unknown {type_} category: {raw.get('category', '').strip() or '(empty)'}",
                [{"field": "category"}],
            )

        note = (raw.get("note") or "").strip()
        if len(note) > MAX_NOTE_LENGTH:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                f"note exceeds {MAX_NOTE_LENGTH} characters",
                [{"field": "note"}],
            )

        raw_scope = (raw.get("scope") or "").strip().lower()
        scope = _SCOPE_ALIASES.get(raw_scope) if raw_scope else None
        if raw_scope and scope is None:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "scope must be personal or professional",
                [{"field": "scope"}],
            )

        latitude, longitude = self._validate_coordinates(raw)

        return ParsedRow(
            date=when,
            type=type_,
            amount=amount,
            category_id=category_id,
            note=note or None,
            scope=scope,
            latitude=latitude,
            longitude=longitude,
        )

    @staticmethod
    def _validate_coordinates(raw: dict[str, str]) -> tuple[float | None, float | None]:
        """Optional WGS84 pair from the ``latitude``/``longitude`` columns.

        Accepts the French decimal comma like the amount parser; both parts
        must be present, numeric and inside their geographic range. Raises
        ``ApiError`` with a field-level detail otherwise.
        """
        raw_lat = (raw.get("latitude") or "").strip().replace(",", ".")
        raw_lng = (raw.get("longitude") or "").strip().replace(",", ".")
        if raw_lat == "" and raw_lng == "":
            return None, None
        if raw_lat == "" or raw_lng == "":
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "latitude and longitude must be provided together",
                [{"field": "latitude" if raw_lat == "" else "longitude"}],
            )
        try:
            latitude = float(raw_lat)
            longitude = float(raw_lng)
        except ValueError as exc:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "latitude and longitude must be numbers",
                [{"field": "coordinates"}],
            ) from exc
        if not (-90 <= latitude <= 90):
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "latitude must be between -90 and 90",
                [{"field": "latitude"}],
            )
        if not (-180 <= longitude <= 180):
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "longitude must be between -180 and 180",
                [{"field": "longitude"}],
            )
        return latitude, longitude

    @staticmethod
    def _parse_date(raw: str) -> datetime | None:
        """Accept ISO dates (YYYY-MM-DD) and French DD/MM/YYYY, UTC midnight.

        Datetime suffixes (``T10:30`` or a trailing time) are ignored.
        """
        raw = raw.split("T")[0].split(" ")[0][:10]
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=UTC)
            except ValueError:
                continue
        return None

    # ------------------------------------------------------------------ helpers

    def _category_index(self, user_id: ObjectId) -> dict[tuple[str, str], ObjectId]:
        """(kind, lowercase name) -> category id, for row lookups."""
        index: dict[tuple[str, str], ObjectId] = {}
        for category in self._categories.list_for_user(user_id):
            index[(category["kind"], category["name"].lower())] = category["_id"]
        return index

    def _resolve_account(self, user_id: ObjectId, account_id: ObjectId | None) -> dict[str, Any]:
        account = self._accounts.find_by_id_for_user(account_id, user_id)  # type: ignore[arg-type]
        if account is None:
            raise ApiError(404, ErrorCode.ACCOUNT_NOT_FOUND, "Account not found.")
        if account.get("archived"):
            raise ApiError(409, ErrorCode.ACCOUNT_ARCHIVED, "This account is archived.")
        return account

    @staticmethod
    def _account_snapshot(account: dict[str, Any] | None) -> dict[str, Any] | None:
        if account is None:
            return None
        return {
            "_id": account["_id"],
            "name": account["name"],
            "type": account["type"],
            "currency": account["currency"],
        }

    def _new_import_record(
        self,
        *,
        user_id: ObjectId,
        source: str,
        filename: str,
        account_id: ObjectId | None,
        account: dict[str, Any] | None,
        status: str,
        counts: dict[str, int],
        now: datetime,
    ) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "source": source,
            "filename": filename,
            "account_id": account_id,
            "account": self._account_snapshot(account),
            "status": status,
            "counts": counts,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }

    @staticmethod
    def _transaction_document(
        *,
        user_id: ObjectId,
        row: ParsedRow,
        account_id: ObjectId | None,
        import_id: ObjectId | None,
        now: datetime,
    ) -> dict[str, Any]:
        document: dict[str, Any] = {
            "user_id": user_id,
            "type": row.type,
            "amount": to_decimal128(row.amount),
            "currency": "TND",
            "category_id": row.category_id,
            "account_id": account_id,
            "note": row.note,
            "date": row.date,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        if import_id is not None:
            document["import_id"] = import_id
        if row.external_id is not None:
            document["external_id"] = row.external_id
        if row.scope is not None:
            document["scope"] = row.scope

        if row.latitude is not None:
            document["latitude"] = row.latitude
            document["longitude"] = row.longitude
        return document
