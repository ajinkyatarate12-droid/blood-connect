import uuid
from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import (
    BLOOD_GROUPS,
    COMPONENT_TYPES,
    PUNE_LOCALITIES,
    URGENCY_LEVELS,
    BloodBank,
    BloodInventory,
    BloodRequest,
    utcnow,
)
from routes.auth import role_required
from services.inventory_service import release_reservation_for_request
from services.matching_service import notify_ranked_donors_for_request, run_two_level_search
from services.notification_service import create_notification, log_audit

hospital_bp = Blueprint("hospital", __name__, url_prefix="/hospital")


def _parse_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


@hospital_bp.route("/dashboard")
@role_required("hospital")
def dashboard():
    hosp = current_user.hospital
    my_requests = (
        BloodRequest.query.filter_by(hospital_id=hosp.id)
        .order_by(BloodRequest.created_at.desc())
        .all()
    )
    stats = {
        "active": sum(
            1 for r in my_requests if r.status in ("Pending", "Under Review", "Approved", "Reserved")
        ),
        "pending": sum(1 for r in my_requests if r.status in ("Pending", "Under Review")),
        "approved": sum(1 for r in my_requests if r.status in ("Approved", "Reserved")),
        "fulfilled": sum(1 for r in my_requests if r.status == "Fulfilled"),
    }
    total_available_inventory = (
        db.session.query(db.func.coalesce(db.func.sum(BloodInventory.available_units), 0))
        .join(BloodBank, BloodInventory.blood_bank_id == BloodBank.id)
        .filter(
            BloodBank.verification_status == "approved",
            BloodInventory.status != "unavailable",
            BloodInventory.expiry_date >= date.today(),
        )
        .scalar()
    )
    return render_template(
        "hospital/dashboard.html",
        hospital=hosp,
        stats=stats,
        total_available_inventory=int(total_available_inventory or 0),
        recent_requests=my_requests[:6],
    )


@hospital_bp.route("/search")
@role_required("hospital")
def search():
    hosp = current_user.hospital
    blood_group = (request.args.get("blood_group") or "").strip()
    component_type = (request.args.get("component_type") or "Whole Blood").strip()
    locality = (request.args.get("locality") or hosp.locality).strip()
    city = (request.args.get("city") or hosp.city).strip()
    units_required = request.args.get("units", type=int) or 1
    if units_required < 1:
        units_required = 1

    search_result = None
    if blood_group in BLOOD_GROUPS:
        search_result = run_two_level_search(
            blood_group=blood_group,
            component_type=component_type if component_type in COMPONENT_TYPES else None,
            units_required=units_required,
            city=city,
            locality=locality,
        )

    return render_template(
        "hospital/search.html",
        hospital=hosp,
        blood_groups=BLOOD_GROUPS,
        component_types=COMPONENT_TYPES,
        localities=PUNE_LOCALITIES,
        selected_group=blood_group,
        selected_component=component_type,
        selected_locality=locality,
        selected_city=city,
        units_required=units_required,
        search_result=search_result,
    )


