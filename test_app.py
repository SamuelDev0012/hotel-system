import pytest
from app import create_app
from models import db, User, RoomType, Room


@pytest.fixture()
def app():
    application = create_app()
    application.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SECRET_KEY="test-secret",
    )
    with application.app_context():
        db.drop_all()
        db.create_all()

        # Seed users
        mgr = User(username="admin", full_name="Administrator", role="manager")
        mgr.set_password("admin123")
        desk = User(username="desk", full_name="Front Desk", role="front_desk")
        desk.set_password("desk123")

        # Seed one room type and one room
        std = RoomType(name="Standard", description="Cozy room", base_price=100.0, capacity=2)
        db.session.add_all([mgr, desk, std])
        db.session.commit()

        r1 = Room(room_number="101", floor=1, status="available", room_type_id=std.id)
        db.session.add(r1)
        db.session.commit()

    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


# ---------------- 1. AUTH & SESSION TESTS ----------------

def test_unauthenticated_api_returns_401(client):
    res = client.get("/api/rooms")
    assert res.status_code == 401
    assert res.get_json()["error"] == "Login required"


def test_login_wrong_password_returns_401(client):
    res = login(client, "admin", "wrongpass")
    assert res.status_code == 401


def test_login_and_me_and_logout(client):
    res = login(client, "admin", "admin123")
    assert res.status_code == 200
    assert res.get_json()["role"] == "manager"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["username"] == "admin"

    out = client.post("/api/auth/logout")
    assert out.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


# ---------------- 2. ROLE PERMISSION TESTS ----------------

def test_front_desk_cannot_create_update_or_delete_room_type(client):
    login(client, "desk", "desk123")

    create_res = client.post("/api/room-types", json={"name": "Suite", "base_price": 300, "capacity": 4})
    assert create_res.status_code == 403

    update_res = client.put("/api/room-types/1", json={"name": "Updated"})
    assert update_res.status_code == 403

    del_res = client.delete("/api/room-types/1")
    assert del_res.status_code == 403


def test_manager_can_create_update_and_delete_room_type(client):
    login(client, "admin", "admin123")

    create_res = client.post("/api/room-types", json={"name": "Suite", "base_price": 300, "capacity": 4})
    assert create_res.status_code == 201
    rt_id = create_res.get_json()["id"]

    update_res = client.put(f"/api/room-types/{rt_id}", json={"base_price": 350})
    assert update_res.status_code == 200

    del_res = client.delete(f"/api/room-types/{rt_id}")
    assert del_res.status_code == 200


def test_cannot_delete_room_type_in_use(client):
    login(client, "admin", "admin123")
    # Room 101 uses room_type_id=1
    res = client.delete("/api/room-types/1")
    assert res.status_code == 409


# ---------------- 3. ROOMS & AVAILABILITY TESTS ----------------

def test_front_desk_can_create_and_update_room(client):
    login(client, "desk", "desk123")
    res = client.post("/api/rooms", json={"room_number": "102", "floor": 1, "room_type_id": 1})
    assert res.status_code == 201
    room_id = res.get_json()["id"]

    upd = client.put(f"/api/rooms/{room_id}", json={"status": "cleaning"})
    assert upd.status_code == 200
    assert upd.get_json()["status"] == "cleaning"


def test_availability_prevents_overlapping_dates(client):
    login(client, "desk", "desk123")

    first = client.post("/api/availability", json={
        "room_id": 1,
        "start_date": "2026-12-10",
        "end_date": "2026-12-15",
        "status": "booked",
    })
    assert first.status_code == 201

    overlap = client.post("/api/availability", json={
        "room_id": 1,
        "start_date": "2026-12-12",
        "end_date": "2026-12-18",
        "status": "booked",
    })
    assert overlap.status_code == 409


def test_availability_rejects_start_after_end(client):
    login(client, "desk", "desk123")
    res = client.post("/api/availability", json={
        "room_id": 1,
        "start_date": "2026-12-20",
        "end_date": "2026-12-15",
    })
    assert res.status_code == 400


# ---------------- 4. GUEST TESTS ----------------

def test_guest_create_and_duplicate_email_blocked(client):
    login(client, "desk", "desk123")

    g1 = client.post("/api/guests", json={
        "first_name": "Ada",
        "last_name": "Okafor",
        "email": "ada@example.com",
    })
    assert g1.status_code == 201

    dup = client.post("/api/guests", json={
        "first_name": "Ada",
        "last_name": "Second",
        "email": "ada@example.com",
    })
    assert dup.status_code == 409
