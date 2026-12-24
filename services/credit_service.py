import uuid

from sqlalchemy.exc import IntegrityError

from config import Config
from extensions import db
from models import CreditTransaction, Donation, DonorProfile, utcnow
from services.notification_service import create_notification, log_audit


def generate_certificate_code(donation_reference: str) -> str:
    suffix = uuid.uuid4().hex[:6].upper()
    clean_ref = "".join(ch for ch in donation_reference if ch.isalnum())[-8:].upper()
    return f"CERT-LC-{clean_ref}-{suffix}"


def issue_credits_for_verified_donation(
    donation: Donation,
    actor_user_id: int,
    credits: int = None,
) -> tuple[CreditTransaction | None, str]:
    """
    Issue non-monetary LifeCredits once for an independently verified donation.

    Uses a database UNIQUE constraint on `donation_id` and transaction rollback
    to guarantee duplicate credit issuance is strictly prevented.
    """
    if credits is None:
        credits = Config.LIFE_CREDITS_PER_DONATION

    if donation.verification_status != "verified":
        return None, "LifeCredits can only be issued for verified donations."

    existing = CreditTransaction.query.filter_by(donation_id=donation.id).first()
    if existing:
        return existing, "LifeCredits have already been issued for this donation."

    donor: DonorProfile = donation.donor
    if not donor:
        return None, "Donor profile not found for this donation."

    bank_name = donation.blood_bank.institution_name if donation.blood_bank else "Partner Blood Bank"
    tx = CreditTransaction(
        donor_id=donor.id,
        donation_id=donation.id,
        credits=credits,
        description=f"Appreciation credits for verified donation {donation.donation_reference} at {bank_name}",
        certificate_code=generate_certificate_code(donation.donation_reference),
        created_at=utcnow(),
    )

    try:
        db.session.add(tx)
        db.session.flush()

        create_notification(
            user_id=donor.user_id,
            title="LifeCredits Issued!",
            message=(
                f"Thank you for your verified donation ({donation.donation_reference}) at {bank_name}. "
                f"{credits} non-monetary LifeCredits have been added to your recognition wallet, "
                f"and your appreciation certificate is ready."
            ),
            category="credit",
            link="/donor/lifecredits",
        )
        log_audit(
            user_id=actor_user_id,
            action="LIFECREDITS_ISSUED",
            entity_type="credit_transaction",
            entity_id=tx.id,
            details=f"Issued {credits} LifeCredits for donation {donation.donation_reference} (donor_id={donor.id}).",
        )
        db.session.commit()
        return tx, f"{credits} LifeCredits issued successfully."
    except IntegrityError:
        db.session.rollback()
        existing = CreditTransaction.query.filter_by(donation_id=donation.id).first()
        return existing, "Duplicate credit issuance prevented by database constraint."


def verify_donation_and_issue_credits(
    donation: Donation,
    actor_user_id: int,
    notes: str = None,
) -> tuple[bool, str, CreditTransaction | None]:
    """
    Atomically verify a completed donation and issue LifeCredits exactly once.

    NOTE: Per safety policy, verifying a donation NEVER automatically adds stock
    to BloodInventory. Inventory additions remain a separate blood bank action
    after required laboratory testing and professional approval.
    """
    if donation.verification_status == "verified":
        existing_tx = CreditTransaction.query.filter_by(donation_id=donation.id).first()
        return False, "This donation is already verified.", existing_tx

    donation.verification_status = "verified"
    donation.verified_at = utcnow()
    if notes:
        donation.notes = notes[:255]

    donor = donation.donor
    bank_name = donation.blood_bank.institution_name if donation.blood_bank else "Partner Blood Bank"

    try:
        db.session.flush()

        create_notification(
            user_id=donor.user_id,
            title="Donation Verified",
            message=(
                f"Your completed donation {donation.donation_reference} on "
                f"{donation.donation_date.strftime('%d %b %Y')} has been verified by {bank_name}."
            ),
            category="donation",
            link="/donor/donations",
        )
        log_audit(
            user_id=actor_user_id,
            action="DONATION_VERIFIED",
            entity_type="donation",
            entity_id=donation.id,
            details=f"Verified donation {donation.donation_reference} (separate from inventory).",
        )

        # Ensure credit transaction created inside the same atomic transaction
        existing_tx = CreditTransaction.query.filter_by(donation_id=donation.id).first()
        tx = existing_tx
        if not existing_tx:
            tx = CreditTransaction(
                donor_id=donor.id,
                donation_id=donation.id,
                credits=Config.LIFE_CREDITS_PER_DONATION,
                description=(
                    f"Appreciation credits for verified donation "
                    f"{donation.donation_reference} at {bank_name}"
                ),
                certificate_code=generate_certificate_code(donation.donation_reference),
                created_at=utcnow(),
            )
            db.session.add(tx)
            db.session.flush()

            create_notification(
                user_id=donor.user_id,
                title="100 LifeCredits Awarded",
                message=(
                    f"{Config.LIFE_CREDITS_PER_DONATION} non-monetary LifeCredits have been added "
                    f"for donation {donation.donation_reference}. View your digital certificate anytime."
                ),
                category="credit",
                link="/donor/lifecredits",
            )
            log_audit(
                user_id=actor_user_id,
                action="LIFECREDITS_ISSUED",
                entity_type="credit_transaction",
                entity_id=tx.id,
                details=f"Issued {tx.credits} LifeCredits for {donation.donation_reference}.",
            )

        db.session.commit()
        return True, "Donation verified and 100 LifeCredits issued.", tx
    except IntegrityError:
        db.session.rollback()
        return False, "Could not verify donation due to a duplicate transaction constraint.", None
    except Exception as exc:
        db.session.rollback()
        return False, f"Verification failed: {exc}", None
