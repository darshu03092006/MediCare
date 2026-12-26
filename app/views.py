from datetime import datetime, timedelta
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from .extensions import db
from .models import User, Doctor, Slot, Appointment, WaitEntry, Feedback
from .queueing import notify
from .services import book, close, wait_minutes, offer_or_release, expire_offers

bp = Blueprint("main", __name__)

@bp.before_app_request
def sweep_offers():
    if request.endpoint not in (None, "static", "main.health"):
        expire_offers()

def role(name):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role != name:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return deco

@bp.get("/")
@login_required
def home():
    return redirect(url_for(f"main.{current_user.role}"))

@bp.get("/health")
def health():
    db.session.execute(db.text("SELECT 1"))
    return {"status": "ok", "database": "connected"}

@bp.get("/patient")
@role("patient")
def patient():
    q = request.args.get("q", "").strip()
    slots = Slot.query.join(Doctor).join(User).filter(Slot.is_booked.is_(False), Slot.starts_at > datetime.now())
    if q:
        slots = slots.filter(db.or_(User.name.ilike(f"%{q}%"), Doctor.department.ilike(f"%{q}%")))
    mine = Appointment.query.filter_by(patient_id=current_user.id).order_by(Appointment.day.desc()).all()
    waits = {a.id: wait_minutes(a) for a in mine if a.status == "Booked"}
    free = db.session.query(Slot.doctor_id).filter(Slot.is_booked.is_(False), Slot.starts_at > datetime.now())
    full = Doctor.query.filter(Doctor.id.not_in(free)).all()
    entries = WaitEntry.query.filter(WaitEntry.patient_id == current_user.id,
                                     WaitEntry.status.in_(["Waiting", "Offered"])).all()
    return render_template("patient.html", full=full, entries=entries, slots=slots.order_by(Slot.starts_at).limit(30).all(),
                           mine=mine, waits=waits, q=q)

@bp.post("/book/<int:slot_id>")
@role("patient")
def book_slot(slot_id):
    slot = db.get_or_404(Slot, slot_id)
    appt = book(current_user.id, slot.id) if slot.starts_at > datetime.now() else None
    notify()
    flash(f"Booked. Your token is {appt.token}." if appt else "That slot is no longer available.")
    return redirect(url_for("main.patient"))

@bp.post("/appointment/<int:appt_id>/<action>")
@login_required
def update(appt_id, action):
    appt = db.get_or_404(Appointment, appt_id)
    owner = current_user.role == "patient" and appt.patient_id == current_user.id and action == "Cancelled"
    treating = (current_user.role == "doctor" and appt.doctor.user_id == current_user.id
                and action in ("Completed", "Cancelled"))
    if not (owner or treating):
        abort(403)
    close(appt, action)
    notify()
    return redirect(url_for("main.home"))

@bp.route("/doctor", methods=["GET", "POST"])
@role("doctor")
def doctor():
    me = Doctor.query.filter_by(user_id=current_user.id).first_or_404()
    if request.method == "POST":
        try:
            start = datetime.fromisoformat(f"{request.form['date']}T{request.form['start']}")
            end = datetime.fromisoformat(f"{request.form['date']}T{request.form['end']}")
            minutes = int(request.form["minutes"])
            if not 5 <= minutes <= 120 or start <= datetime.now() or end <= start:
                raise ValueError
        except (KeyError, ValueError):
            flash("Choose a future time range and 5 to 120 minutes per patient.")
        else:
            taken = Slot.query.filter_by(doctor_id=me.id).all()
            added = 0
            while start + timedelta(minutes=minutes) <= end:
                finish = start + timedelta(minutes=minutes)
                if not any(start < s.starts_at + timedelta(minutes=s.minutes) and s.starts_at < finish for s in taken):
                    slot = Slot(doctor_id=me.id, starts_at=start, minutes=minutes)
                    db.session.add(slot)
                    db.session.flush()
                    offer_or_release(slot)
                    added += 1
                start = finish
            db.session.commit()
            flash(f"{added} slots added.")
        return redirect(url_for("main.doctor"))
    queue = Appointment.query.join(Slot, Appointment.slot_id == Slot.id).filter(
        Appointment.doctor_id == me.id, Appointment.status == "Booked").order_by(Slot.starts_at).all()
    done = Appointment.query.filter_by(doctor_id=me.id, status="Completed").order_by(Appointment.id.desc()).all()
    return render_template("doctor.html", queue=queue, done=done)

@bp.get("/admin")
@role("admin")
def admin():
    stats = {"Patients": User.query.filter_by(role="patient").count(), "Doctors": Doctor.query.count()}
    for s in ("Booked", "Completed", "Cancelled", "Absent"):
        stats[s] = Appointment.query.filter_by(status=s).count()
    recent = Appointment.query.order_by(Appointment.id.desc()).limit(20).all()
    reviews = Feedback.query.order_by(Feedback.id.desc()).limit(20).all()
    return render_template("admin.html", stats=stats, recent=recent, reviews=reviews)
