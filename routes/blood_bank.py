import uuid
from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import (
    BLOOD_GROUPS,
    COMPONENT_TYPES,
    BloodInventory,
    BloodRequest,
    Donation,
    DonorProfile,
    User,
    utcnow,
)
from routes.auth import role_required
from services.credit_service import verify_donation_and_issue_credits
from services.inventory_service import (
    add_inventory_record,
    fulfill_request,
    release_reservation_for_request,
    reserve_inventory_for_request,
    update_inventory_stock,
)
from services.notification_service import create_notification, log_audit

blood_bank_bp = Blueprint("blood_bank", __name__, url_prefix="/blood-bank")


def _parse_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


@blood_bank_bp.route("/dashboard")
@role_required("blood_bank")
def dashboard():
    bank = current_user.blood_bank
    inventory_items = BloodInventory.query.filter_by(blood_bank_id=bank.id).all()
    total_units = sum(
        i.available_units
        for i in inventory_items
        if i.status != "unavailable" and i.expiry_date >= date.today()
    )
    group_summary = {bg: 0 for bg in BLOOD_GROUPS}
    for i in inventory_items:
        if i.status != "unavailable" and i.expiry_date >= date.today():
            group_summary[i.blood_group] = group_summary.get(i.blood_group, 0) + i.available_units

    alerts = [
        i
        for i in inventory_items
        if i.status in ("low_stock", "depleted", "expired")
        or (i.expiry_date and (i.expiry_date - date.today()).days <= 5 and i.available_units > 0)
    ]

    bank_requests_q = BloodRequest.query.filter(
        db.or_(
            BloodRequest.blood_bank_id == bank.id,
            BloodRequest.blood_bank_id.is_(None),
        )
    )
    pending_count = bank_requests_q.filter(
        BloodRequest.status.in_(["Pending", "Under Review"])
    ).count()
    approved_count = bank_requests_q.filter(
        BloodRequest.status.in_(["Approved", "Reserved"])
    ).count()
    completed_count = BloodRequest.query.filter_by(
        blood_bank_id=bank.id, status="Fulfilled"
    ).count()
    verified_donations_count = Donation.query.filter_by(
        blood_bank_id=bank.id, verification_status="verified"
    ).count()
    recent_requests = (
        bank_requests_q.order_by(BloodRequest.created_at.desc()).limit(6).all()
    )

    return render_template(
        "blood_bank/dashboard.html",
        bank=bank,
        total_units=total_units,
        group_summary=group_summary,
        pending_count=pending_count,
        approved_count=approved_count,
        completed_count=completed_count,
        verified_donations_count=verified_donations_count,
        alerts=alerts,
        recent_requests=recent_requests,
    )


