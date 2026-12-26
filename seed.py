from datetime import datetime, timedelta
from app import create_app
from app.extensions import db
from app.models import User, Doctor, Slot
from app.services import book

def person(name, email, role):
    user = User(name=name, email=email, role=role)
    user.set_password("Demo@123")  # local demo only
    db.session.add(user)
    db.session.flush()
    return user

with create_app().app_context():
    db.create_all()
    if not User.query.first():
        person("Admin", "admin@demo.com", "admin")
        depts = ["Cardiology", "Dermatology", "Orthopaedics", "Paediatrics", "General Medicine"]
        slots = []
        for i, dept in enumerate(depts, 1):
            doc = Doctor(user_id=person(f"Dr. Demo {i}", f"doctor{i}@demo.com", "doctor").id, department=dept)
            db.session.add(doc)
            db.session.flush()
            for d in range(1, 4):
                base = (datetime.now() + timedelta(days=d)).replace(hour=10, minute=0, second=0, microsecond=0)
                for n in range(6):
                    slots.append(Slot(doctor_id=doc.id, starts_at=base + timedelta(minutes=15 * n)))
        patients = [person(f"Patient {i}", f"patient{i}@demo.com", "patient") for i in range(1, 21)]
        db.session.add_all(slots)
        db.session.commit()
        for patient, slot in zip(patients, slots[::4]):
            book(patient.id, slot.id)
    print("Demo data ready.")
