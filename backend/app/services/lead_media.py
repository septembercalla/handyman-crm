"""Copy lead photos into independently owned job media, without changing the originals."""

import shutil
import tempfile
from contextlib import closing
from pathlib import PurePosixPath

from fastapi import HTTPException
from sqlalchemy import select

from app.config import settings
from app.models import LeadAttachment, TaskMedia
from app.services.storage import get_private_storage


def copy_lead_media(db, lead, task, user):
    photos = db.scalars(select(LeadAttachment).where(LeadAttachment.lead_id == lead.id)).all()
    if not photos:
        return None, []
    if not settings.JOB_MEDIA_ENABLED:
        raise HTTPException(
            503, "Job attachments must be enabled before booking a lead with photos"
        )
    try:
        storage = get_private_storage()
    except RuntimeError as exc:
        raise HTTPException(503, "Private photo storage is not configured") from exc
    created_keys = []
    try:
        for photo in photos:
            extension = PurePosixPath(photo.file_name).suffix.lower()
            key = f"job-media/{task.id}/lead-{photo.id}{extension}"
            if db.scalar(select(TaskMedia.id).where(TaskMedia.storage_key == key)):
                continue
            # Spool avoids buffering all photos or passing non-seekable R2 streams to S3.
            with (
                closing(storage.open(photo.storage_key)) as source,
                tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as temp,
            ):
                shutil.copyfileobj(source, temp, length=1024 * 1024)
                temp.seek(0)
                created_keys.append(key)
                storage.put(key, temp)
            db.add(
                TaskMedia(
                    task_id=task.id,
                    file_name=photo.file_name,
                    storage_key=key,
                    mime_type=photo.mime_type,
                    size_bytes=photo.size_bytes,
                    uploaded_at=photo.uploaded_at,
                    uploaded_by_name=photo.uploaded_by_name,
                )
            )
        db.flush()
        return storage, created_keys
    except Exception as exc:
        cleanup_copies(storage, created_keys)
        raise HTTPException(
            503, "Could not copy lead photos. The booking was not saved; please retry."
        ) from exc


def cleanup_copies(storage, keys):
    if storage:
        for key in keys:
            try:
                storage.delete(key)
            except Exception:
                pass
