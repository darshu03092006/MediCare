from datetime import datetime, timedelta
from sqlalchemy.exc import IntegrityError
from .extensions import db
from .models import Slot, Appointment, WaitEntry, QueueEvent

def book(patient_id, slot_id):
    # Atomic claim: only one request can flip is_booked from False to True
    claimed = Slot.query.filter_by(id=slot_id, is_booked=False).update({"is_booked": True})
    if claimed != 1:
        db.session.rollback()
        return None
    return _create(patient_id, slot_id)

def _create(patient_id, slot_id):
    slot = db.session.get(Slot, slot_id)
    day = slot.starts_at.date()
    token = Appointment.query.filter_by(doctor_id=slot.doctor_id, day=day).count() + 1
    appt = Appointment(patient_id=patient_id, doctor_id=slot.doctor_id, slot_id=slot.id,
                       active_slot_id=slot.id, day=day, token=token)
    db.session.add(appt)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return None
    return appt

def close(appt, status):
    if appt.status != "Booked":
        return
    appt.status = status
    db.session.add(QueueEvent(appointment_id=appt.id, action=status.lower()))
    if status == "Cancelled":
        appt.active_slot_id = None
        offer_or_release(appt.slot, exclude=appt.patient_id)
    db.session.commit()

def wait_minutes(appt):
    """Approximate: total length of booked consultations ahead on the same day."""
    ahead = Appointment.query.join(Slot, Appointment.slot_id == Slot.id).filter(
        Appointment.doctor_id == appt.doctor_id, Appointment.day == appt.day,
        Appointment.status == "Booked", Slot.starts_at < appt.slot.starts_at).all()
    return sum(a.slot.minutes for a in ahead)

OFFER_MINUTES = 30

def offer_or_release(slot, exclude=None):
    """Hold a free slot for the longest-waiting patient, else open it to all. Caller commits."""
    entry = None
    if slot.starts_at > datetime.now():
        entry = WaitEntry.query.filter(WaitEntry.doctor_id == slot.doctor_id, WaitEntry.status == "Waiting",
                                       WaitEntry.patient_id != exclude).order_by(
            WaitEntry.joined_at, WaitEntry.id).with_for_update().first()
    slot.is_booked = entry is not None
    if entry:
        entry.status, entry.slot_id = "Offered", slot.id
        entry.expires_at = min(datetime.now() + timedelta(minutes=OFFER_MINUTES), slot.starts_at)
    db.session.flush()

def expire_offers():
    for e in WaitEntry.query.filter(WaitEntry.status == "Offered", WaitEntry.expires_at <= datetime.now()).all():
        slot = e.slot
        if WaitEntry.query.filter_by(id=e.id, status="Offered").update({"status": "Expired", "slot_id": None}):
            offer_or_release(slot)
    db.session.commit()

def join_waitlist(patient_id, doctor_id):
    open_slot = Slot.query.filter(Slot.doctor_id == doctor_id, Slot.is_booked.is_(False),
                                  Slot.starts_at > datetime.now()).first()
    entry = WaitEntry.query.filter_by(patient_id=patient_id, doctor_id=doctor_id).first()
    if open_slot or (entry and entry.status in ("Waiting", "Offered")):
        return False
    if not entry:
        entry = WaitEntry(patient_id=patient_id, doctor_id=doctor_id)
        db.session.add(entry)
    entry.status, entry.joined_at = "Waiting", datetime.now()
    db.session.commit()
    return True

def claim_offer(patient_id, entry_id):
    entry = WaitEntry.query.filter_by(id=entry_id, patient_id=patient_id).first()
    slot_id = entry.slot_id if entry else None
    claimed = WaitEntry.query.filter(
        WaitEntry.id == entry_id, WaitEntry.patient_id == patient_id, WaitEntry.status == "Offered",
        WaitEntry.expires_at > datetime.now()).update({"status": "Claimed", "slot_id": None})
    if claimed != 1:
        db.session.rollback()
        return None
    return _create(patient_id, slot_id)