@hospital_bp.route("/requests/new", methods=["GET", "POST"])
@role_required("hospital")
def create_request():
    hosp = current_user.hospital
    approved_banks = (
        BloodBank.query.filter_by(verification_status="approved")
        .order_by(BloodBank.institution_name.asc())
        .all()
    )

    if request.method == "POST":
        blood_group = (request.form.get("blood_group") or "").strip()
        component_type = (request.form.get("component_type") or "").strip()
        urgency = (request.form.get("urgency") or "urgent").strip().lower()
        city = (request.form.get("city") or hosp.city).strip()
        locality = (request.form.get("locality") or hosp.locality).strip()
        patient_reference = (request.form.get("patient_reference") or "").strip() or (
            f"PT-DEMO-{uuid.uuid4().hex[:4].upper()}"
        )
        notes = (request.form.get("notes") or "").strip()
        required_date = _parse_date(request.form.get("required_date"))
        blood_bank_id = request.form.get("blood_bank_id", type=int) or None

        try:
            units_required = int(request.form.get("units_required", "1"))
        except ValueError:
            flash("Units required must be a valid whole number.", "danger")
            return redirect(url_for("hospital.create_request"))

        errors = []
        if blood_group not in BLOOD_GROUPS:
            errors.append("Please select a valid blood group.")
        if component_type not in COMPONENT_TYPES:
            errors.append("Please select a valid component type.")
        if units_required < 1 or units_required > 50:
            errors.append("Units required must be between 1 and 50.")
        if urgency not in URGENCY_LEVELS:
            urgency = "urgent"
        if not required_date:
            errors.append("Please enter a valid required date.")

        if blood_bank_id:
            selected_bank = BloodBank.query.filter_by(
                id=blood_bank_id, verification_status="approved"
            ).first()
            if not selected_bank:
                errors.append("Selected blood bank is not approved.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "hospital/create_request.html",
                hospital=hosp,
                blood_groups=BLOOD_GROUPS,
                component_types=COMPONENT_TYPES,
                localities=PUNE_LOCALITIES,
                urgency_levels=URGENCY_LEVELS,
                approved_banks=approved_banks,
                prefill=request.form,
                default_date=date.today().isoformat(),
            ), 400

        # Execute Smart Two-Level Search automatically on request creation
        search_out = run_two_level_search(
            blood_group=blood_group,
            component_type=component_type,
            units_required=units_required,
            city=city,
            locality=locality,
        )
        level_used = "level_1" if search_out["level_1_sufficient"] else "level_2"

        # If hospital didn't pick a bank and Level 1 found a sufficient bank, assign top match
        assigned_bank_id = blood_bank_id
        if not assigned_bank_id and search_out["level_1_sufficient"] and search_out["level_1_results"]:
            assigned_bank_id = search_out["level_1_results"][0]["blood_bank_id"]

        ref = f"REQ-DEMO-{date.today().strftime('%m%d')}-{uuid.uuid4().hex[:4].upper()}"
        blood_req = BloodRequest(
            hospital_id=hosp.id,
            blood_bank_id=assigned_bank_id,
            request_reference=ref,
            patient_reference=patient_reference[:64],
            blood_group=blood_group,
            component_type=component_type,
            units_required=units_required,
            urgency=urgency,
            status="Pending",
            required_date=required_date,
            city=city,
            locality=locality,
            notes=notes[:500],
            level_used=level_used,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.session.add(blood_req)
        db.session.flush()

        # Notify assigned blood bank
        if assigned_bank_id:
            bank = db.session.get(BloodBank, assigned_bank_id)
            if bank and bank.user_id:
                create_notification(
                    user_id=bank.user_id,
                    title=f"New Blood Request ({ref})",
                    message=(
                        f"{hosp.hospital_name} requested {units_required} unit(s) of "
                        f"{blood_group} ({component_type}), urgency: {urgency.title()}."
                    ),
                    category="request",
                    link="/blood-bank/requests",
                )

        log_audit(
            user_id=current_user.id,
            action="REQUEST_CREATED",
            entity_type="blood_request",
            entity_id=blood_req.id,
            details=(
                f"Created {ref} for {units_required}u {blood_group} ({component_type}), "
                f"level={level_used}."
            ),
        )
        db.session.commit()

        # Trigger Level 2 in-app notifications to opted-in donors if inventory is insufficient
        if level_used == "level_2":
            notified_count = notify_ranked_donors_for_request(blood_req, current_user.id)
            flash(
                f"Request {ref} created! Sufficient blood bank inventory was unavailable, so "
                f"Level 2 smart donor ranking notified {notified_count} opted-in {blood_group} donor(s).",
                "warning",
            )
        else:
            flash(
                f"Request {ref} created and routed via Level 1 inventory match to an approved blood bank!",
                "success",
            )
        return redirect(url_for("hospital.requests_list"))

    prefill = {
        "blood_group": request.args.get("blood_group", ""),
        "component_type": request.args.get("component_type", "Whole Blood"),
        "units_required": request.args.get("units", "2"),
        "blood_bank_id": request.args.get("blood_bank_id", ""),
        "locality": request.args.get("locality", hosp.locality),
        "city": hosp.city,
    }
    return render_template(
        "hospital/create_request.html",
        hospital=hosp,
        blood_groups=BLOOD_GROUPS,
        component_types=COMPONENT_TYPES,
        localities=PUNE_LOCALITIES,
        urgency_levels=URGENCY_LEVELS,
        approved_banks=approved_banks,
        prefill=prefill,
        default_date=date.today().isoformat(),
    )


@hospital_bp.route("/requests")
@role_required("hospital")
def requests_list():
    hosp = current_user.hospital
    items = (
        BloodRequest.query.filter_by(hospital_id=hosp.id)
        .order_by(BloodRequest.created_at.desc())
        .all()
    )
    return render_template(
        "hospital/requests.html",
        hospital=hosp,
        blood_requests=items,
    )


@hospital_bp.route("/requests/<int:request_id>/cancel", methods=["POST"])
@role_required("hospital")
def cancel_request(request_id: int):
    hosp = current_user.hospital
    blood_req = BloodRequest.query.filter_by(id=request_id, hospital_id=hosp.id).first()
    if not blood_req:
        abort(404)
    ok, msg = release_reservation_for_request(
        blood_request=blood_req,
        actor_user_id=current_user.id,
        new_status="Cancelled",
        reason="Cancelled by hospital coordinator.",
    )
    flash(msg, "info" if ok else "danger")
    return redirect(url_for("hospital.requests_list"))
