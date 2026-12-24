from datetime import date

from extensions import db
from models import BloodInventory, BloodRequest, InventoryReservation, utcnow
from services.notification_service import create_notification, log_audit


def derive_inventory_status(available_units: int, expiry_date: date, current_status: str = None) -> str:
    """Derive non-clinical operational status tag from stock count and staff-entered expiry date."""
    if current_status == "unavailable":
        return "unavailable"
    if expiry_date and expiry_date < date.today():
        return "expired"
    if available_units <= 0:
        return "depleted"
    if available_units <= 3:
        return "low_stock"
    return "available"


def add_inventory_record(
    blood_bank_id: int,
    blood_group: str,
    component_type: str,
    available_units: int,
    collection_date: date,
    expiry_date: date,
    actor_user_id: int,
    status: str = "available",
) -> tuple[BloodInventory | None, str]:
    if available_units < 0:
        return None, "Available units cannot be negative."
    if expiry_date < collection_date:
        return None, "Staff-entered expiry date cannot be earlier than the collection date."

    derived_status = derive_inventory_status(available_units, expiry_date, status)
    item = BloodInventory(
        blood_bank_id=blood_bank_id,
        blood_group=blood_group,
        component_type=component_type,
        available_units=available_units,
        reserved_units=0,
        collection_date=collection_date,
        expiry_date=expiry_date,
        status=derived_status,
        updated_at=utcnow(),
    )
    try:
        db.session.add(item)
        db.session.flush()
        log_audit(
            user_id=actor_user_id,
            action="INVENTORY_ADDED",
            entity_type="blood_inventory",
            entity_id=item.id,
            details=(
                f"Added {available_units} units of {blood_group} ({component_type}), "
                f"status={derived_status}."
            ),
        )
        db.session.commit()
        return item, "Inventory record added successfully."
    except Exception as exc:
        db.session.rollback()
        return None, f"Could not add inventory record: {exc}"


def update_inventory_stock(
    item: BloodInventory,
    new_available_units: int,
    actor_user_id: int,
    new_status: str = None,
    new_expiry_date: date = None,
) -> tuple[bool, str]:
    if new_available_units < 0:
        return False, "Negative stock is not permitted."
    if new_expiry_date and new_expiry_date < item.collection_date:
        return False, "Expiry date cannot be earlier than the recorded collection date."

    old_units = item.available_units
    item.available_units = new_available_units
    if new_expiry_date:
        item.expiry_date = new_expiry_date

    requested_status = new_status if new_status in ("available", "unavailable") else None
    if requested_status == "unavailable":
        item.status = "unavailable"
    else:
        item.status = derive_inventory_status(item.available_units, item.expiry_date, "available")

    item.updated_at = utcnow()
    try:
        log_audit(
            user_id=actor_user_id,
            action="INVENTORY_UPDATED",
            entity_type="blood_inventory",
            entity_id=item.id,
            details=(
                f"Updated {item.inventory_code} ({item.blood_group} {item.component_type}) "
                f"units {old_units} -> {new_available_units}, status={item.status}."
            ),
        )
        db.session.commit()
        return True, "Inventory stock updated successfully."
    except Exception as exc:
        db.session.rollback()
        return False, f"Failed to update stock: {exc}"


def reserve_inventory_for_request(
    blood_request: BloodRequest,
    blood_bank_id: int,
    actor_user_id: int,
    inventory_id: int = None,
) -> tuple[bool, str]:
    """
    Reserve available units from a blood bank's inventory for an approved/pending request.
    Prevents negative stock and over-allocation inside a single database transaction.
    """
    if blood_request.status in ("Fulfilled", "Cancelled", "Rejected"):
        return False, f"Cannot reserve inventory for a {blood_request.status.lower()} request."

    if blood_request.status == "Reserved":
        return False, "Inventory is already reserved for this request."

    units_needed = blood_request.units_required
    if units_needed <= 0:
        return False, "Requested units must be greater than zero."

    query = BloodInventory.query.filter_by(
        blood_bank_id=blood_bank_id,
        blood_group=blood_request.blood_group,
        component_type=blood_request.component_type,
    ).filter(
        BloodInventory.status != "unavailable",
        BloodInventory.available_units > 0,
        BloodInventory.expiry_date >= date.today(),
    )

    if inventory_id:
        candidates = query.filter_by(id=inventory_id).all()
    else:
        candidates = query.order_by(BloodInventory.expiry_date.asc(), BloodInventory.id.asc()).all()

    total_available = sum(c.available_units for c in candidates)
    if total_available < units_needed:
        return (
            False,
            (
                f"Insufficient stock to reserve {units_needed} unit(s) of "
                f"{blood_request.blood_group} ({blood_request.component_type}). "
                f"Available: {total_available}."
            ),
        )

    try:
        remaining = units_needed
        for item in candidates:
            if remaining <= 0:
                break
            take = min(item.available_units, remaining)
            if take <= 0:
                continue
            item.available_units -= take
            item.reserved_units += take
            item.status = derive_inventory_status(item.available_units, item.expiry_date, item.status)
            item.updated_at = utcnow()

            reservation = InventoryReservation(
                request_id=blood_request.id,
                inventory_id=item.id,
                reserved_units=take,
                status="active",
                created_at=utcnow(),
            )
            db.session.add(reservation)
            remaining -= take

        blood_request.blood_bank_id = blood_bank_id
        blood_request.status = "Reserved"
        blood_request.updated_at = utcnow()

        if blood_request.hospital and blood_request.hospital.user_id:
            create_notification(
                user_id=blood_request.hospital.user_id,
                title=f"Inventory Reserved ({blood_request.request_reference})",
                message=(
                    f"{units_needed} unit(s) of {blood_request.blood_group} "
                    f"({blood_request.component_type}) have been reserved by the blood bank."
                ),
                category="request",
                link="/hospital/requests",
            )

        log_audit(
            user_id=actor_user_id,
            action="INVENTORY_RESERVED",
            entity_type="blood_request",
            entity_id=blood_request.id,
            details=(
                f"Reserved {units_needed} unit(s) of {blood_request.blood_group} "
                f"({blood_request.component_type}) for {blood_request.request_reference}."
            ),
        )
        db.session.commit()
        return True, f"Reserved {units_needed} unit(s) for request {blood_request.request_reference}."
    except Exception as exc:
        db.session.rollback()
        return False, f"Reservation failed: {exc}"


