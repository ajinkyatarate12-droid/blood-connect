"""Repeatable demonstration data seeder for BloodConnect 2.0.

All records created by this script are 100% synthetic demonstration data
using the reserved `example.com` domain. Do NOT use demo credentials in production.
"""

from datetime import date, datetime, timedelta, timezone

from extensions import db
from models import (
    AuditLog,
    BloodBank,
    BloodInventory,
    BloodRequest,
    CreditTransaction,
    Donation,
    DonorProfile,
    DonorResponse,
    Hospital,
    InventoryReservation,
    Notification,
    User,
)

DEMO_CREDENTIALS = {
    "admin": ("admin@example.com", "Admin@Demo2026"),
    "donor": ("donor@example.com", "Donor@Demo2026"),
    "blood_bank": ("bloodbank@example.com", "Bank@Demo2026"),
    "hospital": ("hospital@example.com", "Hospital@Demo2026"),
}

DONORS_SEED = [
    ("Aarav Kulkarni", "donor@example.com", "B+", "Pune", "Kothrud", "available", True, 2),
    ("Priya Deshmukh", "priya.deshmukh@example.com", "O+", "Pune", "Bibwewadi", "available", True, 4),
    ("Rohan Joshi", "rohan.joshi@example.com", "A+", "Pune", "Shivajinagar", "available", True, 6),
    ("Sneha Patil", "sneha.patil@example.com", "O-", "Pune", "Kondhwa", "available", True, 3),
    ("Aditya Nair", "aditya.nair@example.com", "AB+", "Pune", "Hadapsar", "available", True, 9),
    ("Meera Gokhale", "meera.gokhale@example.com", "A-", "Pune", "Kothrud", "available", True, 12),
    ("Siddharth Shinde", "siddharth.shinde@example.com", "B-", "Pune", "Pimpri", "available", True, 5),
    ("Ananya Bhosale", "ananya.bhosale@example.com", "AB-", "Pune", "Chinchwad", "available", True, 1),
    ("Vikramaditya More", "vikram.more@example.com", "O+", "Pune", "Aundh", "temporarily_unavailable", True, 15),
    ("Kavya Sawant", "kavya.sawant@example.com", "B+", "Pune", "Bibwewadi", "available", True, 3),
    ("Nikhil Chavan", "nikhil.chavan@example.com", "A+", "Pune", "Hadapsar", "available", True, 18),
    ("Ishita Phadke", "ishita.phadke@example.com", "O-", "Pune", "Shivajinagar", "available", True, 7),
    ("Pranav Pawar", "pranav.pawar@example.com", "B+", "Pune", "Kondhwa", "available", False, 10),
    ("Tanvi Jagtap", "tanvi.jagtap@example.com", "A-", "Pune", "Deccan", "available", True, 20),
    ("Omkar Gaikwad", "omkar.gaikwad@example.com", "AB+", "Pune", "Kothrud", "not_accepting", False, 40),
    ("Riya Kale", "riya.kale@example.com", "O+", "Pune", "Pimpri", "available", True, 11),
    ("Harshvardhan Raut", "harsh.raut@example.com", "B-", "Pune", "Bibwewadi", "available", True, 6),
    ("Neha Bapat", "neha.bapat@example.com", "AB-", "Pune", "Kothrud", "available", True, 2),
    ("Kunal Tambe", "kunal.tambe@example.com", "A+", "Pune", "Chinchwad", "available", True, 25),
    ("Pooja Wagh", "pooja.wagh@example.com", "O+", "Pune", "Viman Nagar", "available", True, 8),
    ("Tejas Kulkarni", "tejas.kulkarni@example.com", "B+", "Pune", "Shivajinagar", "available", True, 4),
    ("Aishwarya Sane", "aishwarya.sane@example.com", "A-", "Pune", "Kondhwa", "temporarily_unavailable", True, 30),
    ("Dhruv Dixit", "dhruv.dixit@example.com", "O-", "Pune", "Hadapsar", "available", True, 14),
    ("Sanika Gokhale", "sanika.gokhale@example.com", "AB+", "Pune", "Deccan", "available", True, 19),
    ("Manish Thorat", "manish.thorat@example.com", "B-", "Pune", "Aundh", "available", True, 9),
]

