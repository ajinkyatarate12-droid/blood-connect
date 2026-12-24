from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db, login_manager

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")

COMPONENT_TYPES = (
    "Whole Blood",
    "Packed Red Blood Cells (PRBC)",
    "Platelets",
    "Plasma",
)

PUNE_LOCALITIES = (
    "Kothrud",
    "Bibwewadi",
    "Kondhwa",
    "Hadapsar",
    "Shivajinagar",
    "Pimpri",
    "Chinchwad",
    "Viman Nagar",
    "Aundh",
    "Deccan",
)

REQUEST_STATUSES = (
    "Pending",
    "Under Review",
    "Approved",
    "Reserved",
    "Fulfilled",
    "Rejected",
    "Cancelled",
)

URGENCY_LEVELS = ("routine", "urgent", "emergency")

AVAILABILITY_STATUSES = (
    "available",
    "temporarily_unavailable",
    "not_accepting",
)

AVAILABILITY_LABELS = {
    "available": "Available",
    "temporarily_unavailable": "Temporarily Unavailable",
    "not_accepting": "Not Accepting Requests",
}


def utcnow():
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(30), nullable=False, index=True)
    account_status = db.Column(db.String(30), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    donor_profile = db.relationship(
        "DonorProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    blood_bank = db.relationship(
        "BloodBank", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    hospital = db.relationship(
        "Hospital", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", lazy="dynamic", cascade="all, delete-orphan"
    )
    audit_logs = db.relationship("AuditLog", back_populates="user", lazy="dynamic")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active_account(self) -> bool:
        return self.account_status == "active"

    def get_dashboard_endpoint(self) -> str:
        mapping = {
            "donor": "donor.dashboard",
            "blood_bank": "blood_bank.dashboard",
            "hospital": "hospital.dashboard",
            "admin": "admin.dashboard",
        }
        return mapping.get(self.role, "public.index")

    @property
    def role_label(self) -> str:
        labels = {
            "donor": "Donor",
            "blood_bank": "Blood Bank",
            "hospital": "Hospital",
            "admin": "Administrator",
        }
        return labels.get(self.role, self.role.title())

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class DonorProfile(db.Model):
    __tablename__ = "donor_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    blood_group = db.Column(db.String(5), nullable=False, index=True)
    city = db.Column(db.String(80), nullable=False, default="Pune", index=True)
    locality = db.Column(db.String(80), nullable=False, index=True)
    availability_status = db.Column(
        db.String(30), nullable=False, default="available", index=True
    )
    availability_updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow
    )
    notification_consent = db.Column(db.Boolean, nullable=False, default=True)
    contact_preference = db.Column(db.String(40), nullable=False, default="in_app")

    user = db.relationship("User", back_populates="donor_profile")
    donations = db.relationship(
        "Donation", back_populates="donor", lazy="dynamic", cascade="all, delete-orphan"
    )
    responses = db.relationship(
        "DonorResponse", back_populates="donor", lazy="dynamic", cascade="all, delete-orphan"
    )
    credit_transactions = db.relationship(
        "CreditTransaction",
        back_populates="donor",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    @property
    def total_credits(self) -> int:
        total = (
            db.session.query(db.func.coalesce(db.func.sum(CreditTransaction.credits), 0))
            .filter(CreditTransaction.donor_id == self.id)
            .scalar()
        )
        return int(total or 0)

    @property
    def verified_donations_count(self) -> int:
        return self.donations.filter_by(verification_status="verified").count()

    @property
    def availability_label(self) -> str:
        return AVAILABILITY_LABELS.get(self.availability_status, self.availability_status)


class BloodBank(db.Model):
    __tablename__ = "blood_banks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    institution_name = db.Column(db.String(160), nullable=False)
    registration_reference = db.Column(db.String(80), unique=True, nullable=False)
    city = db.Column(db.String(80), nullable=False, default="Pune", index=True)
    locality = db.Column(db.String(80), nullable=False, index=True)
    institution_address = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    verification_status = db.Column(
        db.String(30), nullable=False, default="pending", index=True
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="blood_bank")
    inventory_items = db.relationship(
        "BloodInventory",
        back_populates="blood_bank",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    donations = db.relationship("Donation", back_populates="blood_bank", lazy="dynamic")
    blood_requests = db.relationship("BloodRequest", back_populates="blood_bank", lazy="dynamic")


class Hospital(db.Model):
    __tablename__ = "hospitals"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    hospital_name = db.Column(db.String(160), nullable=False)
    registration_reference = db.Column(db.String(80), unique=True, nullable=False)
    city = db.Column(db.String(80), nullable=False, default="Pune", index=True)
    locality = db.Column(db.String(80), nullable=False, index=True)
    institution_address = db.Column(db.String(255), nullable=False)
    verification_status = db.Column(
        db.String(30), nullable=False, default="pending", index=True
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="hospital")
    blood_requests = db.relationship("BloodRequest", back_populates="hospital", lazy="dynamic")


class BloodInventory(db.Model):
    __tablename__ = "blood_inventory"
    __table_args__ = (
        CheckConstraint("available_units >= 0", name="ck_inventory_available_nonneg"),
        CheckConstraint("reserved_units >= 0", name="ck_inventory_reserved_nonneg"),
    )

    id = db.Column(db.Integer, primary_key=True)
    blood_bank_id = db.Column(
        db.Integer, db.ForeignKey("blood_banks.id"), nullable=False, index=True
    )
    blood_group = db.Column(db.String(5), nullable=False, index=True)
    component_type = db.Column(db.String(60), nullable=False, index=True)
    available_units = db.Column(db.Integer, nullable=False, default=0)
    reserved_units = db.Column(db.Integer, nullable=False, default=0)
    collection_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="available", index=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    blood_bank = db.relationship("BloodBank", back_populates="inventory_items")
    reservations = db.relationship(
        "InventoryReservation", back_populates="inventory", lazy="dynamic"
    )

    @property
    def inventory_code(self) -> str:
        return f"INV-{self.id:04d}"


class Donation(db.Model):
    __tablename__ = "donations"

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(
        db.Integer, db.ForeignKey("donor_profiles.id"), nullable=False, index=True
    )
    blood_bank_id = db.Column(
        db.Integer, db.ForeignKey("blood_banks.id"), nullable=False, index=True
    )
    donation_reference = db.Column(db.String(64), unique=True, nullable=False, index=True)
    donation_date = db.Column(db.Date, nullable=False)
    verification_status = db.Column(
        db.String(30), nullable=False, default="pending", index=True
    )
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    donor = db.relationship("DonorProfile", back_populates="donations")
    blood_bank = db.relationship("BloodBank", back_populates="donations")
    credit_transaction = db.relationship(
        "CreditTransaction", back_populates="donation", uselist=False
    )


class BloodRequest(db.Model):
    __tablename__ = "blood_requests"
    __table_args__ = (
        CheckConstraint("units_required > 0", name="ck_request_units_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    hospital_id = db.Column(
        db.Integer, db.ForeignKey("hospitals.id"), nullable=False, index=True
    )
    blood_bank_id = db.Column(
        db.Integer, db.ForeignKey("blood_banks.id"), nullable=True, index=True
    )
    request_reference = db.Column(db.String(64), unique=True, nullable=False, index=True)
    patient_reference = db.Column(db.String(64), nullable=False, default="PT-DEMO-001")
    blood_group = db.Column(db.String(5), nullable=False, index=True)
    component_type = db.Column(db.String(60), nullable=False)
    units_required = db.Column(db.Integer, nullable=False)
    urgency = db.Column(db.String(20), nullable=False, default="urgent", index=True)
    status = db.Column(db.String(30), nullable=False, default="Pending", index=True)
    required_date = db.Column(db.Date, nullable=False)
    city = db.Column(db.String(80), nullable=False, default="Pune", index=True)
    locality = db.Column(db.String(80), nullable=False, default="Shivajinagar")
    notes = db.Column(db.String(500), nullable=True)
    level_used = db.Column(db.String(20), nullable=False, default="level_1")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    hospital = db.relationship("Hospital", back_populates="blood_requests")
    blood_bank = db.relationship("BloodBank", back_populates="blood_requests")
    reservations = db.relationship(
        "InventoryReservation",
        back_populates="request",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    donor_responses = db.relationship(
        "DonorResponse",
        back_populates="request",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )


class InventoryReservation(db.Model):
    __tablename__ = "inventory_reservations"
    __table_args__ = (
        CheckConstraint("reserved_units > 0", name="ck_reservation_units_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(
        db.Integer, db.ForeignKey("blood_requests.id"), nullable=False, index=True
    )
    inventory_id = db.Column(
        db.Integer, db.ForeignKey("blood_inventory.id"), nullable=False, index=True
    )
    reserved_units = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    request = db.relationship("BloodRequest", back_populates="reservations")
    inventory = db.relationship("BloodInventory", back_populates="reservations")


class DonorResponse(db.Model):
    __tablename__ = "donor_responses"
    __table_args__ = (
        UniqueConstraint("donor_id", "request_id", name="uq_donor_request_response"),
    )

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(
        db.Integer, db.ForeignKey("donor_profiles.id"), nullable=False, index=True
    )
    request_id = db.Column(
        db.Integer, db.ForeignKey("blood_requests.id"), nullable=False, index=True
    )
    response_status = db.Column(db.String(20), nullable=False, index=True)
    match_score = db.Column(db.Float, nullable=True)
    match_reasons = db.Column(db.String(255), nullable=True)
    responded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    donor = db.relationship("DonorProfile", back_populates="responses")
    request = db.relationship("BloodRequest", back_populates="donor_responses")


class CreditTransaction(db.Model):
    __tablename__ = "credit_transactions"
    __table_args__ = (
        UniqueConstraint("donation_id", name="uq_credit_single_donation"),
        CheckConstraint("credits > 0", name="ck_credit_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(
        db.Integer, db.ForeignKey("donor_profiles.id"), nullable=False, index=True
    )
    donation_id = db.Column(
        db.Integer, db.ForeignKey("donations.id"), unique=True, nullable=False
    )
    credits = db.Column(db.Integer, nullable=False, default=100)
    description = db.Column(db.String(255), nullable=False)
    certificate_code = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    donor = db.relationship("DonorProfile", back_populates="credit_transactions")
    donation = db.relationship("Donation", back_populates="credit_transaction")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    category = db.Column(db.String(30), nullable=False, default="system")
    link = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    entity_type = db.Column(db.String(60), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="audit_logs")


class ContactMessage(db.Model):
    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    subject = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
