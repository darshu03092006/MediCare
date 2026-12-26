from datetime import datetime, timedelta
from app.extensions import db
from app.models import User, Doctor, Slot, WaitEntry
from app.services import book, close, join_waitlist, claim_offer, expire_offers
from app.recommend import recommend

def setup():
    users = []
    for i, role in enumerate(["doctor", "patient", "patient", "patient", "admin"]):
        u = User(name=f"U{i}", email=f"u{i}@demo.com", role=role)
        u.set_password("Demo@123")
        db.session.add(u)
        users.append(u)
    db.session.flush()
    doc = Doctor(user_id=users[0].id, department="Cardiology")
    db.session.add(doc)
    db.session.flush()
    slot = Slot(doctor_id=doc.id, starts_at=datetime.now() + timedelta(days=1))
    db.session.add(slot)
    db.session.commit()
    return users, doc, slot

def client_for(app, user):
    c = app.test_client()
    c.post("/login", data={"email": user.email, "password": "Demo@123"})
    return c

def test_waitlist_offer_expiry_and_claim(app):
    (_, p1, p2, p3, _), doc, slot = setup()
    first = book(p1.id, slot.id)
    assert join_waitlist(p2.id, doc.id) and join_waitlist(p3.id, doc.id)
    close(first, "Cancelled")
    e2, e3 = WaitEntry.query.order_by(WaitEntry.id).all()
    assert e2.status == "Offered" and book(p1.id, slot.id) is None
    assert claim_offer(p3.id, e2.id) is None
    e2.expires_at = datetime.now() - timedelta(seconds=1)
    db.session.commit()
    expire_offers()
    assert claim_offer(p2.id, e2.id) is None
    assert claim_offer(p3.id, e3.id).patient_id == p3.id

def test_prescription_and_feedback_access(app):
    (d, p1, p2, _, admin), doc, slot = setup()
    appt = book(p1.id, slot.id)
    patient, other, medic = client_for(app, p1), client_for(app, p2), client_for(app, d)
    assert patient.post(f"/feedback/{appt.id}", data={"rating": 5}).status_code == 403
    assert medic.get(f"/prescription/{appt.id}/new").status_code == 200
    medic.post(f"/prescription/{appt.id}/new", data={"medicine": "Demo <med>", "dosage": "1", "duration": "2 days",
                                                    "instructions": ""})
    assert patient.get(f"/prescription/{appt.id}.pdf").data.startswith(b"%PDF")
    assert other.get(f"/prescription/{appt.id}.pdf").status_code == 403
    close(appt, "Completed")
    assert other.post(f"/feedback/{appt.id}", data={"rating": 1}).status_code == 403
    patient.post(f"/feedback/{appt.id}", data={"rating": 5, "comment": "Good"})
    assert appt.feedback.rating == 5
    for c, url in [(patient, "/patient"), (medic, "/doctor"), (client_for(app, admin), "/admin")]:
        assert c.get(url).status_code == 200

def test_recommendation_and_full_doctor(app):
    (_, p1, p2, _, _), doc, slot = setup()
    assert recommend("Cardiology")[0]["doctor"] == doc
    page = client_for(app, p2)
    assert page.get("/recommend?department=Cardiology").status_code == 200
    book(p1.id, slot.id)
    assert recommend("Cardiology") == []
    assert b"Join waitlist" in page.get("/patient").data
    page.post(f"/waitlist/{doc.id}")
    assert b"on the waitlist" in page.get("/patient").data