BLOOD_BANKS_SEED = [
    (
        "Sahyadri Demo Blood Centre",
        "bloodbank@example.com",
        "DEMO-BB-PNQ-001",
        "Pune",
        "Kothrud",
        "Plot 14, Paud Road Institutional Zone, Kothrud, Pune (Demo)",
        18.5074,
        73.8077,
        "approved",
        "active",
    ),
    (
        "Deccan Lifeline Blood Bank (Demo)",
        "deccan.bank@example.com",
        "DEMO-BB-PNQ-002",
        "Pune",
        "Shivajinagar",
        "82, Fergusson College Lane, Shivajinagar, Pune (Demo)",
        18.5308,
        73.8475,
        "approved",
        "active",
    ),
    (
        "Bibwewadi Community Blood Centre (Demo)",
        "bibwewadi.bank@example.com",
        "DEMO-BB-PNQ-003",
        "Pune",
        "Bibwewadi",
        "Near VIT Campus Road, Bibwewadi, Pune (Demo)",
        18.4636,
        73.8682,
        "approved",
        "active",
    ),
    (
        "Hadapsar Regional Blood Services (Demo)",
        "hadapsar.bank@example.com",
        "DEMO-BB-PNQ-004",
        "Pune",
        "Hadapsar",
        "Sector 4, Magarpatta Annex, Hadapsar, Pune (Demo)",
        18.5089,
        73.9259,
        "approved",
        "active",
    ),
    (
        "Pimpri Civic Blood Bank (Demo - Pending)",
        "pimpri.bank@example.com",
        "DEMO-BB-PNQ-005",
        "Pune",
        "Pimpri",
        "Station Road Health Complex, Pimpri, Pune (Demo)",
        18.6298,
        73.7997,
        "pending",
        "pending",
    ),
]

HOSPITALS_SEED = [
    (
        "VIT Demo Care Hospital",
        "hospital@example.com",
        "DEMO-HSP-PNQ-001",
        "Pune",
        "Bibwewadi",
        "Upper Indira Nagar Medical Wing, Bibwewadi, Pune (Demo)",
        "approved",
        "active",
    ),
    (
        "Kothrud Multispeciality Centre (Demo)",
        "kothrud.hospital@example.com",
        "DEMO-HSP-PNQ-002",
        "Pune",
        "Kothrud",
        "Karve Statue Medical Enclave, Kothrud, Pune (Demo)",
        "approved",
        "active",
    ),
    (
        "Shivajinagar General Hospital (Demo)",
        "shivajinagar.hospital@example.com",
        "DEMO-HSP-PNQ-003",
        "Pune",
        "Shivajinagar",
        "JM Road Health Corridor, Shivajinagar, Pune (Demo)",
        "approved",
        "active",
    ),
    (
        "Kondhwa Valley Medical Institute (Demo)",
        "kondhwa.hospital@example.com",
        "DEMO-HSP-PNQ-004",
        "Pune",
        "Kondhwa",
        "NIBM Link Medical Block, Kondhwa, Pune (Demo)",
        "approved",
        "active",
    ),
    (
        "Chinchwad Metro Hospital (Demo - Pending)",
        "chinchwad.hospital@example.com",
        "DEMO-HSP-PNQ-005",
        "Pune",
        "Chinchwad",
        "Old Mumbai-Pune Highway Zone, Chinchwad, Pune (Demo)",
        "pending",
        "pending",
    ),
]


