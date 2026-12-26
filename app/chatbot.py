"""Rule-based assistant. It reads real data and never diagnoses or suggests medicines."""
import os, re
from datetime import date, datetime
from flask import Blueprint, render_template, request
from flask_login import current_user
from .extensions import db
from .models import Doctor, Appointment
from .recommend import recommend
from .queueing import patient_view
from .views import role

bp = Blueprint("chat", __name__)

def has(text, words):
    return re.search(rf"\b({words})", text)

def answer(message, user_id):
    t = message.lower()
    if has(t, "suicid|kill myself|end my life|self.harm"):
        return {"text": "You deserve help right now. Call 112, or Tele-MANAS on 14416, and tell someone near you."}
    if has(t, "emergency|chest pain|can.?t breathe|breathing|unconscious|bleeding|stroke|seizure|poison"):
        return {"text": "This may be an emergency. Call 112 now or go to the nearest emergency department."}
    if has(t, "diagnos|medicine|tablet|dose|dosage|symptom|pain|fever"):
        return {"text": "I can't diagnose or suggest medicines. Please see a doctor. I can show departments and open slots."}
    if has(t, "token|queue|position|wait"):
        mine = Appointment.query.filter_by(patient_id=user_id, day=date.today(), status="Booked").all()
        views = [patient_view(a) for a in mine]
        return {"text": " ".join(f"{v['doctor']}: token {v['token']}, position {v['position']} (0 means your turn), "
                                 f"about {v['wait']} min." for v in views) or "You have no queue today."}
    if has(t, "status|my appointment"):
        mine = Appointment.query.filter_by(patient_id=user_id).order_by(Appointment.day.desc()).limit(5).all()
        return {"text": " ".join(f"{a.doctor.user.name}, {a.slot.starts_at:%d %b %I:%M %p}: {a.status}." for a in mine)
                or "You have no appointments yet."}
    if has(t, "cancel"):
        return {"text": "Open your dashboard and press Cancel beside a booked appointment."}
    departments = [d for (d,) in db.session.query(Doctor.department).distinct()]
    chosen = next((d for d in departments if d.lower() in t or d.lower()[:6] in t), None)
    if chosen:
        ranked = recommend(chosen)
        if not ranked:
            return {"text": f"No open {chosen} slots. You can join the waitlist from your dashboard."}
        best = ranked[0]
        slots = [s for s in sorted(best["doctor"].slots, key=lambda s: s.starts_at)
                 if not s.is_booked and s.starts_at > datetime.now()][:4]
        return {"text": f"{best['doctor'].user.name} ({chosen}): {'; '.join(best['reasons'])}. Choose a slot to book.",
                "slots": [{"id": s.id, "label": f"{s.starts_at:%d %b, %I:%M %p}"} for s in slots]}
    if has(t, "department|special|doctor|available|book|appointment"):
        return {"text": "Type a department to see doctors and slots: " + ", ".join(sorted(departments)) + "."}
    if has(t, "hour|timing|open|address|contact"):
        return {"text": os.getenv("HOSPITAL_INFO") or "Hospital hours and contact details are not configured yet."}
    return {"text": "Ask me about departments, booking, cancelling, your appointment status or your queue token."}

@bp.get("/assistant")
@role("patient")
def page():
    return render_template("assistant.html")

@bp.post("/assistant/ask")
@role("patient")
def ask():
    message = request.form.get("message", "").strip()[:300]
    return answer(message, current_user.id) if message else ({"text": "Type a question."}, 400)
