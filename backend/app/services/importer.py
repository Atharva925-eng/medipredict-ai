"""
CSV import for MediPredict AI: parsing, column mapping, validation, chunked loading and rollback.

Rules (see docs/import_design.md):
- Only administrators import (enforced in the API layer).
- Unmapped CSV columns are ignored and never stored.
- Imported readings and events can only belong to IMPORTED assets, so simulated and
  real data are never mixed on one asset.
- Every imported row carries data_source = 'imported' and its batch id.
"""

import csv
import datetime as dt
import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from backend.app.core.config import PROJECT_ROOT
from backend.app.models.tables import (
    EVENT_TYPES,
    Alert,
    Asset,
    DailyReading,
    MaintenanceEvent,
    MaintenanceSchedule,
    RiskPrediction,
)
from ml.src import config as ml_config
from ml.src import fleet_spec as fs

UPLOAD_DIR = PROJECT_ROOT / "backend" / "uploads"
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ROWS = 200_000
MAX_COLUMNS = 60
CHUNK = 5000
MAX_EXAMPLES = 50
PREVIEW_ROWS = 5
DATA_TYPES = ("assets", "readings", "events")

MIN_DATE = dt.date(2000, 1, 1)
MAX_DATE = dt.date(2100, 12, 31)

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_NUMBER = re.compile(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,29}")
TYPE_LOOKUP = {t.lower(): t for t in fs.ASSET_TYPES}

RANGES = {
    "usage_hours_today": ml_config.FLEET_VALID_RANGES["usage_hours_today"],
    "cumulative_operating_hours": (0, 10_000_000),
    "temperature_c": ml_config.FLEET_VALID_RANGES["temperature_c"],
    "vibration_mm_s": ml_config.FLEET_VALID_RANGES["vibration_mm_s"],
    "error_count_daily": ml_config.FLEET_VALID_RANGES["error_count_daily"],
    "ambient_humidity_pct": ml_config.FLEET_VALID_RANGES["ambient_humidity_pct"],
}


