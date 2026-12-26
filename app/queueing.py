from datetime import date
from flask import Blueprint, request, abort
from flask_login import login_required, current_user
from flask_socketio import emit  # noqa: F401
from sqlalchemy.exc import IntegrityError
from .alerts import queue_alerts
from .extensions import db, socketio
from .models import Appointment, Doctor, QueueState, QueueEvent

bp = Blueprint("queue", __name__)

def state_for(doctor_id):
    key = (doctor_id, date.today())
    state = db.session.get(QueueState, key)
    if not state:
        db.session.add(QueueState(doctor_id=key[0], day=key[1]))
        try:
            db.session.commit()
        except IntegrityError:  # another request created it first
            db.session.rollback()
        state = db.session.get(QueueState, key)
    return state

def snapshot(doctor_id):
    """Current patient (or None) and the waiting list in calling order."""
    state = state_for(doctor_id)
    booked = Appointment.query.filter_by(doctor_id=doctor_id, day=date.today(), status="Booked").all()
    current = next((a for a in booked if a.id == state.current_id), None)
    skips = {a.id: QueueEvent.query.filter_by(appointment_id=a.id, action="skipped").count() for a in booked}
    waiting = sorted((a for a in booked if a != current), key=lambda a: (skips[a.id], a.slot.starts_at))
    return state, current, waiting

def act(doctor_id, action, version, actor_id):
    state, current, waiting = snapshot(doctor_id)
    if action == "next":
        target = waiting[0] if waiting and not current else None
    elif action in ("completed", "skipped", "absent"):
        target = current
    else:
        target = None
    if not target:
        return False
    changed = QueueState.query.filter_by(doctor_id=doctor_id, day=state.day, version=version).update(
        {"version": version + 1, "current_id": target.id if action == "next" else None})
    if changed != 1:
        db.session.rollback()
        return False
    if action == "completed":
        target.status = "Completed"
    elif action == "absent":
        target.status = "Absent"
    db.session.add(QueueEvent(appointment_id=target.id, actor_id=actor_id,
                              action="called" if action == "next" else action))
    db.session.commit()
    _, current, waiting = snapshot(doctor_id)
    queue_alerts(current, waiting)
    db.session.commit()
    notify()
    return True

def notify():
    # Sends no patient data: browsers re-fetch /queue/data, which checks who they are
    socketio.emit("queue_changed")

def doctor_view(doctor):
    state, current, waiting = snapshot(doctor.id)
    row = lambda a: {"token": a.token, "patient": a.patient.name}  # noqa: E731
    return {"doctor": doctor.user.name, "version": state.version,
            "current": row(current) if current else None, "waiting": [row(a) for a in waiting]}

def patient_view(appt):
    _, current, waiting = snapshot(appt.doctor_id)
    serving = appt == current
    position = 0 if serving else waiting.index(appt) + 1
    ahead = waiting[:position - 1] + ([current] if current else []) if position else []
    return {"doctor": appt.doctor.user.name, "token": appt.token, "current": current.token if current else None,
            "position": position, "wait": sum(a.slot.minutes for a in ahead)}

@bp.get("/queue/data")
@login_required
def data():
    if current_user.role == "patient":
        mine = Appointment.query.filter_by(patient_id=current_user.id, day=date.today(), status="Booked").all()
        return {"role": "patient", "queues": [patient_view(a) for a in mine]}
    doctors = Doctor.query
    if current_user.role == "doctor":
        doctors = doctors.filter_by(user_id=current_user.id)
    return {"role": current_user.role, "queues": [doctor_view(d) for d in doctors.all()]}

@bp.post("/queue/<action>")
@login_required
def update(action):
    if current_user.role != "doctor":
        abort(403)
    doctor = Doctor.query.filter_by(user_id=current_user.id).first_or_404()
    version = request.form.get("version", type=int)
    if version is None or not act(doctor.id, action, version, current_user.id):
        return {"error": "The queue has changed or there is nobody to update."}, 409
    return {"ok": True}

@socketio.on("connect")
def connect():
    return current_user.is_authenticated
