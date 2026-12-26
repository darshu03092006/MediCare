from datetime import date, datetime, time
import pytest
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models import Slot, Appointment, QueueEvent
from app.services import book
from app.queueing import act, snapshot, patient_view
from tests.test_part2 import setup, client_for

def today_queue():
    users, doc, _ = setup()
    appts = []
    for i, user in enumerate(users[1:4]):
        slot = Slot(doctor_id=doc.id, starts_at=datetime.combine(date.today(), time(9, 15 * i)))
        db.session.add(slot)
        db.session.commit()
        appts.append(book(user.id, slot.id))
    return users, doc, appts

def test_order_wait_skip_absent_and_conflicts(app):
    users, doc, (a, b, c) = today_queue()
    assert [x.token for x in (a, b, c)] == [1, 2, 3]
    assert patient_view(c)["wait"] == 30
    assert act(doc.id, "next", 0, users[0].id)
    assert not act(doc.id, "completed", 0, users[0].id)  # stale screen
    assert not act(doc.id, "next", 1, users[0].id)       # finish current first
    assert patient_view(b)["position"] == 1 and patient_view(b)["wait"] == 15
    assert act(doc.id, "skipped", 1, users[0].id)
    assert [x.id for x in snapshot(doc.id)[2]] == [b.id, c.id, a.id]
    assert act(doc.id, "next", 2, users[0].id) and act(doc.id, "absent", 3, users[0].id)
    assert b.status == "Absent"
    assert QueueEvent.query.count() == 4

def test_duplicate_token_rejected(app):
    _, doc, (a, _, _) = today_queue()
    db.session.add(Appointment(patient_id=a.patient_id, doctor_id=doc.id, slot_id=a.slot_id,
                               day=a.day, token=a.token))
    with pytest.raises(IntegrityError):
        db.session.commit()

def test_queue_authorization(app):
    users, _, _ = today_queue()
    patient, doctor = client_for(app, users[1]), client_for(app, users[0])
    assert patient.post("/queue/next", data={"version": 0}).status_code == 403
    assert len(patient.get("/queue/data").json["queues"]) == 1
    assert doctor.post("/queue/next", data={"version": 0}).status_code == 200
    assert doctor.post("/queue/next", data={"version": 0}).status_code == 409
    for c, url in [(patient, "/patient"), (doctor, "/doctor"), (client_for(app, users[4]), "/admin")]:
        assert b"Live queue" in c.get(url).data
