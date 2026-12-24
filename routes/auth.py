import re
import time
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import (
    BLOOD_GROUPS,
    PUNE_LOCALITIES,
    BloodBank,
    DonorProfile,
    Hospital,
    User,
    utcnow,
)
from services.notification_service import create_notification, log_audit

auth_bp = Blueprint("auth", __name__)

# Simple in-memory login rate limiter: {(ip, email): [attempt_timestamps]}
_failed_login_attempts: dict[tuple[str, str], list[float]] = {}

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clear_rate_limit_state() -> None:
    """Helper used in tests to reset login rate-limit state."""
    _failed_login_attempts.clear()


def _is_rate_limited(ip: str, email: str) -> tuple[bool, int]:
    max_attempts = current_app.config.get("LOGIN_MAX_ATTEMPTS", 5)
    window = current_app.config.get("LOGIN_LOCKOUT_SECONDS", 300)
    now = time.time()
    key = (ip or "local", (email or "").lower())
    attempts = [ts for ts in _failed_login_attempts.get(key, []) if now - ts < window]
    _failed_login_attempts[key] = attempts
    if len(attempts) >= max_attempts:
        retry_after = int(window - (now - attempts[0]))
        return True, max(1, retry_after)
    return False, 0


def _record_failed_login(ip: str, email: str) -> None:
    key = (ip or "local", (email or "").lower())
    _failed_login_attempts.setdefault(key, []).append(time.time())


def _reset_failed_login(ip: str, email: str) -> None:
    key = (ip or "local", (email or "").lower())
    _failed_login_attempts.pop(key, None)