@blood_bank_bp.route("/inventory", methods=["GET", "POST"])
@role_required("blood_bank")
def inventory():
    bank = current_user.blood_bank

    if request.method == "POST":
        action = request.form.get("action", "add")

        if action == "add":
            bg = (request.form.get("blood_group") or "").strip()
            comp = (request.form.get("component_type") or "").strip()
            col_date = _parse_date(request.form.get("collection_date"))
            exp_date = _parse_date(request.form.get("expiry_date"))
            try:
                units = int(request.form.get("available_units", "0"))
            except ValueError:
                flash("Available units must be a whole number.", "danger")
                return redirect(url_for("blood_bank.inventory"))

            if bg not in BLOOD_GROUPS or comp not in COMPONENT_TYPES:
                flash("Please select a valid blood group and component type.", "danger")
                return redirect(url_for("blood_bank.inventory"))
            if not col_date or not exp_date:
                flash("Please enter valid collection and staff-entered expiry dates.", "danger")
                return redirect(url_for("blood_bank.inventory"))

            item, msg = add_inventory_record(
                blood_bank_id=bank.id,
                blood_group=bg,
                component_type=comp,
                available_units=units,
                collection_date=col_date,
                expiry_date=exp_date,
                actor_user_id=current_user.id,
            )
            flash(msg, "success" if item else "danger")
            return redirect(url_for("blood_bank.inventory"))

        if action == "update":
            try:
                inv_id = int(request.form.get("inventory_id", "0"))
                new_units = int(request.form.get("available_units", "0"))
            except ValueError:
                flash("Invalid numeric input.", "danger")
                return redirect(url_for("blood_bank.inventory"))

            item = BloodInventory.query.filter_by(id=inv_id, blood_bank_id=bank.id).first()
            if not item:
                abort(404)
            new_status = request.form.get("status", "available")
            new_exp = _parse_date(request.form.get("expiry_date")) or item.expiry_date
            ok, msg = update_inventory_stock(
                item=item,
                new_available_units=new_units,
                actor_user_id=current_user.id,
                new_status=new_status,
                new_expiry_date=new_exp,
            )
            flash(msg, "success" if ok else "danger")
            return redirect(url_for("blood_bank.inventory"))

        if action == "mark_unavailable":
            inv_id = request.form.get("inventory_id", type=int)
            item = BloodInventory.query.filter_by(id=inv_id, blood_bank_id=bank.id).first()
            if not item:
                abort(404)
            ok, msg = update_inventory_stock(
                item=item,
                new_available_units=item.available_units,
                actor_user_id=current_user.id,
                new_status="unavailable",
            )
            flash("Inventory record marked unavailable." if ok else msg, "warning" if ok else "danger")
            return redirect(url_for("blood_bank.inventory"))

    # Search & filter
    search_q = (request.args.get("q") or "").strip().lower()
    filter_bg = (request.args.get("blood_group") or "").strip()
    filter_comp = (request.args.get("component_type") or "").strip()

    query = BloodInventory.query.filter_by(blood_bank_id=bank.id)
    if filter_bg in BLOOD_GROUPS:
        query = query.filter_by(blood_group=filter_bg)
    if filter_comp in COMPONENT_TYPES:
        query = query.filter_by(component_type=filter_comp)

    items = query.order_by(BloodInventory.updated_at.desc()).all()
    if search_q:
        items = [
            i
            for i in items
            if search_q in i.inventory_code.lower()
            or search_q in i.blood_group.lower()
            or search_q in i.component_type.lower()
            or search_q in i.status.lower()
        ]

    return render_template(
        "blood_bank/inventory.html",
        bank=bank,
        items=items,
        blood_groups=BLOOD_GROUPS,
        component_types=COMPONENT_TYPES,
        filter_bg=filter_bg,
        filter_comp=filter_comp,
        search_q=search_q,
        today=date.today(),
    )


@blood_bank_bp.route("/donations", methods=["GET", "POST"])
@role_required("blood_bank")
def donations():
    bank = current_user.blood_bank

    if request.method == "POST":
        action = request.form.get("action")

        if action == "create":
            donor_id = request.form.get("donor_id", type=int)
            d_date = _parse_date(request.form.get("donation_date")) or date.today()
            notes = (request.form.get("notes") or "").strip()
            verify_now = request.form.get("verify_now") == "on"

            donor = db.session.get(DonorProfile, donor_id)
            if not donor:
                flash("Selected donor could not be found.", "danger")
                return redirect(url_for("blood_bank.donations"))

            ref = f"DON-DEMO-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
            donation = Donation(
                donor_id=donor.id,
                blood_bank_id=bank.id,
                donation_reference=ref,
                donation_date=d_date,
                verification_status="pending",
                notes=notes[:255] if notes else "Recorded by authorized demo blood bank staff",
                created_at=utcnow(),
            )
            db.session.add(donation)
            db.session.flush()
            log_audit(
                user_id=current_user.id,
                action="DONATION_RECORD_CREATED",
                entity_type="donation",
                entity_id=donation.id,
                details=f"Created demonstration donation record {ref} for donor_id={donor.id}.",
            )
            db.session.commit()

            if verify_now:
                ok, msg, _ = verify_donation_and_issue_credits(
                    donation=donation,
                    actor_user_id=current_user.id,
                )
                flash(
                    f"Donation {ref} recorded and verified! 100 LifeCredits issued. (Note: inventory must be added separately after lab testing.)"
                    if ok
                    else msg,
                    "success" if ok else "warning",
                )
            else:
                flash(
                    f"Donation record {ref} created as pending verification.",
                    "success",
                )
            return redirect(url_for("blood_bank.donations"))

        if action == "verify":
            donation_id = request.form.get("donation_id", type=int)
            donation = Donation.query.filter_by(id=donation_id, blood_bank_id=bank.id).first()
            if not donation:
                abort(404)
            ok, msg, _ = verify_donation_and_issue_credits(
                donation=donation,
                actor_user_id=current_user.id,
            )
            flash(
                msg + " Remember: verified donations do NOT automatically become available inventory."
                if ok
                else msg,
                "success" if ok else "warning",
            )
            return redirect(url_for("blood_bank.donations"))

    donor_query = (request.args.get("donor_q") or "").strip().lower()
    donors_all = (
        DonorProfile.query.join(User, DonorProfile.user_id == User.id)
        .filter(User.account_status == "active")
        .order_by(DonorProfile.id.asc())
        .all()
    )
    if donor_query:
        matched_donors = [
            d
            for d in donors_all
            if donor_query in d.user.full_name.lower()
            or donor_query in d.user.email.lower()
            or donor_query in d.blood_group.lower()
            or donor_query in d.locality.lower()
        ]
    else:
        matched_donors = donors_all

    donation_records = (
        Donation.query.filter_by(blood_bank_id=bank.id)
        .order_by(Donation.created_at.desc())
        .all()
    )
    return render_template(
        "blood_bank/donations.html",
        bank=bank,
        donors=matched_donors,
        donor_query=donor_query,
        donations=donation_records,
        today=date.today().isoformat(),
    )