def fulfill_request(blood_request: BloodRequest, actor_user_id: int) -> tuple[bool, str]:
    """Complete a reserved request, finalizing reserved stock removal."""
    if blood_request.status == "Fulfilled":
        return False, "Request is already marked fulfilled."
    if blood_request.status != "Reserved":
        return False, "Please reserve available inventory before marking a request fulfilled."

    active_reservations = blood_request.reservations.filter_by(status="active").all()
    if not active_reservations:
        return False, "No active inventory reservations found for this request."

    try:
        for res in active_reservations:
            inv = res.inventory
            if inv.reserved_units < res.reserved_units:
                db.session.rollback()
                return False, "Reserved unit count mismatch; fulfillment aborted."
            inv.reserved_units -= res.reserved_units
            inv.status = derive_inventory_status(inv.available_units, inv.expiry_date, inv.status)
            inv.updated_at = utcnow()
            res.status = "fulfilled"

        blood_request.status = "Fulfilled"
        blood_request.updated_at = utcnow()

        if blood_request.hospital and blood_request.hospital.user_id:
            create_notification(
                user_id=blood_request.hospital.user_id,
                title=f"Request Fulfilled ({blood_request.request_reference})",
                message=(
                    f"Your request for {blood_request.units_required} unit(s) of "
                    f"{blood_request.blood_group} ({blood_request.component_type}) has been fulfilled."
                ),
                category="request",
                link="/hospital/requests",
            )

        log_audit(
            user_id=actor_user_id,
            action="REQUEST_FULFILLED",
            entity_type="blood_request",
            entity_id=blood_request.id,
            details=f"Fulfilled request {blood_request.request_reference}.",
        )
        db.session.commit()
        return True, f"Request {blood_request.request_reference} marked as fulfilled."
    except Exception as exc:
        db.session.rollback()
        return False, f"Could not fulfill request: {exc}"


def release_reservation_for_request(
    blood_request: BloodRequest,
    actor_user_id: int,
    new_status: str = "Cancelled",
    reason: str = "",
) -> tuple[bool, str]:
    """Release any active reserved units back to available inventory and update request status."""
    if blood_request.status == "Fulfilled":
        return False, "Fulfilled requests cannot be cancelled or released."

    try:
        active_reservations = blood_request.reservations.filter_by(status="active").all()
        released_total = 0
        for res in active_reservations:
            inv = res.inventory
            release_qty = min(res.reserved_units, inv.reserved_units)
            inv.reserved_units -= release_qty
            inv.available_units += release_qty
            inv.status = derive_inventory_status(inv.available_units, inv.expiry_date, inv.status)
            inv.updated_at = utcnow()
            res.status = "released"
            released_total += release_qty

        blood_request.status = new_status
        blood_request.updated_at = utcnow()

        if blood_request.hospital and blood_request.hospital.user_id:
            msg = f"Request {blood_request.request_reference} has been marked as {new_status}."
            if released_total > 0:
                msg += f" {released_total} reserved unit(s) were released back to inventory."
            if reason:
                msg += f" Reason: {reason}"
            create_notification(
                user_id=blood_request.hospital.user_id,
                title=f"Request {new_status} ({blood_request.request_reference})",
                message=msg,
                category="request",
                link="/hospital/requests",
            )

        log_audit(
            user_id=actor_user_id,
            action=f"REQUEST_{new_status.upper()}",
            entity_type="blood_request",
            entity_id=blood_request.id,
            details=(
                f"Request {blood_request.request_reference} -> {new_status}. "
                f"Released {released_total} unit(s). {reason}"
            ).strip(),
        )
        db.session.commit()
        return True, f"Request marked as {new_status}."
    except Exception as exc:
        db.session.rollback()
        return False, f"Operation failed: {exc}"
