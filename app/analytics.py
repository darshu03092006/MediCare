import csv, io
from collections import Counter
from datetime import date
from flask import Blueprint, render_template, request, Response
from .models import User, Doctor, Appointment, Feedback, QueueEvent
from .views import role

bp = Blueprint("analytics", __name__)

def parse(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None

def report(start=None, end=None, department=""):
    appts = [a for a in Appointment.query.all()
             if (not start or a.day >= start) and (not end or a.day <= end)
             and (not department or a.doctor.department == department)]
    ids = {a.id: a for a in appts}
    reviews = [f for f in Feedback.query.all() if f.appointment_id in ids]
    status = Counter(a.status for a in appts)
    doctors = []
    for d in Doctor.query.all():
        if department and d.department != department:
            continue
        mine = [a for a in appts if a.doctor_id == d.id]
        stars = [f.rating for f in reviews if ids[f.appointment_id].doctor_id == d.id]
        doctors.append({"name": d.user.name, "department": d.department, "total": len(mine),
                        "completed": sum(a.status == "Completed" for a in mine),
                        "cancelled": sum(a.status == "Cancelled" for a in mine),
                        "rating": round(sum(stars) / len(stars), 1) if stars else None})
    called = {}
    for e in QueueEvent.query.filter_by(action="called").order_by(QueueEvent.id):
        if e.appointment_id in ids:
            called.setdefault(e.appointment_id, e.at)
    delays = [max(0, (at - ids[i].slot.starts_at).total_seconds() / 60) for i, at in called.items()]
    return {"cards": {"Registered patients": User.query.filter_by(role="patient").count(), "Doctors": Doctor.query.count(),
                      "Appointments": len(appts), "Completed": status["Completed"], "Cancelled": status["Cancelled"],
                      "Patients called": len(delays),
                      "Avg minutes past slot": round(sum(delays) / len(delays), 1) if delays else "No data"},
            "charts": {"Daily": sorted(Counter(a.day.isoformat() for a in appts).items()),
                       "Monthly": sorted(Counter(a.day.strftime("%Y-%m") for a in appts).items()),
                       "Department": sorted(Counter(a.doctor.department for a in appts).items()),
                       "Status": sorted(status.items()),
                       "Ratings": sorted(Counter(f"{f.rating} star" for f in reviews).items())},
            "doctors": doctors}

def filtered():
    return report(parse(request.args.get("from")), parse(request.args.get("to")), request.args.get("department", ""))

@bp.get("/analytics")
@role("admin")
def page():
    departments = sorted({d.department for d in Doctor.query.all()})
    return render_template("analytics.html", r=filtered(), departments=departments)

@bp.get("/analytics.csv")
@role("admin")
def export():
    out = io.StringIO()
    writer = csv.DictWriter(out, ["name", "department", "total", "completed", "cancelled", "rating"])
    writer.writeheader()
    for row in filtered()["doctors"]:
        if row["name"].startswith(("=", "+", "-", "@")):
            row["name"] = "'" + row["name"]  # block spreadsheet formulas
        writer.writerow(row)
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=doctors.csv"})