@blood_bank_bp.route("/requests", methods=["GET", "POST"])
@role_required("blood_bank")
def requests_list():
    bank = current_user.blood_bank

    if request.method == "POST":
        req_id = request.form.get("request_id", type=int)
        action = (request.form.get("action") or "").strip()
        blood_req = db.session.get(BloodRequest, req_id)
        if not blood_req:
            abort(404)

        if blood_req.blood_bank_id is not None and blood_req.blood_bank_id != bank.id:
            abort(403)

        if action == "under_review":
            blood_req.blood_bank_id = bank.id
            blood_req.status = "Under Review"
            blood_req.updated_at = utcnow()
            log_audit(
                user_id=current_user.id,
                action="REQUEST_UNDER_REVIEW",
                entity_type="blood_request",
                entity_id=blood_req.id,
                details=f"Marked {blood_req.request_reference} as Under Review.",
                commit=True,
            )
            flash(f"Request {blood_req.request_reference} marked Under Review.", "info")

        elif action == "approve":
            blood_req.blood_bank_id = bank.id
            blood_req.status = "Approved"
            blood_req.updated_at = utcnow()
            if blood_req.hospital and blood_req.hospital.user_id:
                create_notification(
                    user_id=blood_req.hospital.user_id,
                    title=f"Request Approved ({blood_req.request_reference})",
                    message=(
                        f"{bank.institution_name} approved your request for "
                        f"{blood_req.units_required} unit(s) of {blood_req.blood_group} "
                        f"({blood_req.component_type})."
                    ),
                    category="request",
                    link="/hospital/requests",
                )
            log_audit(
                user_id=current_user.id,
                action="REQUEST_APPROVED",
                entity_type="blood_request",
                entity_id=blood_req.id,
                details=f"Approved {blood_req.request_reference}.",
                commit=True,
            )
            flash(f"Request {blood_req.request_reference} approved.", "success")

        elif action == "reserve":
            inv_id = request.form.get("inventory_id", type=int)
            ok, msg = reserve_inventory_for_request(
                blood_request=blood_req,
                blood_bank_id=bank.id,
                actor_user_id=current_user.id,
                inventory_id=inv_id,
            )
            flash(msg, "success" if ok else "danger")

        elif action == "fulfill":
            ok, msg = fulfill_request(blood_req, current_user.id)
            flash(msg, "success" if ok else "danger")

        elif action == "reject":
            reason = (request.form.get("reason") or "Unable to fulfill at this time.").strip()
            ok, msg = release_reservation_for_request(
                blood_request=blood_req,
                actor_user_id=current_user.id,
                new_status="Rejected",
                reason=reason,
            )
            flash(msg, "warning" if ok else "danger")

        elif action == "cancel":
            reason = (request.form.get("reason") or "Cancelled by blood bank staff.").strip()
            ok, msg = release_reservation_for_request(
                blood_request=blood_req,
                actor_user_id=current_user.id,
                new_status="Cancelled",
                reason=reason,
            )
            flash(msg, "warning" if ok else "danger")

        return redirect(url_for("blood_bank.requests_list"))

    status_filter = (request.args.get("status") or "").strip()
    query = BloodRequest.query.filter(
        db.or_(
            BloodRequest.blood_bank_id == bank.id,
            BloodRequest.blood_bank_id.is_(None),
        )
    )
    if status_filter:
        query = query.filter_by(status=status_filter)

    requests_all = query.order_by(BloodRequest.created_at.desc()).all()

    # Available stock totals per (blood_group, component_type) for quick reserve UI
    available_map = {}
    for inv in BloodInventory.query.filter_by(blood_bank_id=bank.id).all():
        if inv.status != "unavailable" and inv.expiry_date >= date.today():
            key = (inv.blood_group, inv.component_type)
            available_map[key] = available_map.get(key, 0) + inv.available_units

    return render_template(
        "blood_bank/requests.html",
        bank=bank,
        requests_list=requests_all,
        available_map=available_map,
        status_filter=status_filter,
    )