def _ago(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def seed_database() -> None:
    """Populate SQLite database with synthetic demo records idempotently."""
    db.create_all()

    # 1. Administrator
    admin_email, admin_pw = DEMO_CREDENTIALS["admin"]
    admin = User.query.filter_by(email=admin_email).first()
    if not admin:
        admin = User(
            full_name="Dr. Meera Admin (Demo)",
            email=admin_email,
            role="admin",
            account_status="active",
            created_at=_ago(160),
        )
        admin.set_password(admin_pw)
        db.session.add(admin)
        db.session.flush()

    # 2. Donors (25)
    donor_profiles = []
    for idx, (name, email, bg, city, loc, avail, consent, days_upd) in enumerate(DONORS_SEED):
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(
                full_name=name,
                email=email,
                role="donor",
                account_status="active",
                created_at=_ago(150 - idx * 4),
            )
            user.set_password(DEMO_CREDENTIALS["donor"][1])
            db.session.add(user)
            db.session.flush()
        profile = DonorProfile.query.filter_by(user_id=user.id).first()
        if not profile:
            profile = DonorProfile(
                user_id=user.id,
                blood_group=bg,
                city=city,
                locality=loc,
                availability_status=avail,
                availability_updated_at=_ago(days_upd),
                notification_consent=consent,
                contact_preference="in_app",
            )
            db.session.add(profile)
            db.session.flush()
        donor_profiles.append(profile)

    # 3. Blood Banks (5: 4 approved, 1 pending)
    banks = []
    for idx, (name, email, ref, city, loc, addr, lat, lon, ver_status, acc_status) in enumerate(
        BLOOD_BANKS_SEED
    ):
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(
                full_name=f"{name} Staff",
                email=email,
                role="blood_bank",
                account_status=acc_status,
                created_at=_ago(140 - idx * 12),
            )
            user.set_password(DEMO_CREDENTIALS["blood_bank"][1])
            db.session.add(user)
            db.session.flush()
        bank = BloodBank.query.filter_by(registration_reference=ref).first()
        if not bank:
            bank = BloodBank(
                user_id=user.id,
                institution_name=name,
                registration_reference=ref,
                city=city,
                locality=loc,
                institution_address=addr,
                latitude=lat,
                longitude=lon,
                verification_status=ver_status,
                created_at=_ago(140 - idx * 12),
            )
            db.session.add(bank)
            db.session.flush()
        banks.append(bank)

    # 4. Hospitals (5: 4 approved, 1 pending)
    hospitals = []
    for idx, (name, email, ref, city, loc, addr, ver_status, acc_status) in enumerate(
        HOSPITALS_SEED
    ):
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(
                full_name=f"{name} Coordinator",
                email=email,
                role="hospital",
                account_status=acc_status,
                created_at=_ago(135 - idx * 11),
            )
            user.set_password(DEMO_CREDENTIALS["hospital"][1])
            db.session.add(user)
            db.session.flush()
        hosp = Hospital.query.filter_by(registration_reference=ref).first()
        if not hosp:
            hosp = Hospital(
                user_id=user.id,
                hospital_name=name,
                registration_reference=ref,
                city=city,
                locality=loc,
                institution_address=addr,
                verification_status=ver_status,
                created_at=_ago(135 - idx * 11),
            )
            db.session.add(hosp)
            db.session.flush()
        hospitals.append(hosp)

    # 5. Inventory records (only seed if empty)
    today = date.today()
    if BloodInventory.query.count() == 0:
        inventory_plan = [
            # Bank 0: Kothrud (strong B+ stock for demo!)
            (0, "B+", "Whole Blood", 14, 10, 25, "available"),
            (0, "O+", "Whole Blood", 18, 8, 27, "available"),
            (0, "A+", "Whole Blood", 12, 6, 29, "available"),
            (0, "AB+", "Packed Red Blood Cells (PRBC)", 8, 12, 23, "available"),
            (0, "A-", "Packed Red Blood Cells (PRBC)", 3, 14, 21, "low_stock"),
            (0, "O-", "Whole Blood", 2, 16, 19, "low_stock"),
            (0, "B+", "Platelets", 6, 2, 3, "available"),
            (0, "O+", "Plasma", 11, 20, 90, "available"),
            # Bank 1: Shivajinagar
            (1, "A+", "Whole Blood", 15, 7, 28, "available"),
            (1, "B+", "Packed Red Blood Cells (PRBC)", 9, 11, 24, "available"),
            (1, "B-", "Whole Blood", 5, 9, 26, "available"),
            (1, "O+", "Platelets", 4, 1, 4, "available"),
            (1, "AB+", "Plasma", 10, 15, 95, "available"),
            (1, "O-", "Packed Red Blood Cells (PRBC)", 2, 18, 17, "low_stock"),
            # Bank 2: Bibwewadi (near VIT Pune!)
            (2, "O+", "Whole Blood", 20, 5, 30, "available"),
            (2, "B+", "Whole Blood", 11, 9, 26, "available"),
            (2, "A+", "Plasma", 13, 14, 110, "available"),
            (2, "AB+", "Whole Blood", 7, 12, 23, "available"),
            (2, "B-", "Packed Red Blood Cells (PRBC)", 3, 10, 25, "low_stock"),
            (2, "A-", "Whole Blood", 4, 11, 24, "available"),
            # Bank 3: Hadapsar
            (3, "A+", "Packed Red Blood Cells (PRBC)", 10, 8, 27, "available"),
            (3, "O+", "Packed Red Blood Cells (PRBC)", 16, 6, 29, "available"),
            (3, "B+", "Plasma", 9, 25, 100, "available"),
            (3, "AB-", "Whole Blood", 1, 15, 20, "low_stock"),
            (3, "B-", "Plasma", 6, 18, 88, "available"),
            (3, "A-", "Plasma", 5, 22, 85, "available"),
            # Intentionally NO AB- Platelets available so Level 2 donor search triggers clearly!
            (0, "AB-", "Platelets", 0, 4, 1, "depleted"),
        ]
        for bank_idx, bg, comp, units, col_days, exp_days, status in inventory_plan:
            inv = BloodInventory(
                blood_bank_id=banks[bank_idx].id,
                blood_group=bg,
                component_type=comp,
                available_units=units,
                reserved_units=0,
                collection_date=today - timedelta(days=col_days),
                expiry_date=today + timedelta(days=exp_days),
                status=status,
                updated_at=_ago(min(col_days, 3)),
            )
            db.session.add(inv)
        db.session.flush()

    # 6. Donations & LifeCredits (strictly 100 credits per verified donation)
    if Donation.query.count() == 0:
        donations_plan = [
            # (donor_idx, bank_idx, ref, days_ago, status, note)
            (0, 0, "DON-DEMO-2026-001", 125, "verified", "Routine voluntary demo donation"),
            (0, 2, "DON-DEMO-2026-002", 28, "verified", "Campus drive demonstration donation"),
            (1, 2, "DON-DEMO-2026-003", 118, "verified", "Verified at Bibwewadi centre"),
            (2, 1, "DON-DEMO-2026-004", 98, "verified", "Verified at Shivajinagar centre"),
            (3, 0, "DON-DEMO-2026-005", 85, "verified", "Verified voluntary demo record"),
            (4, 3, "DON-DEMO-2026-006", 72, "verified", "Verified regional drive record"),
            (5, 0, "DON-DEMO-2026-007", 58, "verified", "Verified voluntary demo record"),
            (6, 1, "DON-DEMO-2026-008", 44, "verified", "Verified voluntary demo record"),
            (7, 2, "DON-DEMO-2026-009", 35, "verified", "Verified rare-group demo donation"),
            (9, 2, "DON-DEMO-2026-010", 21, "verified", "Verified campus drive donation"),
            (10, 3, "DON-DEMO-2026-011", 15, "verified", "Verified voluntary demo record"),
            (11, 1, "DON-DEMO-2026-012", 8, "verified", "Verified voluntary demo record"),
            (15, 0, "DON-DEMO-2026-013", 3, "verified", "Verified recent demo donation"),
            # One pending donation so Blood Bank can test one-click verification + LifeCredits!
            (1, 0, "DON-DEMO-2026-014", 1, "pending", "Awaiting blood bank staff verification"),
        ]
        for donor_idx, bank_idx, ref, days_ago, status, note in donations_plan:
            d_date = today - timedelta(days=days_ago)
            verified_at = _ago(days_ago) if status == "verified" else None
            donation = Donation(
                donor_id=donor_profiles[donor_idx].id,
                blood_bank_id=banks[bank_idx].id,
                donation_reference=ref,
                donation_date=d_date,
                verification_status=status,
                verified_at=verified_at,
                notes=note,
                created_at=_ago(days_ago),
            )
            db.session.add(donation)
            db.session.flush()

            if status == "verified":
                tx = CreditTransaction(
                    donor_id=donor_profiles[donor_idx].id,
                    donation_id=donation.id,
                    credits=100,
                    description=(
                        f"Appreciation credits for verified donation {ref} "
                        f"at {banks[bank_idx].institution_name}"
                    ),
                    certificate_code=f"CERT-LC-{ref[-8:].replace('-', '')}-DEMO{donation.id:02d}",
                    created_at=verified_at,
                )
                db.session.add(tx)
        db.session.flush()

    # 7. Blood Requests (all statuses represented for rich dashboards/charts)
    if BloodRequest.query.count() == 0:
        req_plan = [
            # (hosp_idx, bank_idx, ref, pt_ref, bg, comp, units, urgency, status, days_ago, loc, level, notes)
            (0, 0, "REQ-DEMO-1001", "PT-DEMO-101", "B+", "Whole Blood", 2, "urgent", "Fulfilled", 40, "Bibwewadi", "level_1", "Scheduled surgery reserve (synthetic)."),
            (1, 0, "REQ-DEMO-1002", "PT-DEMO-102", "O+", "Whole Blood", 3, "routine", "Fulfilled", 32, "Kothrud", "level_1", "Routine ward requirement (synthetic)."),
            (2, 1, "REQ-DEMO-1003", "PT-DEMO-103", "A+", "Whole Blood", 2, "urgent", "Fulfilled", 24, "Shivajinagar", "level_1", "Orthopaedic unit demo case."),
            (3, 2, "REQ-DEMO-1004", "PT-DEMO-104", "O+", "Whole Blood", 2, "routine", "Fulfilled", 15, "Kondhwa", "level_1", "Completed demo transfer."),
            (0, 0, "REQ-DEMO-1005", "PT-DEMO-105", "A+", "Whole Blood", 2, "urgent", "Reserved", 4, "Bibwewadi", "level_1", "Reserved at Sahyadri Demo Blood Centre."),
            (1, 1, "REQ-DEMO-1006", "PT-DEMO-106", "B+", "Packed Red Blood Cells (PRBC)", 2, "urgent", "Approved", 3, "Kothrud", "level_1", "Approved awaiting reservation confirmation."),
            (0, 0, "REQ-DEMO-1007", "PT-DEMO-107", "O+", "Whole Blood", 2, "routine", "Pending", 1, "Bibwewadi", "level_1", "Incoming request for blood bank review."),
            (2, 1, "REQ-DEMO-1008", "PT-DEMO-108", "B-", "Whole Blood", 1, "urgent", "Under Review", 2, "Shivajinagar", "level_1", "Currently being reviewed by bank staff."),
            (3, 3, "REQ-DEMO-1009", "PT-DEMO-109", "AB+", "Plasma", 2, "routine", "Rejected", 12, "Kondhwa", "level_1", "Rejected in demo: requested window elapsed."),
            (1, 2, "REQ-DEMO-1010", "PT-DEMO-110", "A-", "Whole Blood", 1, "routine", "Cancelled", 9, "Kothrud", "level_1", "Cancelled by hospital coordinator (demo)."),
            # Active Level 2 request where inventory is unavailable -> triggers opted-in donors!
            (0, None, "REQ-DEMO-1011", "PT-DEMO-111", "AB-", "Platelets", 2, "emergency", "Pending", 1, "Kothrud", "level_2", "Level 2 demo request: AB- Platelets unavailable in partner inventories."),
        ]
        created_reqs = {}
        for (
            h_idx,
            b_idx,
            ref,
            pt_ref,
            bg,
            comp,
            units,
            urg,
            status,
            days_ago,
            loc,
            level,
            notes,
        ) in req_plan:
            req = BloodRequest(
                hospital_id=hospitals[h_idx].id,
                blood_bank_id=banks[b_idx].id if b_idx is not None else None,
                request_reference=ref,
                patient_reference=pt_ref,
                blood_group=bg,
                component_type=comp,
                units_required=units,
                urgency=urg,
                status=status,
                required_date=today + timedelta(days=2 if status in ("Pending", "Reserved", "Approved", "Under Review") else 0),
                city="Pune",
                locality=loc,
                notes=notes,
                level_used=level,
                created_at=_ago(days_ago),
                updated_at=_ago(max(0, days_ago - 1)),
            )
            db.session.add(req)
            db.session.flush()
            created_reqs[ref] = req

        # Tie an active reservation to REQ-DEMO-1005 so inventory math stays consistent
        a_pos_inv = BloodInventory.query.filter_by(
            blood_bank_id=banks[0].id, blood_group="A+", component_type="Whole Blood"
        ).first()
        if a_pos_inv and a_pos_inv.available_units >= 2:
            a_pos_inv.available_units -= 2
            a_pos_inv.reserved_units += 2
            db.session.add(
                InventoryReservation(
                    request_id=created_reqs["REQ-DEMO-1005"].id,
                    inventory_id=a_pos_inv.id,
                    reserved_units=2,
                    status="active",
                    created_at=_ago(3),
                )
            )

        # Sample donor response on Level 2 request (AB- donor #18 Neha Bapat)
        ab_neg_donor = donor_profiles[17]
        db.session.add(
            DonorResponse(
                donor_id=ab_neg_donor.id,
                request_id=created_reqs["REQ-DEMO-1011"].id,
                response_status="willing",
                match_score=100.0,
                match_reasons="Exact blood group match, Same locality (Kothrud), Availability confirmed within 7 days",
                responded_at=_ago(0),
            )
        )
        db.session.flush()

    # 8. Sample Notifications
    if Notification.query.count() == 0:
        donor_user = User.query.filter_by(email=DEMO_CREDENTIALS["donor"][0]).first()
        bank_user = User.query.filter_by(email=DEMO_CREDENTIALS["blood_bank"][0]).first()
        hosp_user = User.query.filter_by(email=DEMO_CREDENTIALS["hospital"][0]).first()
        sample_notifs = [
            (donor_user.id, "Welcome to BloodConnect", "Your synthetic demo donor account is active. Keep your availability updated to help coordinate verified requests.", "account", "/donor/profile", True, 28),
            (donor_user.id, "100 LifeCredits Awarded", "100 non-monetary LifeCredits were issued for verified donation DON-DEMO-2026-002. View your appreciation certificate in your wallet.", "credit", "/donor/lifecredits", False, 27),
            (donor_user.id, "Donation Verified", "Sahyadri Demo Blood Centre verified your demonstration donation DON-DEMO-2026-002.", "donation", "/donor/donations", False, 27),
            (bank_user.id, "New Hospital Request (REQ-DEMO-1007)", "VIT Demo Care Hospital submitted a routine request for 2 unit(s) of O+ Whole Blood.", "request", "/blood-bank/requests", False, 1),
            (bank_user.id, "Low Stock Notice: O- Whole Blood", "Reported inventory for O- Whole Blood is at 2 units. Please review stock records.", "system", "/blood-bank/inventory", False, 2),
            (hosp_user.id, "Inventory Reserved (REQ-DEMO-1005)", "Sahyadri Demo Blood Centre reserved 2 unit(s) of A+ Whole Blood.", "request", "/hospital/requests", False, 3),
            (hosp_user.id, "Donor Response Received (REQ-DEMO-1011)", "A matching opted-in AB- donor expressed willingness to be screened for your Level 2 request.", "request", "/hospital/requests", False, 0),
        ]
        for uid, title, msg, cat, link, is_read, days_ago in sample_notifs:
            db.session.add(
                Notification(
                    user_id=uid,
                    title=title,
                    message=msg,
                    category=cat,
                    link=link,
                    is_read=is_read,
                    created_at=_ago(days_ago),
                )
            )

    # 9. Sample Audit Logs
    if AuditLog.query.count() == 0:
        db.session.add_all(
            [
                AuditLog(
                    user_id=admin.id,
                    action="SEED_INITIALIZED",
                    entity_type="system",
                    details="Populated synthetic demonstration data for BloodConnect 2.0 (VIT Pune EDI).",
                    created_at=_ago(40),
                ),
                AuditLog(
                    user_id=banks[0].user_id,
                    action="DONATION_VERIFIED",
                    entity_type="donation",
                    entity_id=2,
                    details="Verified donation DON-DEMO-2026-002 (separate from inventory).",
                    created_at=_ago(28),
                ),
                AuditLog(
                    user_id=banks[0].user_id,
                    action="LIFECREDITS_ISSUED",
                    entity_type="credit_transaction",
                    entity_id=2,
                    details="Issued 100 LifeCredits for DON-DEMO-2026-002.",
                    created_at=_ago(28),
                ),
                AuditLog(
                    user_id=banks[0].user_id,
                    action="INVENTORY_RESERVED",
                    entity_type="blood_request",
                    entity_id=5,
                    details="Reserved 2 unit(s) of A+ Whole Blood for REQ-DEMO-1005.",
                    created_at=_ago(3),
                ),
            ]
        )

    db.session.commit()


if __name__ == "__main__":
    import os

    from app import create_app

    app = create_app()
    with app.app_context():
        db.create_all()
        print("BloodConnect 2.0 database tables verified/created.")
        if os.environ.get("SEED_DEMO_DATA", "1") == "1":
            seed_database()
            print("BloodConnect 2.0 demonstration database seeded successfully!")
            print("Demo accounts (DO NOT use in production):")
            for role, (email, password) in DEMO_CREDENTIALS.items():
                print(f"  - {role:10s}: {email} / {password}")
        else:
            print("SEED_DEMO_DATA=0 -> skipped demo data seeding.")
