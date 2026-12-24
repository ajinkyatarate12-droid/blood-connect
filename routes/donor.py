from flask import Blueprint, abort, flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import (
    AVAILABILITY_LABELS,
    AVAILABILITY_STATUSES,
    BLOOD_GROUPS,
    PUNE_LOCALITIES,
    BloodRequest,
    CreditTransaction,
    Donation,
    DonorResponse,
    Notification,
    utcnow,
)
from routes.auth import role_required
from services.notification_service import create_notification, log_audit

donor_bp = Blueprint("donor", __name__, url_prefix="/donor")


@donor_bp.route("/dashboard")
@role_required("donor")
def dashboard():
    profile = current_user.donor_profile
    total_credits = profile.total_credits
    verified_donations = profile.verified_donations_count
    recent_donations = (
        Donation.query.filter_by(donor_id=profile.id)
        .order_by(Donation.donation_date.desc())
        .limit(5)
        .all()
    )
    recent_notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    matching_open_requests = (
        BloodRequest.query.filter(
            BloodRequest.blood_group == profile.blood_group,
            BloodRequest.status.in_(["Pending", "Under Review", "Approved"]),
        )
        .order_by(BloodRequest.created_at.desc())
        .limit(5)
        .all()
    )
    responses_map = {
        r.request_id: r.response_status
        for r in DonorResponse.query.filter_by(donor_id=profile.id).all()
    }
    return render_template(
        "donor/dashboard.html",
        profile=profile,
        total_credits=total_credits,
        verified_donations=verified_donations,
        recent_donations=recent_donations,
        recent_notifications=recent_notifications,
        matching_open_requests=matching_open_requests,
        responses_map=responses_map,
        availability_labels=AVAILABILITY_LABELS,
    )


@donor_bp.route("/profile", methods=["GET", "POST"])
@role_required("donor")
def profile():
    donor_profile = current_user.donor_profile

    if request.method == "POST":
        action = request.form.get("action", "profile")

        if action == "quick_availability":
            new_status = request.form.get("availability_status", "").strip()
            if new_status not in AVAILABILITY_STATUSES:
                flash("Invalid availability status selected.", "danger")
                return redirect(url_for("donor.profile"))
            donor_profile.availability_status = new_status
            donor_profile.availability_updated_at = utcnow()
            log_audit(
                user_id=current_user.id,
                action="AVAILABILITY_UPDATED",
                entity_type="donor_profile",
                entity_id=donor_profile.id,
                details=f"Confirmed availability status: {new_status}",
                commit=True,
            )
            flash("Availability status confirmed and timestamp updated.", "success")
            return redirect(request.referrer or url_for("donor.profile"))

        full_name = (request.form.get("full_name") or "").strip()
        blood_group = (request.form.get("blood_group") or "").strip()
        city = (request.form.get("city") or "Pune").strip()
        locality = (request.form.get("locality") or "").strip()
        availability_status = (request.form.get("availability_status") or "").strip()
        contact_preference = (request.form.get("contact_preference") or "in_app").strip()
        notification_consent = request.form.get("notification_consent") == "on"

        if len(full_name) < 2 or blood_group not in BLOOD_GROUPS or not locality:
            flash("Please provide valid name, blood group, and locality.", "danger")
            return redirect(url_for("donor.profile"))

        if availability_status not in AVAILABILITY_STATUSES:
            availability_status = donor_profile.availability_status

        if contact_preference not in ("in_app", "email_future", "no_contact"):
            contact_preference = "in_app"

        current_user.full_name = full_name
        donor_profile.blood_group = blood_group
        donor_profile.city = city
        donor_profile.locality = locality
        donor_profile.availability_status = availability_status
        donor_profile.availability_updated_at = utcnow()
        donor_profile.contact_preference = contact_preference
        donor_profile.notification_consent = notification_consent

        log_audit(
            user_id=current_user.id,
            action="DONOR_PROFILE_UPDATED",
            entity_type="donor_profile",
            entity_id=donor_profile.id,
            details=f"Updated profile ({blood_group}, {locality}, {availability_status}).",
            commit=True,
        )
        flash("Your donor profile and availability preferences have been saved.", "success")
        return redirect(url_for("donor.profile"))

    return render_template(
        "donor/profile.html",
        profile=donor_profile,
        blood_groups=BLOOD_GROUPS,
        localities=PUNE_LOCALITIES,
        availability_labels=AVAILABILITY_LABELS,
    )


@donor_bp.route("/requests")
@role_required("donor")
def requests_list():
    profile = current_user.donor_profile
    # Show verified requests matching the donor's exact blood group (prioritizing locality & city)
    requests_q = (
        BloodRequest.query.filter(
            BloodRequest.blood_group == profile.blood_group,
            BloodRequest.status.in_(["Pending", "Under Review", "Approved", "Reserved", "Fulfilled"]),
        )
        .order_by(BloodRequest.created_at.desc())
        .all()
    )

    def _sort_key(req):
        same_loc = 1 if req.locality.lower() == profile.locality.lower() else 0
        same_city = 1 if req.city.lower() == profile.city.lower() else 0
        is_level2 = 1 if req.level_used == "level_2" else 0
        is_open = 1 if req.status in ("Pending", "Under Review", "Approved") else 0
        return (is_open, is_level2, same_loc, same_city, req.created_at)

    requests_q.sort(key=_sort_key, reverse=True)
    responses = {
        r.request_id: r for r in DonorResponse.query.filter_by(donor_id=profile.id).all()
    }
    return render_template(
        "donor/requests.html",
        profile=profile,
        blood_requests=requests_q,
        responses=responses,
    )


