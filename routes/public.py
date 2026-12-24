from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from extensions import db
from models import (
    BLOOD_GROUPS,
    COMPONENT_TYPES,
    PUNE_LOCALITIES,
    BloodBank,
    BloodInventory,
    BloodRequest,
    ContactMessage,
    Donation,
    DonorProfile,
    Hospital,
    User,
    utcnow,
)
from services.matching_service import search_blood_bank_inventory

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def index():
    # Live dynamically calculated statistics from SQLite (clearly labeled as seeded demo data)
    stats = {
        "donors": DonorProfile.query.join(User).filter(User.account_status == "active").count(),
        "blood_banks": BloodBank.query.filter_by(verification_status="approved").count(),
        "hospitals": Hospital.query.filter_by(verification_status="approved").count(),
        "verified_donations": Donation.query.filter_by(verification_status="verified").count(),
        "fulfilled_requests": BloodRequest.query.filter_by(status="Fulfilled").count(),
    }

    # Aggregated available units per blood group (privacy-safe, bank-level only)
    group_totals = {}
    for bg in BLOOD_GROUPS:
        total = (
            db.session.query(db.func.coalesce(db.func.sum(BloodInventory.available_units), 0))
            .join(BloodBank, BloodInventory.blood_bank_id == BloodBank.id)
            .filter(
                BloodBank.verification_status == "approved",
                BloodInventory.blood_group == bg,
                BloodInventory.status != "unavailable",
                BloodInventory.expiry_date >= date.today(),
            )
            .scalar()
        )
        group_totals[bg] = int(total or 0)

    partner_banks = (
        BloodBank.query.filter_by(verification_status="approved")
        .order_by(BloodBank.institution_name.asc())
        .all()
    )

    return render_template(
        "index.html",
        stats=stats,
        blood_groups=BLOOD_GROUPS,
        group_totals=group_totals,
        partner_banks=partner_banks,
        component_types=COMPONENT_TYPES,
        localities=PUNE_LOCALITIES,
    )


@public_bp.route("/find-blood")
def find_blood():
    """Public privacy-safe blood bank inventory search (never exposes donor contact info)."""
    blood_group = (request.args.get("blood_group") or "").strip()
    component_type = (request.args.get("component_type") or "").strip()
    locality = (request.args.get("locality") or "").strip()

    results = []
    searched = False
    if blood_group in BLOOD_GROUPS:
        searched = True
        results = search_blood_bank_inventory(
            blood_group=blood_group,
            component_type=component_type or None,
            units_required=1,
            city="Pune",
            locality=locality or None,
        )

    partner_banks = BloodBank.query.filter_by(verification_status="approved").all()
    map_banks = [
        {
            "name": b.institution_name,
            "locality": b.locality,
            "address": b.institution_address,
            "lat": b.latitude,
            "lon": b.longitude,
        }
        for b in partner_banks
        if b.latitude is not None and b.longitude is not None
    ]

    return render_template(
        "find_blood.html",
        blood_groups=BLOOD_GROUPS,
        component_types=COMPONENT_TYPES,
        localities=PUNE_LOCALITIES,
        selected_group=blood_group,
        selected_component=component_type,
        selected_locality=locality,
        results=results,
        searched=searched,
        partner_banks=partner_banks,
        map_banks=map_banks,
    )


@public_bp.route("/about")
def about():
    stats = {
        "donors": DonorProfile.query.count(),
        "blood_banks": BloodBank.query.filter_by(verification_status="approved").count(),
        "hospitals": Hospital.query.filter_by(verification_status="approved").count(),
    }
    return render_template("about.html", stats=stats)


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()

        if not name or not email or not subject or len(message) < 10:
            flash("Please fill in all fields (message must be at least 10 characters).", "danger")
            return render_template("contact.html", form_data=request.form), 400

        entry = ContactMessage(
            name=name[:120],
            email=email[:150],
            subject=subject[:160],
            message=message[:2000],
            created_at=utcnow(),
        )
        db.session.add(entry)
        db.session.commit()
        flash("Thank you! Your inquiry has been saved for the BloodConnect EDI project team.", "success")
        return redirect(url_for("public.contact"))

    return render_template("contact.html", form_data={})
