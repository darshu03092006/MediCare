from datetime import date
import yaml
from app.models import Notification
from app.services import book, close
from app.alerts import send_reminders
from app.analytics import report
from app.chatbot import answer
from tests.test_part2 import setup, client_for
from tests.test_queue import today_queue

def notes(user):
    return [n.message for n in Notification.query.filter_by(user_id=user.id)]

def test_notifications_read_and_reminders(app, monkeypatch):
    monkeypatch.delenv("MAIL_SERVER", raising=False)
    (d, p1, p2, _, _), _, slot = setup()
    appt = book(p1.id, slot.id)
    assert "confirmed" in notes(p1)[0] and "New appointment" in notes(d)[0]
    assert Notification.query.first().email_status == "not_configured"
    send_reminders()
    send_reminders()
    assert len([m for m in notes(p1) if m.startswith("Reminder")]) <= 1
    close(appt, "Cancelled")
    assert any("cancelled" in m for m in notes(p1))
    mine = Notification.query.filter_by(user_id=p1.id).first()
    client_for(app, p2).post(f"/notifications/read/{mine.id}")
    assert not mine.is_read
    client_for(app, p1).post(f"/notifications/read/{mine.id}")
    assert mine.is_read

def test_queue_alerts(app):
    users, _, (a, b, c) = today_queue()
    assert client_for(app, users[0]).post("/queue/next", data={"version": 0}).status_code == 200
    assert any("your turn now" in m for m in notes(users[1]))
    assert any("near" in m for m in notes(users[2]))

def test_chatbot(app):
    (_, p1, _, _, _), _, slot = setup()
    assert "112" in answer("I have chest pain", p1.id)["text"]
    assert "can't diagnose" in answer("which medicine for fever", p1.id)["text"]
    assert answer("I need cardiology", p1.id)["slots"][0]["id"] == slot.id
    book(p1.id, slot.id)
    assert "Booked" in answer("my appointment status", p1.id)["text"]
    assert client_for(app, p1).post("/assistant/ask", data={"message": "departments"}).status_code == 200

def test_analytics(app):
    (_, p1, _, _, admin), _, slot = setup()
    close(book(p1.id, slot.id), "Completed")
    result = report()
    assert result["cards"]["Appointments"] == 1 and result["cards"]["Completed"] == 1
    assert report(end=date(2000, 1, 1))["cards"]["Appointments"] == 0
    client = client_for(app, admin)
    assert client.get("/analytics").status_code == 200
    assert b"Cardiology" in client.get("/analytics.csv").data

def test_devops_and_roles(app, monkeypatch):
    for key in ("REDIS_URL", "GITHUB_REPO", "METRICS_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    (d, p1, _, _, admin), _, _ = setup()
    client = client_for(app, admin)
    assert b"Not Configured" in client.get("/devops").data
    assert client.get("/health").json["status"] == "ok"
    assert client.get("/metrics").status_code == 403
    monkeypatch.setenv("METRICS_TOKEN", "t")
    assert b"medicare_database_up 1" in client.get("/metrics", headers={"Authorization": "Bearer t"}).data
    for user in (d, p1):
        c = client_for(app, user)
        assert c.get("/devops").status_code == 403 and c.get("/analytics").status_code == 403
        assert c.get("/notifications").status_code == 200

def test_compose_file():
    with open("docker-compose.yml") as f:
        assert {"db", "web", "prometheus", "grafana"} <= set(yaml.safe_load(f)["services"])
