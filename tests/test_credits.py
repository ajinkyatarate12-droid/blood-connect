from datetime import date

import pytest

from app import create_app
from config import TestingConfig
from extensions import db
from models import BloodBank, BloodInventory, CreditTransaction, Donation, DonorProfile, User
from seed import seed_database
from services.credit_service import (
    issue_credits_for_verified_donation,
    verify_donation_and_issue_credits,
)


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        seed_database()
        yield app
        db.session.remove()
        db.drop_all()


def test_verify_donation_issues_credits_once_and_does_not_add_inventory(app):
    with app.app_context():
        donor = DonorProfile.query.first()
        bank = BloodBank.query.first()
        actor = User.query.filter_by(email="bloodbank@example.com").first()

        credits_before = donor.total_credits
        inv_total_before = (
            db.session.query(db.func.coalesce(db.func.sum(BloodInventory.available_units), 0))
            .filter_by(blood_bank_id=bank.id)
            .scalar()
        )

        donation = Donation(
            donor_id=donor.id,
            blood_bank_id=bank.id,
            donation_reference="DON-TEST-LC-999",
            donation_date=date.today(),
            verification_status="pending",
        )
        db.session.add(donation)
        db.session.commit()

        # First verification succeeds and issues 100 LifeCredits
        ok, msg, tx = verify_donation_and_issue_credits(donation, actor.id)
        assert ok is True
        assert tx is not None
        assert tx.credits == 100
        assert donor.total_credits == credits_before + 100

        # Inventory MUST remain unchanged (donation verification != inventory addition!)
        inv_total_after = (
            db.session.query(db.func.coalesce(db.func.sum(BloodInventory.available_units), 0))
            .filter_by(blood_bank_id=bank.id)
            .scalar()
        )
        assert inv_total_after == inv_total_before

        # Attempting to verify or issue credits again MUST NOT duplicate
        ok2, _, _ = verify_donation_and_issue_credits(donation, actor.id)
        assert ok2 is False
        tx_dup, dup_msg = issue_credits_for_verified_donation(donation, actor.id)
        assert tx_dup.id == tx.id
        assert "already been issued" in dup_msg.lower()
        assert CreditTransaction.query.filter_by(donation_id=donation.id).count() == 1
        assert donor.total_credits == credits_before + 100


def test_seed_is_repeatable_without_duplicates(app):
    with app.app_context():
        users_before = User.query.count()
        credits_before = CreditTransaction.query.count()
        seed_database()
        assert User.query.count() == users_before
        assert CreditTransaction.query.count() == credits_before
