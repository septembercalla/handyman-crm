# ruff: noqa: F811
import uuid
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import Lead, LeadActivity, LeadAttachment, Task, TaskMedia
from app.services import lead_media
from app.services import storage as storage_module
from app.services.storage import StorageError
from tests.test_lead_attachments import JPG, photos, upload  # noqa: F401
from tests.test_operations import BOOKING


@pytest.fixture
def transfer(photos, monkeypatch):
    client, storage, lead_id, path = photos
    monkeypatch.setattr(settings, "JOB_MEDIA_ENABLED", True)
    monkeypatch.setattr(lead_media, "get_private_storage", lambda: storage)
    monkeypatch.setattr(storage_module, "get_private_storage", lambda: storage)
    return photos


def test_booking_copies_photos_once_and_delete_lead_keeps_job(transfer, db):
    client, storage, lead_id, path = transfer
    upload(client, path)
    response = client.post(f"/api/v1/leads/{lead_id}/book", json=BOOKING)
    assert response.status_code == 200, response.text
    job_id = response.json()["converted_task_id"]
    job = f"/api/v1/tasks/{job_id}"
    media = client.get(job + "/media").json()
    assert len(media) == 1
    assert len(storage.objects) == 2
    assert client.get(job + f"/media/{media[0]['id']}/content").content == JPG
    assert client.post(f"/api/v1/leads/{lead_id}/book", json=BOOKING).status_code == 200
    assert len(client.get(job + "/media").json()) == 1
    assert client.delete(f"/api/v1/leads/{lead_id}").status_code == 204
    assert db.get(Lead, uuid.UUID(lead_id)) is None
    assert db.scalar(select(func.count()).select_from(LeadActivity)) == 0
    assert db.scalar(select(func.count()).select_from(LeadAttachment)) == 0
    assert client.get(job).status_code == 200
    assert client.get(job + f"/media/{media[0]['id']}/content").content == JPG
    assert client.delete(job).status_code == 204
    assert storage.objects == {}


def test_photo_copy_failure_rolls_back_booking(transfer, db):
    client, storage, lead_id, path = transfer
    upload(client, path)
    storage.put_error = StorageError("Synthetic failure")
    count = db.scalar(select(func.count()).select_from(Task))
    response = client.post(f"/api/v1/leads/{lead_id}/book", json=BOOKING)
    assert response.status_code == 503, response.text
    assert db.scalar(select(func.count()).select_from(Task)) == count
    assert client.get(f"/api/v1/leads/{lead_id}").json()["converted_task_id"] is None
    assert len(storage.objects) == 1
    assert db.scalars(select(TaskMedia)).all() == []


def test_deleting_lead_handles_storage_failure_and_retry(transfer, db):
    client, storage, lead_id, path = transfer
    upload(client, path)
    storage.delete_error = StorageError("Synthetic unavailable storage")
    assert client.delete(f"/api/v1/leads/{lead_id}").status_code == 503
    assert db.get(Lead, uuid.UUID(lead_id)) is not None
    storage.delete_error = None
    assert client.delete(f"/api/v1/leads/{lead_id}").status_code == 204
    assert storage.objects == {}


def test_booking_database_failure_cleans_new_copies(transfer, db, monkeypatch):
    client, storage, lead_id, path = transfer
    upload(client, path)
    original_keys = set(storage.objects)
    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", Mock(side_effect=RuntimeError("Synthetic DB failure")))
        with pytest.raises(RuntimeError):
            client.post(f"/api/v1/leads/{lead_id}/book", json=BOOKING)
    assert set(storage.objects) == original_keys
    assert client.get(f"/api/v1/leads/{lead_id}").json()["converted_task_id"] is None


def test_editing_job_keeps_assignment_percent_and_materials_payer(transfer, db, monkeypatch):
    from decimal import Decimal

    from app.models import Handyman
    from tests.conftest import login

    monkeypatch.setattr("app.routers.tasks.refresh_coordinates", lambda task: None)
    client, _, _, _ = transfer
    worker = Handyman(full_name="Synthetic worker", default_payout_percent=Decimal("65"))
    db.add(worker)
    db.commit()
    login(client, "dispatcher@handyman.crm", "admin-password")
    created = client.post(
        "/api/v1/tasks",
        json={
            "title": "Synthetic edit",
            "customer": {"full_name": "Synthetic customer"},
            "handyman_id": str(worker.id),
            "labor_price": "600.00",
            "materials_cost": "0.00",
            "materials_paid_by": "customer",
        },
    )
    assert created.status_code == 201, created.text
    original = created.json()
    changed = client.patch(
        f"/api/v1/tasks/{original['id']}", json={"title": "Synthetic title changed"}
    )
    assert changed.status_code == 200, changed.text
    saved = changed.json()
    assert saved["handyman_id"] == str(worker.id)
    assert saved["handyman_payout_percent"] == "65.00"
    assert saved["materials_paid_by"] == "customer"
    assert saved["status"] == "assigned"
