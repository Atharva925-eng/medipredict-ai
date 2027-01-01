"""Administrator-only CSV import: upload, column mapping, validation report, commit, rollback."""

import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.auth_deps import require_admin
from backend.app.db.session import get_db
from backend.app.models.tables import AuditLog, ImportBatch, User
from backend.app.services import importer
from backend.app.services.importer import FIELDS, ImportProblem

log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/api/imports", tags=["imports"], dependencies=[Depends(require_admin)])

DataType = Literal["assets", "readings", "events"]


class ValidateBody(BaseModel):
    mapping: dict[str, str]


class CommitBody(BaseModel):
    expected_rows_accepted: int = Field(ge=1)
    accept_rejected_rows: bool = False
    confirm_permission: bool


def _http(exc: ImportProblem) -> HTTPException:
    return HTTPException(exc.status, str(exc))


def _batch_dict(b: ImportBatch, username: str | None = None) -> dict:
    return {
        "id": b.id, "data_type": b.data_type, "source_name": b.source_name, "status": b.status,
        "rows_received": b.rows_received, "rows_accepted": b.rows_accepted,
        "rows_rejected": b.rows_rejected, "note": b.note, "created_by": b.created_by,
        "created_by_username": username, "created_at": b.created_at,
    }


def _get_batch(db: Session, batch_id: int, lock: bool = False) -> ImportBatch:
    stmt = select(ImportBatch).where(ImportBatch.id == batch_id)
    if lock:
        stmt = stmt.with_for_update()
    batch = db.scalar(stmt)
    if batch is None:
        raise HTTPException(404, "Import batch not found.")
    return batch


def _audit(db: Session, admin: User, action: str, batch_id: int, details: dict | None = None) -> None:
    db.add(
        AuditLog(
            user_id=admin.id, action=action, entity="import_batch",
            entity_id=str(batch_id), details=details or {},
        )
    )


def _field_dicts(data_type: str) -> list[dict]:
    return [
        {"name": f.name, "required": f.required, "help": f.help, "aliases": list(f.aliases)}
        for f in FIELDS[data_type]
    ]


@router.get("/fields")
def import_fields():
    return {
        "limits": {
            "max_file_megabytes": importer.MAX_FILE_BYTES / 1024 / 1024,
            "max_rows": importer.MAX_ROWS,
            "max_columns": importer.MAX_COLUMNS,
            "encoding": "UTF-8 text, comma, semicolon or tab separated, dates as YYYY-MM-DD",
        },
        "rules": [
            "Only mapped columns are stored. Unmapped columns are ignored.",
            "Import assets first. Readings and events can only be imported for assets that were themselves imported.",
            "Do not include patient or staff names anywhere in the file.",
            "You need the hospital's written permission before importing real data.",
        ],
        "data_types": {t: _field_dicts(t) for t in FIELDS},
    }


