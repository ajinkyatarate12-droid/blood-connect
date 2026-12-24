from datetime import date, timedelta

import pytest

from app import create_app
from config import TestingConfig
from extensions import db
from models import BloodBank, BloodInventory, BloodRequest, Hospital, Notification, User
from seed import seed_database
from services.inventory_service import (
    fulfill_request,
    release_reservation_for_request,
    reserve_inventory_for_request,
)
from services.matching_service import notify_ranked_donors_for_request, run_two_level_search


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        seed_database()
        yield app
        db.session.remove()
        db.drop_all()


def test_reserve_fulfill_and_cancel_release(app):
    with app.app_context():
        bank = BloodBank.query.filter_by(registration_reference="DEMO-BB-PNQ-001").first()
        hosp = Hospital.query.filter_by(registration_reference="DEMO-HSP-PNQ-001").first()
        actor = User.query.filter_by(email="bloodbank@example.com").first()

        inv = BloodInventory.query.filter_by(
            blood_bank_id=bank.id, blood_group="B+", component_type="Whole Blood"
        ).first()
        initial_avail = inv.available_units

        # 1. Request -> Reserve -> Fulfill
        req = BloodRequest(
            hospital_id=hosp.id,
            blood_bank_id=bank.id,
            request_reference="REQ-TEST-001",
            patient_reference="PT-TEST-001",
            blood_group="B+",
            component_type="Whole Blood",
            units_required=3,
            urgency="urgent",
            status="Approved",
            required_date=date.today() + timedelta(days=1),
            city="Pune",
            locality="Kothrud",
            level_used="level_1",
        )
        db.session.add(req)
        db.session.commit()

        ok, _ = reserve_inventory_for_request(req, bank.id, actor.id)
        assert ok is True
        db.session.refresh(inv)
        assert inv.available_units == initial_avail - 3
        assert inv.reserved_units == 3
        assert req.status == "Reserved"

        # Fulfill removes reserved units permanently
        ok_f, _ = fulfill_request(req, actor.id)
        assert ok_f is True
        db.session.refresh(inv)
        assert inv.available_units == initial_avail - 3
        assert inv.reserved_units == 0
        assert req.status == "Fulfilled"

        # 2. Request -> Reserve -> Cancel releases stock back
        req2 = BloodRequest(
            hospital_id=hosp.id,
            blood_bank_id=bank.id,
            request_reference="REQ-TEST-002",
            patient_reference="PT-TEST-002",
            blood_group="B+",
            component_type="Whole Blood",
            units_required=2,
            urgency="routine",
            status="Pending",
            required_date=date.today() + timedelta(days=2),
            city="Pune",
            locality="Kothrud",
            level_used="level_1",
        )
        db.session.add(req2)
        db.session.commit()

        assert reserve_inventory_for_request(req2, bank.id, actor.id)[0] is True
        db.session.refresh(inv)
        assert inv.available_units == initial_avail - 5
        assert inv.reserved_units == 2

        assert release_reservation_for_request(req2, actor.id, "Cancelled")[0] is True
        db.session.refresh(inv)
        assert inv.available_units == initial_avail - 3
        assert inv.reserved_units == 0
        assert req2.status == "Cancelled"


def test_two_level_search_and_donor_notifications(app):
    with app.app_context():
        # Level 1 sufficient for B+ Whole Blood
        res_l1 = run_two_level_search("B+", "Whole Blood", 2, city="Pune", locality="Kothrud")
        assert res_l1["level_1_sufficient"] is True
        assert res_l1["level_2_triggered"] is False
        assert res_l1["level_1_results"][0]["blood_bank_name"] == "Sahyadri Demo Blood Centre"

        # Level 2 triggered for AB- Platelets (0 available in inventory)
        res_l2 = run_two_level_search("AB-", "Platelets", 2, city="Pune", locality="Kothrud")
        assert res_l2["level_1_sufficient"] is False
        assert res_l2["level_2_triggered"] is True
        assert len(res_l2["level_2_results"]) >= 1
        # Verify privacy: no email or phone in donor results
        first = res_l2["level_2_results"][0]
        assert "email" not in first
        assert first["blood_group"] == "AB-"

        # Notify opted-in donors without duplication
        hosp = Hospital.query.first()
        actor = User.query.filter_by(email="hospital@example.com").first()
        req = BloodRequest(
            hospital_id=hosp.id,
            blood_bank_id=None,
            request_reference="REQ-L2-TEST-99",
            patient_reference="PT-L2-99",
            blood_group="AB-",
            component_type="Platelets",
            units_required=2,
            urgency="emergency",
            status="Pending",
            required_date=date.today(),
            city="Pune",
            locality="Kothrud",
            level_used="level_2",
        )
        db.session.add(req)
        db.session.commit()

        count1 = notify_ranked_donors_for_request(req, actor.id)
        count2 = notify_ranked_donors_for_request(req, actor.id)
        assert count1 >= 1
        assert count2 == 0  # duplicate notifications prevented
        assert Notification.query.filter(Notification.title.contains("REQ-L2-TEST-99")).count() == count1
