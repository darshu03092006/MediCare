"""Transparent rule-based doctor ranking. Not a medical or clinical judgement."""
from datetime import datetime
from .models import Doctor, Slot, Feedback, Appointment

def rating_of(doctor_id):
    scores = [f.rating for f in Feedback.query.join(Appointment).filter(Appointment.doctor_id == doctor_id)]
    return (sum(scores) / len(scores), len(scores)) if scores else (None, 0)

def recommend(department, period="any"):
    results = []
    for doc in Doctor.query.filter_by(department=department):
        slots = Slot.query.filter(Slot.doctor_id == doc.id, Slot.is_booked.is_(False),
                                  Slot.starts_at > datetime.now()).order_by(Slot.starts_at).all()
        if period != "any":
            slots = [s for s in slots if (s.starts_at.hour < 12) == (period == "morning")]
        if not slots:
            continue
        rating, count = rating_of(doc.id)
        days = (slots[0].starts_at.date() - datetime.now().date()).days
        score = (rating or 3) * 10 + min(len(slots), 10) * 3 + max(0, 20 - 4 * days)
        reasons = [f"rated {rating:.1f}/5 from {count} review(s)" if count else "no ratings yet (counted as 3/5)",
                   f"{len(slots)} matching open slot(s)",
                   f"next on {slots[0].starts_at:%d %b, %I:%M %p}"]
        results.append({"doctor": doc, "score": round(score), "reasons": reasons})
    return sorted(results, key=lambda r: -r["score"])
