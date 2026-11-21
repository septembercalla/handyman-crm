"""Office job photos/video, privately streamed to the assigned technician."""

import re
import uuid
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.config import settings
from app.core.deps import CurrentUser, DbSession
from app.models import TaskMedia
from app.routers.lead_attachments import _cleanup, _storage, _validate
from app.routers.mobile import Principal, authorized_task
from app.services.storage import StorageError
from app.services.tasks import get_task_or_404


def enabled():
    if not settings.JOB_MEDIA_ENABLED:
        raise HTTPException(503, "Job media is not enabled yet")


router = APIRouter(tags=["job media"], dependencies=[Depends(enabled)])
VIDEO_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
MAX_VIDEO = 50 * 1024 * 1024


def validate(file):
    name = PurePosixPath((file.filename or "").replace("\\", "/")).name
    extension = PurePosixPath(name).suffix.lower()
    if extension not in VIDEO_TYPES:
        return _validate(file)
    name = "".join(c for c in name if 32 <= ord(c) != 127)
    if len(name) > 255 or file.content_type != VIDEO_TYPES[extension]:
        raise HTTPException(415, "Use MP4, MOV or WEBM videos")
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    if not 0 < size <= MAX_VIDEO:
        raise HTTPException(413, "Video must be nonempty and 50 MB or smaller")
    head = file.file.read(16)
    file.file.seek(0)
    valid = head.startswith(b"\x1a\x45\xdf\xa3") if extension == ".webm" else head[4:8] == b"ftyp"
    if not valid:
        raise HTTPException(415, "Video contents do not match the file format")
    return name, extension, VIDEO_TYPES[extension], size


def output(row):
    return {
        "id": str(row.id),
        "file_name": row.file_name,
        "mime_type": row.mime_type,
        "size_bytes": row.size_bytes,
        "uploaded_at": row.uploaded_at,
        "uploaded_by_name": row.uploaded_by_name,
    }


def listing(db, task_id):
    return [
        output(row)
        for row in db.scalars(
            select(TaskMedia)
            .where(TaskMedia.task_id == task_id)
            .order_by(TaskMedia.uploaded_at, TaskMedia.id)
        ).all()
    ]


@router.get("/tasks/{task_id}/media")
def web_list(task_id: uuid.UUID, db: DbSession, _: CurrentUser):
    get_task_or_404(db, task_id)
    return listing(db, task_id)


@router.get("/mobile/tasks/{task_id}/media")
def mobile_list(task_id: uuid.UUID, db: DbSession, principal: Principal):
    authorized_task(db, task_id, principal[0])
    return listing(db, task_id)


@router.post("/tasks/{task_id}/media", status_code=201)
def upload(
    task_id: uuid.UUID, db: DbSession, user: CurrentUser, file: Annotated[UploadFile, File()]
):
    task = get_task_or_404(db, task_id)
    count = db.scalar(
        select(func.count()).select_from(TaskMedia).where(TaskMedia.task_id == task_id)
    )
    if count >= 50:
        raise HTTPException(409, "A job can have up to 50 media files")
    name, extension, mime, size = validate(file)
    storage = _storage()
    key = f"job-media/{task_id}/{uuid.uuid4()}{extension}"
    try:
        storage.put(key, file.file)
    except (StorageError, OSError) as exc:
        _cleanup(storage, key)
        raise HTTPException(503, "Could not upload job media") from exc
    try:
        now = datetime.now(UTC)
        row = TaskMedia(
            task_id=task_id,
            file_name=name,
            storage_key=key,
            mime_type=mime,
            size_bytes=size,
            uploaded_at=now,
            uploaded_by_name=user.full_name,
        )
        db.add(row)
        task.updated_at = now
        db.flush()
        result = output(row)
        db.commit()
        return result
    except Exception:
        db.rollback()
        _cleanup(storage, key)
        raise


def content(db, task_id, media_id, request):
    row = db.scalar(select(TaskMedia).where(TaskMedia.task_id == task_id, TaskMedia.id == media_id))
    if row is None:
        raise HTTPException(404, "Job media not found")
    start, end = 0, row.size_bytes - 1
    value = request.headers.get("range")
    if value:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", value)
        if match and any(match.groups()):
            left, right = match.groups()
            if left:
                start = int(left)
                end = min(int(right), end) if right else end
            else:
                start = max(0, row.size_bytes - int(right))
        else:
            start = row.size_bytes
        if start > end or start >= row.size_bytes:
            raise HTTPException(
                416, "Invalid byte range", headers={"Content-Range": f"bytes */{row.size_bytes}"}
            )
    try:
        source = _storage().open(row.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Stored media not found") from exc

    def stream():
        try:
            if start:
                try:
                    source.seek(start)
                except (AttributeError, OSError):
                    skip = start
                    while skip:
                        part = source.read(min(skip, 1024 * 1024))
                        if not part:
                            return
                        skip -= len(part)
            remaining = end - start + 1
            while remaining:
                data = source.read(min(remaining, 1024 * 1024))
                if not data:
                    break
                remaining -= len(data)
                yield data
        finally:
            source.close()

    headers = {
        "Content-Length": str(end - start + 1),
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline; filename*=UTF-8''" + quote(row.file_name, safe=""),
    }
    if value:
        headers["Content-Range"] = f"bytes {start}-{end}/{row.size_bytes}"
    return StreamingResponse(
        stream(), status_code=206 if value else 200, media_type=row.mime_type, headers=headers
    )


@router.get("/tasks/{task_id}/media/{media_id}/content")
def web_content(
    task_id: uuid.UUID, media_id: uuid.UUID, request: Request, db: DbSession, _: CurrentUser
):
    get_task_or_404(db, task_id)
    return content(db, task_id, media_id, request)


@router.get("/mobile/tasks/{task_id}/media/{media_id}/content")
def mobile_content(
    task_id: uuid.UUID, media_id: uuid.UUID, request: Request, db: DbSession, principal: Principal
):
    authorized_task(db, task_id, principal[0])
    return content(db, task_id, media_id, request)
