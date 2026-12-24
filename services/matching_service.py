from datetime import date, datetime, timezone

from extensions import db
from models import (
    BloodBank,
    BloodInventory,
    BloodRequest,
    DonorProfile,
    Notification,
    User,
)
from services.notification_service import create_notification, log_audit


def _days_since(dt: datetime | None) -> int:
    if not dt:
        return 999
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = now - dt
    return max(0, delta.days)


def search_blood_bank_inventory(
    blood_group: str,
    component_type: str = None,
    units_required: int = 1,
    city: str = None,
    locality: str = None,
) -> list[dict]:
    """
    Level 1: Smart Rule-Based Blood Bank Inventory Search.

    Only searches approved blood banks with active accounts and matches the exact
    requested blood group (never automatically substitutes blood groups or determines
    clinical transfusion compatibility).
    """
    query = (
        db.session.query(BloodInventory, BloodBank)
        .join(BloodBank, BloodInventory.blood_bank_id == BloodBank.id)
        .join(User, BloodBank.user_id == User.id)
        .filter(
            BloodBank.verification_status == "approved",
            User.account_status == "active",
            BloodInventory.blood_group == blood_group,
            BloodInventory.status != "unavailable",
            BloodInventory.available_units > 0,
            BloodInventory.expiry_date >= date.today(),
        )
    )
    if component_type:
        query = query.filter(BloodInventory.component_type == component_type)
    if city:
        query = query.filter(db.func.lower(BloodBank.city) == city.strip().lower())

    rows = query.all()
    results = []
    norm_loc = (locality or "").strip().lower()
    norm_city = (city or "").strip().lower()

    for inv, bank in rows:
        score = 0
        reasons = ["Exact blood group match"]

        sufficient = inv.available_units >= units_required
        if sufficient:
            score += 25
            reasons.append(f"Meets requested {units_required} unit(s)")
        else:
            reasons.append(f"Partial stock ({inv.available_units} of {units_required} units)")

        if norm_loc and bank.locality.lower() == norm_loc:
            score += 35
            reasons.append(f"Same locality ({bank.locality})")
        elif norm_city and bank.city.lower() == norm_city:
            score += 20
            reasons.append(f"Same city ({bank.city})")
        else:
            score += 10

        freshness_days = _days_since(inv.updated_at)
        if freshness_days <= 1:
            score += 20
            reasons.append("Updated within 24 hours")
        elif freshness_days <= 7:
            score += 14
            reasons.append(f"Updated {freshness_days}d ago")
        else:
            score += 6

        stock_bonus = min(20, inv.available_units * 2)
        score += stock_bonus

        results.append(
            {
                "inventory_id": inv.id,
                "inventory_code": inv.inventory_code,
                "blood_bank_id": bank.id,
                "blood_bank_name": bank.institution_name,
                "registration_reference": bank.registration_reference,
                "verification_status": bank.verification_status,
                "city": bank.city,
                "locality": bank.locality,
                "address": bank.institution_address,
                "latitude": bank.latitude,
                "longitude": bank.longitude,
                "blood_group": inv.blood_group,
                "component_type": inv.component_type,
                "available_units": inv.available_units,
                "reserved_units": inv.reserved_units,
                "expiry_date": inv.expiry_date,
                "status": inv.status,
                "updated_at": inv.updated_at,
                "sufficient": sufficient,
                "score": min(100, score),
                "reasons": reasons,
            }
        )

    results.sort(key=lambda r: (r["sufficient"], r["score"], r["available_units"]), reverse=True)
    return results


