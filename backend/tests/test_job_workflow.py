# ruff: noqa: F811
from app.config import settings
from app.models import Handyman, TaskMedia
from app.routers import task_media
from tests.conftest import login
from tests.test_mobile import headers, mobile_data, session, task_fixture  # noqa: F401
from tests.test_task_receipts import MemoryStorage


def test_one_off_customer_and_save(client, mobile_data):
    login(client, "worker@example.com", "worker-password")
    response = client.post(
        "/api/v1/tasks",
        json={
            "title": "Synthetic one-off",
            "customer": {"full_name": "Synthetic transient", "phone": "5550101"},
        },
    )
    assert response.status_code == 201, response.text
    customer = response.json()["customer"]
    assert customer["is_saved"] is False
    listing = client.get("/api/v1/customers").json()
    assert customer["id"] not in str(listing)
    assert client.post(f"/api/v1/customers/{customer['id']}/save").status_code == 200
    assert customer["id"] in str(client.get("/api/v1/customers").json())


def test_web_account_requires_admin(client, db, mobile_data):
    path = f"/api/v1/handymen/{mobile_data['other'].id}/account"
    login(client, "worker@example.com", "worker-password")
    assert (
        client.post(
            path, json={"email": "new@example.com", "password": "synthetic-password"}
        ).status_code
        == 403
    )
    login(client, "dispatcher@handyman.crm", "admin-password")
    # Existing technician cannot receive a duplicate login.
    assert (
        client.post(
            path, json={"email": "new@example.com", "password": "synthetic-password"}
        ).status_code
        == 409
    )
    assert client.get(path).json()["has_account"] is True
    worker = Handyman(full_name="Synthetic new worker")
    db.add(worker)
    db.commit()
    new_path = f"/api/v1/handymen/{worker.id}/account"
    created = client.post(
        new_path, json={"email": "new@example.com", "password": "synthetic-password"}
    )
    assert created.status_code == 201, created.text
    tokens = session(client, "new@example.com", "synthetic-password")
    assert tokens["user"]["handyman_id"] == str(worker.id)


def test_private_video_ranges_and_assignment(client, db, mobile_data, monkeypatch):
    TaskMedia.__table__.create(db.get_bind(), checkfirst=True)
    monkeypatch.setattr(settings, "JOB_MEDIA_ENABLED", True)
    storage = MemoryStorage()
    monkeypatch.setattr(task_media, "_storage", lambda: storage)
    dispatch, task = task_fixture(client, mobile_data)
    tech = session(client, "tech@example.com", "synthetic-password")
    client.post(
        f"/api/v1/mobile/tasks/{task['id']}/assign",
        headers=headers(dispatch),
        json={
            "handyman_id": str(mobile_data["handyman"].id),
            "expected_revision": task["revision"],
        },
    )
    login(client, "worker@example.com", "worker-password")
    video = b"\x00\x00\x00\x18ftypisom" + b"synthetic-video-data"
    path = f"/api/v1/tasks/{task['id']}/media"
    result = client.post(path, files={"file": ("synthetic.mp4", video, "video/mp4")})
    assert result.status_code == 201, result.text
    item = result.json()
    mobile = f"/api/v1/mobile/tasks/{task['id']}/media"
    assert client.get(mobile, headers=headers(tech)).json()[0]["id"] == item["id"]
    content = client.get(
        mobile + f"/{item['id']}/content", headers={**headers(tech), "Range": "bytes=4-7"}
    )
    assert content.status_code == 206, content.text
    assert content.content == b"ftyp"
    assert "private" in content.headers["cache-control"]
    other = session(client, "other@example.com", "synthetic-password")
    assert client.get(mobile, headers=headers(other)).status_code == 404
    assert (
        client.post(path, files={"file": ("fake.mp4", b"invalid", "video/mp4")}).status_code == 415
    )
    assert len(storage.files) == 1
