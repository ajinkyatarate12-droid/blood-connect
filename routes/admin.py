import csv
import io
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, Response, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import (
    BLOOD_GROUPS,
    REQUEST_STATUSES,
    AuditLog,
    BloodBank,
    BloodInventory,
    BloodRequest,
    CreditTransaction,
    Donation,
    DonorProfile,
    Hospital,
    User,
)
from routes.auth import role_required
from services.notification_service import create_notification, log_audit

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    stats = {
        "donors": DonorProfile.query.count(),
        "blood_banks": BloodBank.query.filter_by(verification_status="approved").count(),
        "pending_banks": BloodBank.query.filter_by(verification_status="pending").count(),
        "hospitals": Hospital.query.filter_by(verification_status="approved").count(),
        "pending_hospitals": Hospital.query.filter_by(verification_status="pending").count(),
        "total_inventory": int(
            db.session.query(db.func.coalesce(db.func.sum(BloodInventory.available_units), 0))
            .filter(BloodInventory.status != "unavailable", BloodInventory.expiry_date >= date.today())
            .scalar()
            or 0
        ),
        "total_requests": BloodRequest.query.count(),
        "fulfilled_requests": BloodRequest.query.filter_by(status="Fulfilled").count(),
        "verified_donations": Donation.query.filter_by(verification_status="verified").count(),
        "credits_issued": int(
            db.session.query(db.func.coalesce(db.func.sum(CreditTransaction.credits), 0)).scalar()
            or 0
        ),
    }
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(8).all()
    pending_banks = BloodBank.query.filter_by(verification_status="pending").all()
    pending_hospitals = Hospital.query.filter_by(verification_status="pending").all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_logs=recent_logs,
        pending_banks=pending_banks,
        pending_hospitals=pending_hospitals,
    )


@admin_bp.route("/api/analytics")
@role_required("admin")
def api_analytics():
    """Return live SQLite-backed datasets for Chart.js visualizations."""
    # 1. Blood group-wise inventory
    inv_by_group = []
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
        inv_by_group.append(int(total or 0))

    # 2. Monthly verified donations (last 6 months)
    now = datetime.now(timezone.utc)
    month_labels = []
    month_keys = []
    for offset in range(5, -1, -1):
        y = now.year
        m = now.month - offset
        while m <= 0:
            m += 12
            y -= 1
        d = date(y, m, 1)
        month_labels.append(d.strftime("%b %Y"))
        month_keys.append((y, m))

    donations = Donation.query.filter_by(verification_status="verified").all()
    don_counts = Counter((d.donation_date.year, d.donation_date.month) for d in donations)
    monthly_donations = [don_counts.get(k, 0) for k in month_keys]

    # 3. Request status distribution
    all_reqs = BloodRequest.query.all()
    req_status_counts = Counter(r.status for r in all_reqs)
    status_labels = list(REQUEST_STATUSES)
    status_values = [req_status_counts.get(s, 0) for s in status_labels]

    # 4. Blood group-wise demand (units requested)
    demand_by_group = Counter()
    for r in all_reqs:
        demand_by_group[r.blood_group] += r.units_required
    demand_values = [demand_by_group.get(bg, 0) for bg in BLOOD_GROUPS]

    # 5. User registration trends (last 6 months)
    users = User.query.all()
    user_counts = Counter((u.created_at.year, u.created_at.month) for u in users if u.created_at)
    reg_trends = [user_counts.get(k, 0) for k in month_keys]

    return jsonify(
        {
            "blood_groups": list(BLOOD_GROUPS),
            "inventory_by_group": inv_by_group,
            "demand_by_group": demand_values,
            "month_labels": month_labels,
            "monthly_donations": monthly_donations,
            "registration_trends": reg_trends,
            "status_labels": status_labels,
            "status_values": status_values,
        }
    )


@admin_bp.route("/users", methods=["GET", "POST"])
@role_required("admin")
def users():
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        action = (request.form.get("action") or "").strip()
        target = db.session.get(User, user_id)
        if not target:
            abort(404)
        if target.id == current_user.id:
            flash("You cannot suspend your own administrator account.", "danger")
            return redirect(url_for("admin.users"))

        if action == "suspend":
            target.account_status = "suspended"
            log_audit(
                current_user.id,
                "USER_SUSPENDED",
                "user",
                target.id,
                f"Suspended account {target.email}.",
                commit=True,
            )
            flash(f"Account {target.email} suspended.", "warning")
        elif action == "activate":
            target.account_status = "active"
            if target.blood_bank and target.blood_bank.verification_status == "suspended":
                target.blood_bank.verification_status = "approved"
            if target.hospital and target.hospital.verification_status == "suspended":
                target.hospital.verification_status = "approved"
            log_audit(
                current_user.id,
                "USER_ACTIVATED",
                "user",
                target.id,
                f"Activated account {target.email}.",
                commit=True,
            )
            flash(f"Account {target.email} activated.", "success")
        return redirect(url_for("admin.users"))

    role_filter = (request.args.get("role") or "").strip()
    query = User.query
    if role_filter in ("donor", "blood_bank", "hospital", "admin"):
        query = query.filter_by(role=role_filter)
    users_list = query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users_list, role_filter=role_filter)