class ImportProblem(Exception):
    """A problem the administrator can fix. `status` is the HTTP status code to return."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class FieldSpec:
    name: str
    required: bool
    help: str
    aliases: tuple = ()


FIELDS = {
    "assets": [
        FieldSpec("asset_code", True, "Unique code: letters, digits, dot, underscore or hyphen (max 30). Stored in upper case.", ("asset_id", "code", "equipment_id", "asset_no")),
        FieldSpec("asset_name", True, "Display name (max 120).", ("name", "equipment_name")),
        FieldSpec("asset_type", True, "One of: " + ", ".join(fs.ASSET_TYPES), ("type", "equipment_type", "category")),
        FieldSpec("area", True, "Hospital area or department (max 60).", ("department", "location", "ward")),
        FieldSpec("install_year", True, "Year installed, 1950 to 2100.", ("year_installed", "installation_year", "year")),
        FieldSpec("criticality", True, "1 = low, 2 = medium, 3 = high.", ("criticality_level",)),
        FieldSpec("service_interval_days", True, "Planned days between services, 7 to 730.", ("service_interval", "maintenance_interval_days")),
        FieldSpec("model_type", False, "Equipment model (max 40). Default: Unknown.", ("model", "model_name")),
        FieldSpec("serial_number", False, "Serial number (max 60). Default: Unknown.", ("serial", "serial_no")),
    ],
    "readings": [
        FieldSpec("asset_code", True, "Code of an IMPORTED asset.", ("asset_id", "code", "equipment_id")),
        FieldSpec("reading_date", True, "Date as YYYY-MM-DD.", ("date",)),
        FieldSpec("usage_hours_today", True, "Hours in use that day, 0 to 24.", ("usage_hours", "hours_used", "operating_hours")),
        FieldSpec("cumulative_operating_hours", True, "Total lifetime operating hours, 0 or more.", ("total_operating_hours", "cumulative_hours")),
        FieldSpec("days_since_last_service", True, "Whole days since the last service, 0 or more.", ("days_since_service",)),
        FieldSpec("temperature_c", True, "Temperature in degrees Celsius, 0 to 130.", ("temperature", "temp_c")),
        FieldSpec("vibration_mm_s", True, "Vibration in mm/s, 0 to 30.", ("vibration",)),
        FieldSpec("error_count_daily", True, "Errors logged that day, whole number 0 to 200.", ("errors", "error_count")),
        FieldSpec("ambient_humidity_pct", True, "Room humidity in percent, 0 to 100.", ("humidity",)),
    ],
    "events": [
        FieldSpec("asset_code", True, "Code of an IMPORTED asset.", ("asset_id", "code", "equipment_id")),
        FieldSpec("event_date", True, "Date as YYYY-MM-DD.", ("date",)),
        FieldSpec("event_type", True, "One of: " + ", ".join(EVENT_TYPES), ("type", "event")),
        FieldSpec("description", False, "Short note (max 500). Do NOT include names of staff or patients.", ("notes", "details")),
    ],
}


# ------------------------------------------------------------------ files
def safe_name(filename: str | None) -> str:
    base = re.split(r"[\\/]", filename or "")[-1]
    base = " ".join(_CONTROL.sub("", base).split())
    return base[:200] or "upload.csv"


def paths(batch_id: int) -> tuple[Path, Path]:
    return UPLOAD_DIR / f"batch_{batch_id}.csv", UPLOAD_DIR / f"batch_{batch_id}.json"


def save_upload(src, dest: Path) -> tuple[int, str]:
    """Copy an upload to `dest` in chunks, enforcing the size limit. Returns (bytes, sha256)."""
    size = 0
    sha = hashlib.sha256()
    with open(dest, "wb") as out:
        while True:
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ImportProblem(f"The file is larger than {MAX_FILE_BYTES / 1024 / 1024:g} MB.", 413)
            if b"\x00" in chunk:
                raise ImportProblem("This does not look like a text CSV file (binary content found).")
            sha.update(chunk)
            out.write(chunk)
    if size == 0:
        raise ImportProblem("The file is empty.")
    return size, sha.hexdigest()


def sha256_of(path: Path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def save_state(batch_id: int, state: dict) -> None:
    paths(batch_id)[1].write_text(json.dumps(state), encoding="utf-8")


def load_state(batch_id: int) -> dict:
    csv_path, state_path = paths(batch_id)
    if not csv_path.exists() or not state_path.exists():
        raise ImportProblem("The uploaded file is no longer available. Cancel this batch and upload again.", 409)
    return json.loads(state_path.read_text(encoding="utf-8"))


def delete_staged(batch_id: int) -> None:
    for p in paths(batch_id):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass  # a locked file is removed by a later cancel; the database record is the source of truth


def read_header(path: Path) -> tuple[str, list[str]]:
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            first = fh.readline()
    except UnicodeDecodeError:
        raise ImportProblem("The file is not valid UTF-8 text. Save it as 'CSV UTF-8' and upload again.")
    if not first.strip():
        raise ImportProblem("The file has no header row.")
    delimiter = max((",", ";", "\t"), key=first.count)
    try:
        columns = [c.strip() for c in next(csv.reader([first], delimiter=delimiter))]
    except csv.Error as exc:
        raise ImportProblem(f"The header row is not a well-formed CSV line ({exc}).")
    if len(columns) > MAX_COLUMNS:
        raise ImportProblem(f"More than {MAX_COLUMNS} columns.")
    if any(not c for c in columns):
        raise ImportProblem("The header row has an empty column name.")
    if len({c.lower() for c in columns}) != len(columns):
        raise ImportProblem("The header row has duplicate column names.")
    return delimiter, columns


def iter_rows(path: Path, delimiter: str):
    """Yield (line_number, cells) for every non-blank data row."""
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh, delimiter=delimiter)
            next(reader, None)  # header
            for cells in reader:
                if not any(c.strip() for c in cells):
                    continue
                yield reader.line_num, cells
    except UnicodeDecodeError:
        raise ImportProblem("The file is not valid UTF-8 text. Save it as 'CSV UTF-8' and upload again.")
    except csv.Error as exc:
        raise ImportProblem(f"The file is not a well-formed CSV ({exc}).")


def preview_rows(path: Path, delimiter: str, limit: int = PREVIEW_ROWS) -> list[list[str]]:
    out: list[list[str]] = []
    gen = iter_rows(path, delimiter)
    try:
        for _, cells in gen:
            out.append([c[:60] for c in cells])
            if len(out) >= limit:
                break
    except ImportProblem:
        pass
    finally:
        gen.close()  # release the file handle (Windows cannot delete open files)
    return out


# ---------------------------------------------------------------- mapping
def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def suggest_mapping(data_type: str, columns: list[str]) -> dict[str, str]:
    norm = {c: _norm(c) for c in columns}
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for f in FIELDS[data_type]:
        match = next((c for c, n in norm.items() if c not in used and n == f.name), None) or next(
            (c for c, n in norm.items() if c not in used and n in f.aliases), None
        )
        if match:
            mapping[f.name] = match
            used.add(match)
    return mapping


def check_mapping(data_type: str, columns: list[str], mapping: dict[str, str]) -> None:
    names = {f.name for f in FIELDS[data_type]}
    unknown = [k for k in mapping if k not in names]
    if unknown:
        raise ImportProblem(f"Unknown field(s) in the mapping: {', '.join(unknown)}.", 422)
    absent = [v for v in mapping.values() if v not in columns]
    if absent:
        raise ImportProblem(f"Column(s) not found in the file: {', '.join(absent)}.", 422)
    if len(set(mapping.values())) != len(mapping.values()):
        raise ImportProblem("A file column can be mapped to only one field.", 422)
    missing = [f.name for f in FIELDS[data_type] if f.required and f.name not in mapping]
    if missing:
        raise ImportProblem(f"Required field(s) not mapped: {', '.join(missing)}.", 422)


# ------------------------------------------------------------- validation
class Report:
    def __init__(self):
        self.received = 0
        self.rejected_rows: set[int] = set()
        self.reasons: Counter = Counter()
        self.examples: list[dict] = []

    def reject(self, row: int, field: str, reason: str, value=None) -> None:
        self.rejected_rows.add(row)
        self.reasons[f"{field}: {reason}"] += 1
        if len(self.examples) < MAX_EXAMPLES:
            shown = None if value is None else str(value)[:40]
            self.examples.append({"row": row, "field": field, "reason": reason, "value": shown})


class Cells:
    """Reads and checks the mapped cells of one CSV row. Problems go into the report."""

    def __init__(self, cells, idx, mapping, row, report):
        self.cells, self.idx, self.mapping, self.row, self.report = cells, idx, mapping, row, report
        self.bad = False

    def fail(self, field, reason, value=None):
        self.bad = True
        self.report.reject(self.row, field, reason, value)

    def _raw(self, field):
        col = self.mapping.get(field)
        if col is None:
            return None
        i = self.idx[col]
        if i >= len(self.cells):
            return None
        value = " ".join(_CONTROL.sub("", self.cells[i]).split())
        return value or None

    def text(self, field, maxlen, required=True):
        v = self._raw(field)
        if v is None:
            if required:
                self.fail(field, "required value is missing")
            return None
        if len(v) > maxlen:
            self.fail(field, f"longer than {maxlen} characters", v)
            return None
        return v

    def number(self, field, lo, hi, required=True):
        v = self._raw(field)
        if v is None:
            if required:
                self.fail(field, "required value is missing")
            return None
        if not _NUMBER.fullmatch(v):
            self.fail(field, "not a number", v)
            return None
        x = float(v)
        if not math.isfinite(x) or not lo <= x <= hi:
            self.fail(field, f"outside the allowed range {lo} to {hi}", v)
            return None
        return x

    def integer(self, field, lo, hi, required=True):
        x = self.number(field, lo, hi, required)
        if x is None:
            return None
        if not x.is_integer():
            self.fail(field, "not a whole number", x)
            return None
        return int(x)

    def date(self, field):
        v = self._raw(field)
        if v is None:
            self.fail(field, "required value is missing")
            return None
        if not _DATE.fullmatch(v):
            self.fail(field, "not a date in YYYY-MM-DD format", v)
            return None
        try:
            d = dt.date.fromisoformat(v)
        except ValueError:
            self.fail(field, "not a real calendar date", v)
            return None
        if not MIN_DATE <= d <= MAX_DATE:
            self.fail(field, "outside 2000-01-01 to 2100-12-31", v)
            return None
        return d


@dataclass
class Lookups:
    asset_ids: dict  # every asset code -> id
    imported_ids: dict  # imported asset code -> id


def _lookups(db: Session) -> Lookups:
    rows = db.execute(select(Asset.asset_code, Asset.id, Asset.data_source)).all()
    return Lookups(
        asset_ids={code: i for code, i, _ in rows},
        imported_ids={code: i for code, i, source in rows if source == "imported"},
    )


def _resolve_imported_asset(c: Cells, look: Lookups, code):
    if code is None:
        return None
    key = code.upper()
    if key in look.imported_ids:
        return look.imported_ids[key]
    if key in look.asset_ids:
        c.fail("asset_code", "not an imported asset: data can only be imported for assets that were themselves imported", code)
    else:
        c.fail("asset_code", "unknown asset code (import the assets first)", code)
    return None


def _clean_asset(c: Cells, look: Lookups):
    code = c.text("asset_code", 30)
    if code is not None and not _CODE.fullmatch(code):
        c.fail("asset_code", "use letters, digits, dot, underscore or hyphen only", code)
        code = None
    name = c.text("asset_name", 120)
    raw_type = c.text("asset_type", 40)
    asset_type = None
    if raw_type is not None:
        asset_type = TYPE_LOOKUP.get(raw_type.lower())
        if asset_type is None:
            c.fail("asset_type", "not a type the model was trained on (" + ", ".join(fs.ASSET_TYPES) + ")", raw_type)
    area = c.text("area", 60)
    year = c.integer("install_year", 1950, 2100)
    crit = c.integer("criticality", 1, 3)
    interval = c.integer("service_interval_days", 7, 730)
    model_type = c.text("model_type", 40, required=False) or "Unknown"
    serial = c.text("serial_number", 60, required=False) or "Unknown"
    if code is not None and code.upper() in look.asset_ids:
        c.fail("asset_code", "already exists in the database", code)
    if c.bad:
        return None, None
    code = code.upper()
    record = dict(
        asset_code=code, asset_name=name, asset_type=asset_type, area=area, model_type=model_type,
        install_year=year, serial_number=serial, criticality=crit,
        criticality_label=fs.CRITICALITY_LABELS[crit], service_interval_days=interval,
        data_source="imported",
    )
    return record, code


def _clean_reading(c: Cells, look: Lookups):
    code = c.text("asset_code", 30)
    day = c.date("reading_date")
    usage = c.number("usage_hours_today", *RANGES["usage_hours_today"])
    cumulative = c.number("cumulative_operating_hours", *RANGES["cumulative_operating_hours"])
    since = c.integer("days_since_last_service", 0, 20000)
    temp = c.number("temperature_c", *RANGES["temperature_c"])
    vib = c.number("vibration_mm_s", *RANGES["vibration_mm_s"])
    errors = c.integer("error_count_daily", *RANGES["error_count_daily"])
    humidity = c.number("ambient_humidity_pct", *RANGES["ambient_humidity_pct"])
    asset_id = _resolve_imported_asset(c, look, code)
    if c.bad:
        return None, None
    record = dict(
        asset_id=asset_id, reading_date=day, usage_hours_today=usage,
        cumulative_operating_hours=cumulative, days_since_last_service=since, temperature_c=temp,
        vibration_mm_s=vib, error_count_daily=errors, ambient_humidity_pct=humidity,
        data_source="imported",
    )
    return record, (asset_id, day)


def _clean_event(c: Cells, look: Lookups):
    code = c.text("asset_code", 30)
    day = c.date("event_date")
    raw = c.text("event_type", 30)
    event_type = None
    if raw is not None:
        event_type = raw.lower().replace(" ", "_")
        if event_type not in EVENT_TYPES:
            c.fail("event_type", "must be one of: " + ", ".join(EVENT_TYPES), raw)
            event_type = None
    description = c.text("description", 500, required=False)
    asset_id = _resolve_imported_asset(c, look, code)
    if c.bad:
        return None, None
    record = dict(
        asset_id=asset_id, event_date=day, event_type=event_type, description=description,
        data_source="imported",
    )
    return record, (asset_id, day, event_type)


CLEANERS = {"assets": _clean_asset, "readings": _clean_reading, "events": _clean_event}
MODELS = {"assets": Asset, "readings": DailyReading, "events": MaintenanceEvent}


def _drop_existing(db: Session, data_type: str, accepted: list, report: Report) -> list:
    """Reject rows whose key already exists in the database."""
    if data_type == "assets" or not accepted:
        return accepted
    ids = {r["asset_id"] for _, r in accepted}
    if data_type == "readings":
        days = [r["reading_date"] for _, r in accepted]
        existing = {
            (a, d)
            for a, d in db.execute(
                select(DailyReading.asset_id, DailyReading.reading_date).where(
                    DailyReading.asset_id.in_(ids), DailyReading.reading_date.between(min(days), max(days))
                )
            )
        }
        key = lambda r: (r["asset_id"], r["reading_date"])  # noqa: E731
    else:
        days = [r["event_date"] for _, r in accepted]
        existing = {
            (a, d, t)
            for a, d, t in db.execute(
                select(MaintenanceEvent.asset_id, MaintenanceEvent.event_date, MaintenanceEvent.event_type).where(
                    MaintenanceEvent.asset_id.in_(ids), MaintenanceEvent.event_date.between(min(days), max(days))
                )
            )
        }
        key = lambda r: (r["asset_id"], r["event_date"], r["event_type"])  # noqa: E731
    kept = []
    for row_no, record in accepted:
        if key(record) in existing:
            report.reject(row_no, "(row)", "already exists in the database")
        else:
            kept.append((row_no, record))
    return kept


def validate_file(db: Session, data_type: str, path: Path, delimiter: str, columns: list[str], mapping: dict[str, str]):
    """Check every row. Returns (accepted rows as (line, record) pairs, report dict). Writes nothing."""
    check_mapping(data_type, columns, mapping)
    idx = {name: i for i, name in enumerate(columns)}
    look = _lookups(db)
    clean = CLEANERS[data_type]
    report = Report()
    accepted: list = []
    seen: set = set()

    for row_no, cells in iter_rows(path, delimiter):
        report.received += 1
        if report.received > MAX_ROWS:
            raise ImportProblem(f"More than {MAX_ROWS:,} rows. Split the file into smaller files.", 413)
        if len(cells) > len(columns) and any(x.strip() for x in cells[len(columns):]):
            report.reject(row_no, "(row)", "more cells than the header has columns")
            continue
        record, key = clean(Cells(cells, idx, mapping, row_no, report), look)
        if record is None:
            continue
        if key in seen:
            report.reject(row_no, "(row)", "duplicate of an earlier row in this file")
            continue
        seen.add(key)
        accepted.append((row_no, record))

    accepted = _drop_existing(db, data_type, accepted, report)

    unmapped = [c for c in columns if c not in set(mapping.values())]
    warnings = []
    if unmapped:
        warnings.append("These columns are not mapped and will be ignored, never stored: " + ", ".join(unmapped))
    result = {
        "data_type": data_type,
        "rows_received": report.received,
        "rows_accepted": len(accepted),
        "rows_rejected": len(report.rejected_rows),
        "problems_by_reason": dict(report.reasons.most_common()),
        "examples": report.examples,
        "examples_note": f"Up to {MAX_EXAMPLES} examples are shown. Row numbers are line numbers in the file (the header is line 1).",
        "unmapped_columns": unmapped,
        "warnings": warnings,
    }
    return accepted, result


# ---------------------------------------------------------------- loading
def insert_rows(db: Session, data_type: str, accepted: list, batch_id: int) -> int:
    model = MODELS[data_type]
    rows = [{**record, "batch_id": batch_id} for _, record in accepted]
    for i in range(0, len(rows), CHUNK):
        db.execute(insert(model), rows[i : i + CHUNK])
    return len(rows)


def rollback_rows(db: Session, batch) -> int:
    """Delete exactly the rows of one batch. Assets with dependent records cannot be rolled back."""
    if batch.data_type == "assets":
        ids = select(Asset.id).where(Asset.batch_id == batch.id)
        blockers = {}
        for label, model in (
            ("daily_readings", DailyReading),
            ("maintenance_events", MaintenanceEvent),
            ("risk_predictions", RiskPrediction),
            ("alerts", Alert),
            ("maintenance_schedules", MaintenanceSchedule),
        ):
            n = db.scalar(select(func.count()).select_from(model).where(model.asset_id.in_(ids)))
            if n:
                blockers[label] = n
        if blockers:
            detail = ", ".join(f"{k}: {v}" for k, v in blockers.items())
            raise ImportProblem(
                "These assets cannot be rolled back because other records depend on them "
                f"({detail}). Roll back the readings and events batches first. "
                "Assets with maintenance schedules cannot be rolled back in the app.",
                409,
            )
        result = db.execute(delete(Asset).where(Asset.batch_id == batch.id))
    else:
        model = MODELS[batch.data_type]
        result = db.execute(delete(model).where(model.batch_id == batch.id))
    return result.rowcount
