from datetime import date, timedelta

import pytest

from app import create_app
from config import TestingConfig
from extensions import db
from models import BloodBank, BloodInventory, User
from seed import seed_database
from services.inventory_service import add_inventory_record, update_inventory_stock


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        seed_database()
        yield app
        db.session.remove()
        db.drop_all()


def test_add_inventory_and_negative_stock_prevented(app):
    with app.app_context():
        bank = BloodBank.query.filter_by(registration_reference="DEMO-BB-PNQ-001").first()
        actor = User.query.filter_by(email="bloodbank@example.com").first()

        # Negative units rejected
        item, msg = add_inventory_record(
            blood_bank_id=bank.id,
            blood_group="O+",
            component_type="Whole Blood",
            available_units=-3,
            collection_date=date.today(),
            expiry_date=date.today() + timedelta(days=20),
            actor_user_id=actor.id,
        )
        assert item is None
        assert "negative" in msg.lower()

        # Expiry before collection rejected
        item2, msg2 = add_inventory_record(
            blood_bank_id=bank.id,
            blood_group="O+",
            component_type="Whole Blood",
            available_units=5,
            collection_date=date.today(),
            expiry_date=date.today() - timedelta(days=1),
            actor_user_id=actor.id,
        )
        assert item2 is None
        assert "earlier" in msg2.lower()

        # Valid addition
        item3, _ = add_inventory_record(
            blood_bank_id=bank.id,
            blood_group="B+",
            component_type="Whole Blood",
            available_units=7,
            collection_date=date.today(),
            expiry_date=date.today() + timedelta(days=25),
            actor_user_id=actor.id,
        )
        assert item3 is not None
        assert item3.available_units == 7
        assert item3.status == "available"

        # Negative stock update rejected
        ok, err = update_inventory_stock(item3, -1, actor.id)
        assert ok is False
        assert "negative" in err.lower()
        assert db.session.get(BloodInventory, item3.id).available_units == 7