def rank_potential_donors(
    blood_group: str,
    city: str = None,
    locality: str = None,
    limit: int = 15,
) -> list[dict]:
    """
    Level 2: Explainable Smart Rule-Based Donor Ranking.

    IMPORTANT:
    - Not artificial intelligence and NOT clinical compatibility matching.
    - Never substitutes blood groups automatically.
    - Only returns donors who have explicitly opted into notifications and set
      availability to 'available'.
    - Privacy-safe output: does NOT expose email, phone, or exact residential address.
    """
    query = (
        db.session.query(DonorProfile, User)
        .join(User, DonorProfile.user_id == User.id)
        .filter(
            User.account_status == "active",
            DonorProfile.blood_group == blood_group,
            DonorProfile.notification_consent.is_(True),
            DonorProfile.availability_status == "available",
        )
    )
    if city:
        query = query.filter(db.func.lower(DonorProfile.city) == city.strip().lower())

    rows = query.all()
    norm_loc = (locality or "").strip().lower()
    norm_city = (city or "").strip().lower()

    ranked = []
    for profile, user in rows:
        score = 30
        reasons = ["Exact blood group match"]

        if norm_loc and profile.locality.lower() == norm_loc:
            score += 30
            reasons.append(f"Same locality ({profile.locality})")
        elif norm_city and profile.city.lower() == norm_city:
            score += 15
            reasons.append(f"Same city ({profile.city})")
        else:
            score += 5

        days_since_confirm = _days_since(profile.availability_updated_at)
        if days_since_confirm <= 7:
            score += 25
            reasons.append("Availability confirmed within 7 days")
        elif days_since_confirm <= 30:
            score += 18
            reasons.append(f"Confirmed {days_since_confirm}d ago")
        elif days_since_confirm <= 90:
            score += 10
            reasons.append(f"Confirmed {days_since_confirm}d ago")
        else:
            score += 5
            reasons.append("Availability confirmation older than 90 days")

        if profile.notification_consent:
            score += 15
            reasons.append("Opted into verified request notifications")

        # Privacy-preserving label (no email, phone, or full street address)
        initials = "".join(part[0].upper() for part in user.full_name.split()[:2] if part)
        ranked.append(
            {
                "donor_id": profile.id,
                "user_id": user.id,
                "display_code": f"Donor #{profile.id:03d} ({initials})",
                "blood_group": profile.blood_group,
                "city": profile.city,
                "locality": profile.locality,
                "availability_status": profile.availability_status,
                "availability_updated_at": profile.availability_updated_at,
                "days_since_confirm": days_since_confirm,
                "score": min(100, score),
                "reasons": reasons,
            }
        )

    ranked.sort(key=lambda d: (d["score"], -d["days_since_confirm"]), reverse=True)
    return ranked[:limit]


def run_two_level_search(
    blood_group: str,
    component_type: str,
    units_required: int,
    city: str = "Pune",
    locality: str = None,
) -> dict:
    """Execute Level 1 (blood bank inventory) and trigger Level 2 (donor ranking) if needed."""
    level1 = search_blood_bank_inventory(
        blood_group=blood_group,
        component_type=component_type,
        units_required=units_required,
        city=city,
        locality=locality,
    )
    total_available_units = sum(item["available_units"] for item in level1)
    level1_sufficient = any(item["sufficient"] for item in level1) or (
        total_available_units >= units_required and len(level1) > 0
    )

    level2 = []
    if not level1_sufficient:
        level2 = rank_potential_donors(
            blood_group=blood_group,
            city=city,
            locality=locality,
        )

    return {
        "blood_group": blood_group,
        "component_type": component_type,
        "units_required": units_required,
        "city": city,
        "locality": locality,
        "level_1_results": level1,
        "total_available_units": total_available_units,
        "level_1_sufficient": level1_sufficient,
        "level_2_triggered": not level1_sufficient,
        "level_2_results": level2,
        "disclaimer": (
            "Smart rule-based ranking only — not AI and not clinical compatibility matching. "
            "No blood groups are automatically substituted. Final donor eligibility and cross-matching "
            "must be performed exclusively by licensed blood bank professionals."
        ),
    }


def notify_ranked_donors_for_request(
    blood_request: BloodRequest,
    actor_user_id: int,
    limit: int = 10,
) -> int:
    """Notify opted-in available donors matching a verified Level 2 blood request."""
    ranked = rank_potential_donors(
        blood_group=blood_request.blood_group,
        city=blood_request.city,
        locality=blood_request.locality,
        limit=limit,
    )
    hospital_name = (
        blood_request.hospital.hospital_name if blood_request.hospital else "Partner Hospital"
    )
    notified = 0
    marker = blood_request.request_reference

    for entry in ranked:
        # Prevent duplicate notifications for the same donor and request
        already_sent = Notification.query.filter(
            Notification.user_id == entry["user_id"],
            Notification.title.contains(marker),
        ).first()
        if already_sent:
            continue

        create_notification(
            user_id=entry["user_id"],
            title=f"Blood Requirement ({marker}) — {blood_request.blood_group}",
            message=(
                f"{hospital_name} ({blood_request.locality}, {blood_request.city}) has reported "
                f"a verified need for {blood_request.units_required} unit(s) of "
                f"{blood_request.blood_group} ({blood_request.component_type}). "
                f"Urgency: {blood_request.urgency.title()}. Please respond if you are willing to "
                f"be screened at a licensed partner blood bank."
            ),
            category="request",
            link="/donor/requests",
        )
        notified += 1

    if notified > 0:
        log_audit(
            user_id=actor_user_id,
            action="LEVEL2_DONORS_NOTIFIED",
            entity_type="blood_request",
            entity_id=blood_request.id,
            details=f"Notified {notified} opted-in {blood_request.blood_group} donor(s) for {marker}.",
        )
        db.session.commit()

    return notified