@admin_bp.route("/institutions", methods=["GET", "POST"])
@role_required("admin")
def institutions():
    if request.method == "POST":
        inst_type = request.form.get("inst_type", "")
        inst_id = request.form.get("inst_id", type=int)
        action = request.form.get("action", "")

        if inst_type == "blood_bank":
            inst = db.session.get(BloodBank, inst_id)
            label = inst.institution_name if inst else ""
        elif inst_type == "hospital":
            inst = db.session.get(Hospital, inst_id)
            label = inst.hospital_name if inst else ""
        else:
            abort(400)

        if not inst:
            abort(404)

        if action == "approve":
            inst.verification_status = "approved"
            inst.user.account_status = "active"
            create_notification(
                user_id=inst.user_id,
                title="Institutional Account Approved!",
                message=(
                    f"Congratulations! {label} has been approved by the BloodConnect administrator. "
                    "You can now log in and access your portal."
                ),
                category="account",
                link="/login",
            )
            log_audit(
                current_user.id,
                f"{inst_type.upper()}_APPROVED",
                inst_type,
                inst.id,
                f"Approved {label} ({inst.registration_reference}).",
                commit=True,
            )
            flash(f"{label} approved and activated.", "success")
        elif action == "reject":
            inst.verification_status = "rejected"
            inst.user.account_status = "rejected"
            create_notification(
                user_id=inst.user_id,
                title="Application Status Update",
                message=f"Your registration application for {label} was rejected by the administrator.",
                category="account",
            )
            log_audit(
                current_user.id,
                f"{inst_type.upper()}_REJECTED",
                inst_type,
                inst.id,
                f"Rejected {label} ({inst.registration_reference}).",
                commit=True,
            )
            flash(f"{label} application rejected.", "warning")
        elif action == "suspend":
            inst.verification_status = "suspended"
            inst.user.account_status = "suspended"
            log_audit(
                current_user.id,
                f"{inst_type.upper()}_SUSPENDED",
                inst_type,
                inst.id,
                f"Suspended {label}.",
                commit=True,
            )
            flash(f"{label} suspended.", "warning")

        return redirect(url_for("admin.institutions"))

    blood_banks = BloodBank.query.order_by(BloodBank.created_at.desc()).all()
    hospitals = Hospital.query.order_by(Hospital.created_at.desc()).all()
    return render_template(
        "admin/institutions.html",
        blood_banks=blood_banks,
        hospitals=hospitals,
    )


@admin_bp.route("/inventory")
@role_required("admin")
def inventory():
    items = (
        BloodInventory.query.join(BloodBank, BloodInventory.blood_bank_id == BloodBank.id)
        .order_by(BloodInventory.updated_at.desc())
        .all()
    )
    requests_all = BloodRequest.query.order_by(BloodRequest.created_at.desc()).limit(25).all()
    return render_template(
        "admin/inventory.html",
        inventory_items=items,
        blood_requests=requests_all,
        today=date.today(),
    )


@admin_bp.route("/reports")
@role_required("admin")
def reports():
    donations = Donation.query.order_by(Donation.created_at.desc()).all()
    transactions = CreditTransaction.query.order_by(CreditTransaction.created_at.desc()).all()
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(60).all()
    return render_template(
        "admin/reports.html",
        donations=donations,
        transactions=transactions,
        audit_logs=audit_logs,
    )


@admin_bp.route("/reports/export-csv")
@role_required("admin")
def export_csv():
    """Generate a downloadable CSV demonstration report of blood requests."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Request Reference",
            "Hospital",
            "Blood Bank",
            "Blood Group",
            "Component",
            "Units",
            "Urgency",
            "Status",
            "Level",
            "Required Date",
        ]
    )
    for req in BloodRequest.query.order_by(BloodRequest.created_at.desc()).all():
        writer.writerow(
            [
                req.request_reference,
                req.hospital.hospital_name if req.hospital else "",
                req.blood_bank.institution_name if req.blood_bank else "Unassigned (Level 2)",
                req.blood_group,
                req.component_type,
                req.units_required,
                req.urgency,
                req.status,
                req.level_used,
                req.required_date.isoformat() if req.required_date else "",
            ]
        )

    log_audit(
        current_user.id,
        "REPORT_EXPORTED",
        "report",
        details="Exported demonstration blood requests CSV report.",
        commit=True,
    )
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=bloodconnect_demo_requests_report.csv"
        },
    )
