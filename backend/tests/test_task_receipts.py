# ruff: noqa: F811
"""Synthetic receipts: private in-memory storage, no deployed DB or customer photos."""

from io import BytesIO

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Task, TaskReceipt
from app.routers import task_receipts
from tests.conftest import login
from tests.test_mobile import headers, mobile_data, session, task_fixture  # noqa: F401

PHOTO = b"\xff\xd8\xff" + b"synthetic-receipt-photo"


class MemoryStorage:
    def __init__(self):
        self.files = {}
        self.fail = False

    def put(self, key, source):
        if self.fail:
            raise OSError("Synthetic upload failure")
        self.files[key] = source.read()

    def open(self, key):
        return BytesIO(self.files[key])

    def delete(self, key):
        self.files.pop(key, None)


@pytest.fixture
def receipt_data(client, db, mobile_data, monkeypatch):
    TaskReceipt.__table__.create(db.get_bind(), checkfirst=True)
    monkeypatch.setattr(settings, "MATERIAL_RECEIPTS_ENABLED", True)
    storage = MemoryStorage()
    monkeypatch.setattr(task_receipts, "_storage", lambda: storage)
    dispatch, task = task_fixture(client, mobile_data)
    assigned = client.post(
        f"/api/v1/mobile/tasks/{task['id']}/assign",
        headers=headers(dispatch),
        json={
            "handyman_id": str(mobile_data["handyman"].id),
            "expected_revision": task["revision"],
        },
    ).json()
    tech = session(client, "tech@example.com", "synthetic-password")
    return assigned, tech, dispatch, storage


def cost_data(task, decision="deferred"):
    return {
        "expected_revision": str(task["revision"]),
        "materials_cost": "125.25",
        "materials_paid_by": "handyman",
        "decision": decision,
    }


def test_defer_then_receipt_after_completion_visible_to_web(client, db, receipt_data, mobile_data):
    task, tech, _, storage = receipt_data
    path = f"/api/v1/mobile/tasks/{task['id']}"
    saved = client.post(path + "/costs-with-receipt", headers=headers(tech), data=cost_data(task))
    assert saved.status_code == 200, saved.text
    result = saved.json()
    assert result["receipts"]["status"] == "deferred"
    assert result["receipts"]["items"][0]["actor_name"] == "Synthetic Technician"
    assert result["task"]["materials_cost"] == "125.25"
    assert result["task"]["revision"] > task["revision"]
    assert storage.files == {}
    assert (
        client.post(
            path + "/costs-with-receipt", headers=headers(tech), data=cost_data(task)
        ).status_code
        == 409
    )
    current = client.post(
        path + "/status",
        headers=headers(tech),
        json={"status": "in_progress", "expected_revision": result["task"]["revision"]},
    ).json()
    done = client.post(
        path + "/status",
        headers=headers(tech),
        json={"status": "done", "expected_revision": current["revision"]},
    ).json()
    photo = client.post(
        path + "/receipts",
        headers=headers(tech),
        data={"expected_revision": str(done["revision"])},
        files={"file": ("receipt.jpg", PHOTO, "image/jpeg")},
    )
    assert photo.status_code == 200, photo.text
    assert photo.json()["task"]["status"] == "done"
    assert photo.json()["task"]["materials_cost"] == "125.25"
    assert photo.json()["receipts"]["status"] == "attached"
    assert len(photo.json()["receipts"]["items"]) == 2
    assert client.get(path + "/receipts", headers=headers(tech)).json()["status"] == "attached"
    receipt = photo.json()["receipts"]["items"][-1]
    content = f"/api/v1/tasks/{task['id']}/receipts/{receipt['id']}/content"
    assert client.get(content).status_code == 401
    login(client, mobile_data["admin"].email, "admin-password")
    listing = client.get(f"/api/v1/tasks/{task['id']}/receipts")
    assert listing.status_code == 200, listing.text
    assert listing.json()["items"][0]["decision"] == "deferred"
    response = client.get(content)
    assert response.content == PHOTO
    assert response.headers["cache-control"] == "private, no-store"
    assert "storage_key" not in str(listing.json())
    assert client.delete(f"/api/v1/tasks/{task['id']}").status_code == 409


def test_receipt_required_upload_atomic_and_cross_worker_blocked(client, db, receipt_data):
    task, tech, dispatch, storage = receipt_data
    path = f"/api/v1/mobile/tasks/{task['id']}/costs-with-receipt"
    data = cost_data(task, "not_required")
    assert client.post(path, headers=headers(tech), data=data).status_code == 422
    assert client.post(path, headers=headers(dispatch), data=cost_data(task)).status_code == 403
    other = session(client, "other@example.com", "synthetic-password")
    assert client.post(path, headers=headers(other), data=cost_data(task)).status_code == 404
    assert (
        client.get(
            f"/api/v1/mobile/tasks/{task['id']}/receipts", headers=headers(other)
        ).status_code
        == 404
    )
    data["decision"] = "attached"
    assert client.post(path, headers=headers(tech), data=data).status_code == 422
    invalid = client.post(
        path,
        headers=headers(tech),
        data=data,
        files={"file": ("receipt.jpg", b"bad", "image/jpeg")},
    )
    assert invalid.status_code == 415
    storage.fail = True
    failed = client.post(
        path, headers=headers(tech), data=data, files={"file": ("receipt.jpg", PHOTO, "image/jpeg")}
    )
    assert failed.status_code == 503
    row = db.get(Task, __import__("uuid").UUID(task["id"]))
    assert str(row.materials_cost) == "0.00"
    assert list(db.scalars(select(TaskReceipt))) == []
    storage.fail = False
    data.update(labor_price="4000.00", materials_cost="1000.00", reason="Total includes materials")
    response = client.post(
        path, headers=headers(tech), data=data, files={"file": ("receipt.jpg", PHOTO, "image/jpeg")}
    )
    assert response.status_code == 200, response.text
    assert response.json()["receipts"]["status"] == "attached"
    assert response.json()["task"]["labor_earnings"] == "2400.00"
    assert len(storage.files) == 1


def test_feature_disabled_does_not_query_unmigrated_table(client, monkeypatch):
    monkeypatch.setattr(settings, "MATERIAL_RECEIPTS_ENABLED", False)
    response = client.get("/api/v1/tasks/00000000-0000-0000-0000-000000000001/receipts")
    assert response.status_code == 503


def test_database_failure_cleans_private_object(client, db, receipt_data, monkeypatch):
    task, tech, _, storage = receipt_data
    path = f"/api/v1/mobile/tasks/{task['id']}/costs-with-receipt"

    def broken_commit():
        raise RuntimeError("Synthetic commit failure")

    with monkeypatch.context() as change:
        change.setattr(db, "commit", broken_commit)
        with pytest.raises(RuntimeError, match="Synthetic commit failure"):
            client.post(
                path,
                headers=headers(tech),
                data=cost_data(task, "attached"),
                files={"file": ("receipt.jpg", PHOTO, "image/jpeg")},
            )
    assert storage.files == {}
    assert list(db.scalars(select(TaskReceipt))) == []