@donor_bp.route("/requests/<int:request_id>/respond", methods=["POST"])
@role_required("donor")
def respond_request(request_id: int):
    profile = current_user.donor_profile
    blood_req = db.session.get(BloodRequest, request_id)
    if not blood_req:
        abort(404)

    if blood_req.blood_group != profile.blood_group:
        flash("You can only respond to requests matching your registered blood group.", "danger")
        return redirect(url_for("donor.requests_list"))

    if blood_req.status in ("Fulfilled", "Cancelled", "Rejected"):
        flash("This request is already closed.", "warning")
        return redirect(url_for("donor.requests_list"))

    response_status = (request.form.get("response_status") or "").strip().lower()
    if response_status not in ("willing", "declined"):
        flash("Invalid response choice.", "danger")
        return redirect(url_for("donor.requests_list"))

    existing = DonorResponse.query.filter_by(
        donor_id=profile.id, request_id=blood_req.id
    ).first()
    if existing:
        existing.response_status = response_status
        existing.responded_at = utcnow()
    else:
        reasons = ["Exact blood group match"]
        score = 50.0
        if blood_req.locality.lower() == profile.locality.lower():
            reasons.append(f"Same locality ({profile.locality})")
            score += 30.0
        elif blood_req.city.lower() == profile.city.lower():
            reasons.append(f"Same city ({profile.city})")
            score += 15.0
        if profile.notification_consent:
            score += 20.0
        db.session.add(
            DonorResponse(
                donor_id=profile.id,
                request_id=blood_req.id,
                response_status=response_status,
                match_score=min(100.0, score),
                match_reasons=", ".join(reasons),
                responded_at=utcnow(),
            )
        )

    # Notify hospital and assigned blood bank (privacy-safe: no donor email/address!)
    donor_code = f"Donor #{profile.id:03d}"
    status_text = (
        "expressed willingness to be screened at a licensed blood bank"
        if response_status == "willing"
        else "declined to respond to this requirement"
    )
    if blood_req.hospital and blood_req.hospital.user_id:
        create_notification(
            user_id=blood_req.hospital.user_id,
            title=f"Donor Response ({blood_req.request_reference})",
            message=(
                f"{donor_code} ({profile.blood_group}, {profile.locality}) has {status_text}. "
                "Note: A donor response is not a confirmed donation or guaranteed supply."
            ),
            category="request",
            link="/hospital/requests",
        )
    if blood_req.blood_bank and blood_req.blood_bank.user_id:
        create_notification(
            user_id=blood_req.blood_bank.user_id,
            title=f"Donor Response ({blood_req.request_reference})",
            message=f"{donor_code} ({profile.blood_group}, {profile.locality}) {status_text}.",
            category="request",
            link="/blood-bank/requests",
        )

    log_audit(
        user_id=current_user.id,
        action=f"DONOR_RESPONSE_{response_status.upper()}",
        entity_type="blood_request",
        entity_id=blood_req.id,
        details=f"{donor_code} responded '{response_status}' for {blood_req.request_reference}.",
        commit=True,
    )
    flash(
        (
            "Thank you for expressing willingness to help! Remember that medical eligibility "
            "and screening are always performed exclusively by licensed blood bank staff."
            if response_status == "willing"
            else "Your response has been recorded. Thank you for keeping us updated."
        ),
        "success" if response_status == "willing" else "info",
    )
    return redirect(url_for("donor.requests_list"))


@donor_bp.route("/donations")
@role_required("donor")
def donations():
    profile = current_user.donor_profile
    items = (
        Donation.query.filter_by(donor_id=profile.id)
        .order_by(Donation.donation_date.desc())
        .all()
    )
    return render_template("donor/donations.html", profile=profile, donations=items)


@donor_bp.route("/lifecredits")
@role_required("donor")
def lifecredits():
    profile = current_user.donor_profile
    transactions = (
        CreditTransaction.query.filter_by(donor_id=profile.id)
        .order_by(CreditTransaction.created_at.desc())
        .all()
    )
    total_credits = sum(tx.credits for tx in transactions)
    return render_template(
        "donor/lifecredits.html",
        profile=profile,
        transactions=transactions,
        total_credits=total_credits,
    )


@donor_bp.route("/certificate/<int:tx_id>")
@role_required("donor")
def download_certificate(tx_id: int):
    profile = current_user.donor_profile
    tx = CreditTransaction.query.filter_by(id=tx_id, donor_id=profile.id).first()
    if not tx:
        abort(404)

    html = render_template(
        "donor/certificate.html",
        tx=tx,
        donor=profile,
        user=current_user,
        donation=tx.donation,
        blood_bank=tx.donation.blood_bank if tx.donation else None,
    )
    if request.args.get("download") == "1":
        response = make_response(html)
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        response.headers["Content-Disposition"] = (
            f'attachment; filename="BloodConnect_Certificate_{tx.certificate_code}.html"'
        )
        return response
    return html