@router.get("")
def list_batches(
    status: str | None = Query(None, max_length=20),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = (
        select(ImportBatch, User.username)
        .select_from(ImportBatch)
        .outerjoin(User, User.id == ImportBatch.created_by)
        .order_by(ImportBatch.id.desc())
        .limit(limit)
    )
    if status:
        stmt = stmt.where(ImportBatch.status == status)
    return [_batch_dict(b, name) for b, name in db.execute(stmt).all()]


@router.post("", status_code=201)
def upload(
    data_type: DataType = Form(...),
    note: str | None = Form(None, max_length=500),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = importer.safe_name(file.filename)
    if not name.lower().endswith(".csv"):
        raise HTTPException(400, "Only .csv files are accepted.")
    importer.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    tmp = importer.UPLOAD_DIR / f"tmp_{uuid.uuid4().hex}.part"
    batch_id = None
    try:
        size, sha = importer.save_upload(file.file, tmp)
        delimiter, columns = importer.read_header(tmp)
        batch = ImportBatch(data_type=data_type, source_name=name, status="pending", created_by=admin.id, note=note)
        db.add(batch)
        db.flush()
        batch_id = batch.id
        csv_path, _ = importer.paths(batch_id)
        tmp.replace(csv_path)
        importer.save_state(
            batch_id, {"data_type": data_type, "delimiter": delimiter, "columns": columns, "sha256": sha, "mapping": None}
        )
        _audit(db, admin, "import_uploaded", batch_id,
               {"data_type": data_type, "file_name": name, "bytes": size, "sha256": sha})
        db.commit()
    except ImportProblem as exc:
        db.rollback()
        tmp.unlink(missing_ok=True)
        if batch_id is not None:
            importer.delete_staged(batch_id)
        raise _http(exc)
    except Exception:
        db.rollback()
        tmp.unlink(missing_ok=True)
        if batch_id is not None:
            importer.delete_staged(batch_id)
        raise

    db.refresh(batch)
    suggested = importer.suggest_mapping(data_type, columns)
    return {
        "batch": _batch_dict(batch),
        "delimiter": delimiter,
        "columns": columns,
        "suggested_mapping": suggested,
        "missing_required_fields": [f.name for f in FIELDS[data_type] if f.required and f.name not in suggested],
        "preview_rows": importer.preview_rows(csv_path, delimiter),
        "fields": _field_dicts(data_type),
        "note": "Nothing has been imported yet. Only columns you map will be stored.",
    }


@router.post("/{batch_id}/validate")
def validate(batch_id: int, body: ValidateBody, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    batch = _get_batch(db, batch_id)
    if batch.status not in ("pending", "validated"):
        raise HTTPException(409, f"This batch is '{batch.status}' and cannot be validated.")
    mapping = {k: v for k, v in body.mapping.items() if v}
    try:
        state = importer.load_state(batch.id)
        accepted, report = importer.validate_file(
            db, batch.data_type, importer.paths(batch.id)[0], state["delimiter"], state["columns"], mapping
        )
    except ImportProblem as exc:
        raise _http(exc)

    batch.status = "validated"
    batch.rows_received = report["rows_received"]
    batch.rows_accepted = report["rows_accepted"]
    batch.rows_rejected = report["rows_rejected"]
    state["mapping"] = mapping
    importer.save_state(batch.id, state)
    _audit(db, admin, "import_validated", batch.id,
           {"rows_received": report["rows_received"], "rows_accepted": report["rows_accepted"],
            "rows_rejected": report["rows_rejected"]})
    db.commit()
    db.refresh(batch)
    return {"batch": _batch_dict(batch), "report": report, "can_commit": len(accepted) > 0}


@router.post("/{batch_id}/commit")
def commit(batch_id: int, body: CommitBody, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    batch = _get_batch(db, batch_id, lock=True)
    if batch.status != "validated":
        raise HTTPException(409, "Only a validated batch can be imported. Validate it first.")
    if not body.confirm_permission:
        raise HTTPException(
            400,
            "Confirm that the hospital gave written permission and that patient and staff "
            "identifying details were removed (confirm_permission = true).",
        )
    try:
        state = importer.load_state(batch.id)
        csv_path = importer.paths(batch.id)[0]
        if importer.sha256_of(csv_path) != state["sha256"]:
            raise ImportProblem("The staged file changed after upload. Cancel this batch and upload again.", 409)
        accepted, report = importer.validate_file(
            db, batch.data_type, csv_path, state["delimiter"], state["columns"], state["mapping"]
        )
    except ImportProblem as exc:
        raise _http(exc)

    if not accepted:
        raise HTTPException(400, "Nothing to import: no row passed validation.")
    if len(accepted) != body.expected_rows_accepted:
        raise HTTPException(
            409,
            f"The file now has {len(accepted)} acceptable rows, not {body.expected_rows_accepted}. "
            "The data may have changed since you validated. Validate again.",
        )
    if report["rows_rejected"] and not body.accept_rejected_rows:
        raise HTTPException(
            409,
            f"{report['rows_rejected']} rows were rejected. Fix the file, or set accept_rejected_rows "
            "to true to import only the accepted rows.",
        )

    try:
        n = importer.insert_rows(db, batch.data_type, accepted, batch.id)
        batch.status = "imported"
        batch.rows_received = report["rows_received"]
        batch.rows_accepted = n
        batch.rows_rejected = report["rows_rejected"]
        _audit(db, admin, "import_committed", batch.id,
               {"data_type": batch.data_type, "rows_accepted": n, "rows_rejected": report["rows_rejected"],
                "permission_confirmed": True})
        db.commit()
    except Exception:
        log.exception("Import commit failed for batch %s", batch_id)
        db.rollback()
        failed = db.get(ImportBatch, batch_id)
        failed.status = "failed"
        failed.note = ((failed.note or "") + " | commit failed, nothing stored").strip(" |")
        _audit(db, admin, "import_failed", batch_id)
        db.commit()
        importer.delete_staged(batch_id)
        raise HTTPException(500, "The import failed and nothing was stored. See the server log for details.")

    importer.delete_staged(batch_id)
    db.refresh(batch)
    return {"batch": _batch_dict(batch), "rows_imported": n, "note": "Imported data is stored but not scored by the model yet."}


@router.post("/{batch_id}/rollback")
def rollback(batch_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    batch = _get_batch(db, batch_id, lock=True)
    if batch.status != "imported":
        raise HTTPException(409, f"Only an imported batch can be rolled back (this one is '{batch.status}').")
    try:
        n = importer.rollback_rows(db, batch)
    except ImportProblem as exc:
        raise _http(exc)
    batch.status = "rolled_back"
    _audit(db, admin, "import_rolled_back", batch.id, {"data_type": batch.data_type, "rows_deleted": n})
    db.commit()
    db.refresh(batch)
    return {"batch": _batch_dict(batch), "rows_deleted": n}


@router.post("/{batch_id}/cancel")
def cancel(batch_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    batch = _get_batch(db, batch_id, lock=True)
    if batch.status not in ("pending", "validated"):
        raise HTTPException(409, f"Only a pending or validated batch can be cancelled (this one is '{batch.status}').")
    batch.status = "failed"
    batch.note = ((batch.note or "") + " | cancelled by administrator").strip(" |")
    _audit(db, admin, "import_cancelled", batch.id)
    db.commit()
    importer.delete_staged(batch.id)
    db.refresh(batch)
    return {"batch": _batch_dict(batch)}


@router.get("/{batch_id}")
def get_batch(batch_id: int, db: Session = Depends(get_db)):
    batch = _get_batch(db, batch_id)
    username = db.scalar(select(User.username).where(User.id == batch.created_by)) if batch.created_by else None
    return _batch_dict(batch, username)
