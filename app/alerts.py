import os, smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from flask import Blueprint, render_template, redirect, url_for
from flask_login import login_required, current_user
from sqlalchemy import event, inspect
from .extensions import db, socketio
from .models import (User, Doctor, Slot, Appointment, WaitEntry, Prescription, Feedback, Notification)

bp = Blueprint("alerts", __name__)

def push(user_id, message, key=None):
    """Add a notification to the current transaction. The caller commits."""
    if key and Notification.query.filter_by(key=key).first():
        return
    status = "pending" if os.getenv("MAIL_SERVER") else "not_configured"
    db.session.add(Notification(user_id=user_id, message=message[:255], key=key, email_status=status))

def before_flush(session, *_):
    with session.no_autoflush:
        for obj in list(session.new) + list(session.dirty):
            new = obj in session.new
            changed = not new and "status" in inspect(obj).attrs.keys() and inspect(obj).attrs.status.history.has_changes()
            if isinstance(obj, Appointment) and (new or changed):
                slot = session.get(Slot, obj.slot_id)
                doc = session.get(Doctor, obj.doctor_id)
                when = f"{slot.starts_at:%d %b, %I:%M %p}"
                word = "confirmed" if new else obj.status.lower()
                push(obj.patient_id, f"Appointment {word}: {when}, token {obj.token}.")
                if new or obj.status == "Cancelled":
                    push(doc.user_id, f"{'New' if new else 'Cancelled'} appointment: {when}.")
            elif isinstance(obj, WaitEntry) and changed and obj.status == "Offered":
                push(obj.patient_id, "A waitlist slot is available. Claim it on your dashboard before it expires.")
            elif isinstance(obj, Prescription) and new:
                push(session.get(Appointment, obj.appointment_id).patient_id, "A new prescription is ready.")
            elif isinstance(obj, Feedback) and new:
                appt = session.get(Appointment, obj.appointment_id)
                push(session.get(Doctor, appt.doctor_id).user_id, f"New {obj.rating}-star feedback received.")

event.listen(db.session, "before_flush", before_flush)

def queue_alerts(current, waiting):
    if current:
        push(current.patient_id, f"Token {current.token}: it is your turn now.", f"turn-{current.id}")
    for appt in waiting[:2]:
        push(appt.patient_id, f"Token {appt.token}: your turn is near.", f"near-{appt.id}")

def send_reminders():
    now = datetime.now()
    soon = Appointment.query.join(Slot, Appointment.slot_id == Slot.id).filter(
        Appointment.status == "Booked", Slot.starts_at > now, Slot.starts_at <= now + timedelta(hours=24))
    for a in soon.all():
        push(a.patient_id, f"Reminder: appointment on {a.slot.starts_at:%d %b, %I:%M %p}.", f"remind-{a.id}")
    db.session.commit()

def send_emails():
    host = os.getenv("MAIL_SERVER")
    if not host:
        return
    for n in Notification.query.filter(Notification.email_status.in_(["pending", "failed"]),
                                       Notification.attempts < 3).limit(20).all():
        msg = EmailMessage()
        msg["Subject"], msg["From"] = "MediCare notification", os.getenv("MAIL_SENDER", os.getenv("MAIL_USERNAME", ""))
        msg["To"] = db.session.get(User, n.user_id).email
        msg.set_content(n.message)
        n.attempts += 1
        try:
            with smtplib.SMTP(host, int(os.getenv("MAIL_PORT", "587")), timeout=10) as smtp:
                smtp.starttls()
                if os.getenv("MAIL_USERNAME"):
                    smtp.login(os.getenv("MAIL_USERNAME"), os.getenv("MAIL_PASSWORD", ""))
                smtp.send_message(msg)
            n.email_status = "sent"
        except Exception:  # keep the app running; retried up to 3 times
            n.email_status = "failed"
        db.session.commit()

def worker(app):
    while True:
        socketio.sleep(30)
        with app.app_context():
            try:
                send_reminders()
                send_emails()
            except Exception:
                db.session.rollback()
                app.logger.exception("Notification worker failed")

@bp.app_context_processor
def unread():
    if not current_user.is_authenticated:
        return {}
    return {"unread": Notification.query.filter_by(user_id=current_user.id, is_read=False).count()}

@bp.get("/notifications")
@login_required
def inbox():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.id.desc()).limit(100).all()
    return render_template("notifications.html", items=items)

@bp.post("/notifications/read")
@bp.post("/notifications/read/<int:nid>")
@login_required
def read(nid=None):
    query = Notification.query.filter_by(user_id=current_user.id)
    if nid:
        query = query.filter_by(id=nid)
    query.update({"is_read": True})
    db.session.commit()
    return redirect(url_for("alerts.inbox"))
