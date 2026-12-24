import pytest

from app import create_app
from config import TestingConfig
from extensions import db
from models import BloodBank, User
from routes.auth import clear_rate_limit_state
from seed import DEMO_CREDENTIALS, seed_database


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        seed_database()
        clear_rate_limit_state()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email, password):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def test_donor_registration_and_duplicate_prevention(client, app):
    res = client.post(
        "/register",
        data={
            "role": "donor",
            "full_name": "Test Donor",
            "email": "newdonor@example.com",
            "blood_group": "O+",
            "locality": "Kothrud",
            "city": "Pune",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "notification_consent": "on",
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert "/donor/dashboard" in res.headers["Location"]

    client.post("/logout")

    dup = client.post(
        "/register",
        data={
            "role": "donor",
            "full_name": "Dup Donor",
            "email": "newdonor@example.com",
            "blood_group": "O+",
            "locality": "Kothrud",
            "city": "Pune",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert dup.status_code == 400
    assert b"already exists" in dup.data


def test_admin_public_registration_blocked(client):
    res = client.post(
        "/register",
        data={
            "role": "admin",
            "full_name": "Sneaky Admin",
            "email": "sneaky@example.com",
            "locality": "Kothrud",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert res.status_code == 400
    assert b"cannot be registered publicly" in res.data


def test_invalid_login_and_role_protection(client):
    bad = login(client, "donor@example.com", "WrongPassword")
    assert bad.status_code == 401
    assert b"Invalid email address or password" in bad.data

    # Unauthorized redirect when logged out
    assert client.get("/admin/dashboard").status_code == 302

    # Donor cannot access admin or blood bank portals
    email, pw = DEMO_CREDENTIALS["donor"]
    assert login(client, email, pw).status_code == 302
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/blood-bank/dashboard").status_code == 403
    assert client.get("/hospital/dashboard").status_code == 403


def test_institutional_approval_flow(client, app):
    # Pending blood bank cannot sign in before admin approval
    res = login(client, "pimpri.bank@example.com", DEMO_CREDENTIALS["blood_bank"][1])
    assert res.status_code == 403
    assert b"pending administrator approval" in res.data

    # Admin approves pending blood bank
    admin_email, admin_pw = DEMO_CREDENTIALS["admin"]
    assert login(client, admin_email, admin_pw).status_code == 302

    with app.app_context():
        bank = BloodBank.query.filter_by(registration_reference="DEMO-BB-PNQ-005").first()
        bank_id = bank.id

    approve_res = client.post(
        "/admin/institutions",
        data={"inst_type": "blood_bank", "inst_id": bank_id, "action": "approve"},
        follow_redirects=True,
    )
    assert approve_res.status_code == 200
    client.post("/logout")

    # Now the approved bank can log in!
    clear_rate_limit_state()
    ok = login(client, "pimpri.bank@example.com", DEMO_CREDENTIALS["blood_bank"][1])
    assert ok.status_code == 302
    assert "/blood-bank/dashboard" in ok.headers["Location"]


def test_login_rate_limiting(client):
    for _ in range(5):
        r = login(client, "donor@example.com", "WrongPass!")
        assert r.status_code == 401
    locked = login(client, "donor@example.com", "WrongPass!")
    assert locked.status_code == 429
    assert b"Too many failed login attempts" in locked.data
