from datetime import datetime, timedelta
from app.extensions import db
from app.models import User, Doctor, Slot
from app.services import book, close

def test_register_login_and_role_block(app):
    client = app.test_client()
    data = {"name": "A", "email": "a@demo.com", "password": "Demo@123"}
    client.post("/register", data=data)
    assert client.post("/login", data=data).status_code == 302
    assert client.get("/patient").status_code == 200
    assert client.get("/admin").status_code == 403

def test_no_double_booking_and_cancel_frees_slot(app):
    user = User(name="D", email="d@demo.com", role="doctor", password_hash="x")
    db.session.add(user)
    db.session.flush()
    doc = Doctor(user_id=user.id, department="Cardiology")
    db.session.add(doc)
    db.session.flush()
    slot = Slot(doctor_id=doc.id, starts_at=datetime.now() + timedelta(days=1))
    db.session.add(slot)
    db.session.commit()
    first = book(user.id, slot.id)
    assert first and book(user.id, slot.id) is None
    close(first, "Cancelled")
    assert book(user.id, slot.id).token == 2