def role_required(*allowed_roles):
    """Ensure user is authenticated, active, approved (for institutions), and has the right role."""

    def decorator(view_fn):
        @wraps(view_fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in allowed_roles:
                abort(403)
            if current_user.account_status != "active":
                logout_user()
                flash(
                    "Your account is not active. Please contact the administrator.",
                    "warning",
                )
                return redirect(url_for("auth.login"))
            if current_user.role == "blood_bank":
                if not current_user.blood_bank or current_user.blood_bank.verification_status != "approved":
                    abort(403)
            if current_user.role == "hospital":
                if not current_user.hospital or current_user.hospital.verification_status != "approved":
                    abort(403)
            return view_fn(*args, **kwargs)

        return wrapped

    return decorator


def _safe_next_url(next_url: str | None) -> str | None:
    if not next_url:
        return None
    if next_url.startswith("/") and not next_url.startswith("//") and "\\" not in next_url:
        return next_url
    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(current_user.get_dashboard_endpoint()))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        remember = request.form.get("remember") == "on"
        client_ip = request.remote_addr or "local"

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("auth/login.html", email=email), 400

        limited, retry_after = _is_rate_limited(client_ip, email)
        if limited:
            flash(
                f"Too many failed login attempts. Please wait {retry_after} seconds before trying again.",
                "danger",
            )
            return render_template("auth/login.html", email=email), 429

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            _record_failed_login(client_ip, email)
            log_audit(
                user_id=user.id if user else None,
                action="LOGIN_FAILED",
                entity_type="user",
                entity_id=user.id if user else None,
                details=f"Failed login attempt for {email}",
                commit=True,
            )
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email), 401

        if user.account_status == "pending":
            flash(
                "Your institutional registration application is pending administrator approval.",
                "warning",
            )
            return render_template("auth/login.html", email=email), 403

        if user.account_status == "rejected":
            flash(
                "Your registration application was rejected. Contact the administrator for details.",
                "danger",
            )
            return render_template("auth/login.html", email=email), 403

        if user.account_status == "suspended":
            flash("Your account has been suspended by the administrator.", "danger")
            return render_template("auth/login.html", email=email), 403

        _reset_failed_login(client_ip, email)
        login_user(user, remember=remember)
        log_audit(
            user_id=user.id,
            action="LOGIN_SUCCESS",
            entity_type="user",
            entity_id=user.id,
            details=f"Logged in as {user.role}.",
            commit=True,
        )
        flash(f"Welcome back, {user.full_name}!", "success")

        next_url = _safe_next_url(request.args.get("next"))
        return redirect(next_url or url_for(user.get_dashboard_endpoint()))

    return render_template("auth/login.html", email="")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(current_user.get_dashboard_endpoint()))

    selected_role = (request.args.get("role") or request.form.get("role") or "donor").strip().lower()
    if selected_role not in ("donor", "blood_bank", "hospital"):
        if request.method == "POST":
            flash("Invalid registration role selected. Administrator accounts cannot be registered publicly.", "danger")
            return (
                render_template(
                    "auth/register.html",
                    selected_role="donor",
                    blood_groups=BLOOD_GROUPS,
                    localities=PUNE_LOCALITIES,
                    form_data=request.form,
                ),
                400,
            )
        selected_role = "donor"

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""
        city = (request.form.get("city") or "Pune").strip()
        locality = (request.form.get("locality") or "").strip()

        errors = []
        if len(full_name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if not locality:
            errors.append("Please select or enter a locality.")

        if User.query.filter_by(email=email).first():
            errors.append("An account with this email address already exists.")

        if selected_role == "donor":
            blood_group = (request.form.get("blood_group") or "").strip()
            if blood_group not in BLOOD_GROUPS:
                errors.append("Please select a valid blood group.")
        else:
            institution_name = (request.form.get("institution_name") or "").strip()
            registration_reference = (request.form.get("registration_reference") or "").strip()
            institution_address = (request.form.get("institution_address") or "").strip()
            if len(institution_name) < 3:
                errors.append("Institution name is required.")
            if len(registration_reference) < 3:
                errors.append("A fictional/demo registration reference ID is required.")
            if len(institution_address) < 5:
                errors.append("Institution address is required.")
            if selected_role == "blood_bank" and BloodBank.query.filter_by(
                registration_reference=registration_reference
            ).first():
                errors.append("This blood bank registration reference is already registered.")
            if selected_role == "hospital" and Hospital.query.filter_by(
                registration_reference=registration_reference
            ).first():
                errors.append("This hospital registration reference is already registered.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "auth/register.html",
                    selected_role=selected_role,
                    blood_groups=BLOOD_GROUPS,
                    localities=PUNE_LOCALITIES,
                    form_data=request.form,
                ),
                400,
            )

        try:
            if selected_role == "donor":
                blood_group = request.form.get("blood_group").strip()
                notification_consent = request.form.get("notification_consent") == "on"
                user = User(
                    full_name=full_name,
                    email=email,
                    role="donor",
                    account_status="active",
                    created_at=utcnow(),
                )
                user.set_password(password)
                db.session.add(user)
                db.session.flush()

                profile = DonorProfile(
                    user_id=user.id,
                    blood_group=blood_group,
                    city=city,
                    locality=locality,
                    availability_status="available",
                    availability_updated_at=utcnow(),
                    notification_consent=notification_consent,
                    contact_preference="in_app",
                )
                db.session.add(profile)
                db.session.flush()

                create_notification(
                    user_id=user.id,
                    title="Welcome to BloodConnect!",
                    message=(
                        "Thank you for registering as a volunteer donor. "
                        "Keep your availability status updated to support verified blood requirements."
                    ),
                    category="account",
                    link="/donor/profile",
                )
                log_audit(
                    user_id=user.id,
                    action="DONOR_REGISTERED",
                    entity_type="user",
                    entity_id=user.id,
                    details=f"Registered donor ({blood_group}, {locality}).",
                )
                db.session.commit()
                login_user(user)
                flash("Registration successful! Welcome to your Donor Portal.", "success")
                return redirect(url_for("donor.dashboard"))

            # Institutional applications require administrator approval
            institution_name = request.form.get("institution_name").strip()
            registration_reference = request.form.get("registration_reference").strip()
            institution_address = request.form.get("institution_address").strip()

            user = User(
                full_name=full_name,
                email=email,
                role=selected_role,
                account_status="pending",
                created_at=utcnow(),
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()

            if selected_role == "blood_bank":
                inst = BloodBank(
                    user_id=user.id,
                    institution_name=institution_name,
                    registration_reference=registration_reference,
                    city=city,
                    locality=locality,
                    institution_address=institution_address,
                    verification_status="pending",
                    created_at=utcnow(),
                )
                label = "Blood Bank"
            else:
                inst = Hospital(
                    user_id=user.id,
                    hospital_name=institution_name,
                    registration_reference=registration_reference,
                    city=city,
                    locality=locality,
                    institution_address=institution_address,
                    verification_status="pending",
                    created_at=utcnow(),
                )
                label = "Hospital"

            db.session.add(inst)
            db.session.flush()

            # Notify administrators
            admins = User.query.filter_by(role="admin", account_status="active").all()
            for admin in admins:
                create_notification(
                    user_id=admin.id,
                    title=f"New {label} Application",
                    message=(
                        f"{institution_name} ({registration_reference}, {locality}) "
                        f"submitted a registration application awaiting approval."
                    ),
                    category="account",
                    link="/admin/institutions",
                )

            log_audit(
                user_id=user.id,
                action=f"{selected_role.upper()}_APPLICATION_SUBMITTED",
                entity_type=selected_role,
                entity_id=inst.id,
                details=f"Submitted pending application for {institution_name} ({registration_reference}).",
            )
            db.session.commit()
            flash(
                f"Your {label} application has been submitted! An administrator must approve it before you can sign in.",
                "success",
            )
            return redirect(url_for("auth.login"))
        except IntegrityError:
            db.session.rollback()
            flash("A user or institution with those details already exists.", "danger")
            return (
                render_template(
                    "auth/register.html",
                    selected_role=selected_role,
                    blood_groups=BLOOD_GROUPS,
                    localities=PUNE_LOCALITIES,
                    form_data=request.form,
                ),
                409,
            )

    return render_template(
        "auth/register.html",
        selected_role=selected_role,
        blood_groups=BLOOD_GROUPS,
        localities=PUNE_LOCALITIES,
        form_data={},
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    uid = current_user.id
    role = current_user.role
    logout_user()
    log_audit(
        user_id=uid,
        action="LOGOUT",
        entity_type="user",
        entity_id=uid,
        details=f"User ({role}) logged out.",
        commit=True,
    )
    flash("You have been safely logged out.", "info")
    return redirect(url_for("public.index"))
