from io import BytesIO
from xml.sax.saxutils import escape
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file
from flask_login import login_required, current_user
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from .extensions import db
from .models import Appointment, Doctor, Prescription, PrescriptionItem, Feedback
from .services import join_waitlist, claim_offer
from .recommend import recommend
from .views import role

bp = Blueprint("care", __name__)

@bp.post("/waitlist/<int:doctor_id>")
@role("patient")
def join(doctor_id):
    db.get_or_404(Doctor, doctor_id)
    ok = join_waitlist(current_user.id, doctor_id)
    flash("You joined the waitlist." if ok else "You are already listed, or a slot is open to book.")
    return redirect(url_for("main.patient"))

@bp.post("/offer/<int:entry_id>")
@role("patient")
def claim(entry_id):
    appt = claim_offer(current_user.id, entry_id)
    flash(f"Booked. Your token is {appt.token}." if appt else "That offer is no longer available.")
    return redirect(url_for("main.patient"))

@bp.get("/recommend")
@role("patient")
def suggestions():
    departments = [d for (d,) in db.session.query(Doctor.department).distinct().order_by(Doctor.department)]
    chosen, period = request.args.get("department", ""), request.args.get("period", "any")
    return render_template("recommend.html", departments=departments, chosen=chosen, period=period,
                           results=recommend(chosen, period) if chosen else [])

@bp.route("/prescription/<int:appt_id>/new", methods=["GET", "POST"])
@role("doctor")
def prescribe(appt_id):
    appt = db.get_or_404(Appointment, appt_id)
    if appt.doctor.user_id != current_user.id:
        abort(403)
    if appt.status in ("Cancelled", "Absent") or appt.prescription:
        abort(409)
    if request.method == "POST":
        limits = {"medicine": 100, "dosage": 60, "duration": 60, "instructions": 200}
        columns = [request.form.getlist(k) for k in limits]
        items = []
        for row in zip(*columns):
            values = {k: v.strip()[:limits[k]] for k, v in zip(limits, row)}
            if not any(values.values()):
                continue
            if not (values["medicine"] and values["dosage"] and values["duration"]):
                flash("Each medicine needs a name, dosage and duration.")
                return render_template("prescribe.html", appt=appt)
            items.append(PrescriptionItem(**values))
        if items:
            db.session.add(Prescription(appointment_id=appt.id, items=items))
            db.session.commit()
            flash("Prescription saved.")
            return redirect(url_for("main.doctor"))
        flash("Add at least one medicine.")
    return render_template("prescribe.html", appt=appt)

@bp.get("/prescription/<int:appt_id>.pdf")
@login_required
def pdf(appt_id):
    appt = db.get_or_404(Appointment, appt_id)
    if current_user.id not in (appt.patient_id, appt.doctor.user_id):
        abort(403)
    if not appt.prescription:
        abort(404)
    style, out = getSampleStyleSheet(), BytesIO()
    lines = [("Title", "MediCare prescription"), ("Italic", "Academic demonstration only. Synthetic data."),
             ("Normal", f"Patient: {appt.patient.name}"), ("Normal", f"Doctor: {appt.doctor.user.name}"),
             ("Normal", f"Date: {appt.prescription.created_at:%d %b %Y}")]
    lines += [("Normal", f"{n}. {i.medicine}, {i.dosage}, {i.duration}. {i.instructions}")
              for n, i in enumerate(appt.prescription.items, 1)]
    story = []
    for kind, text in lines:
        story += [Paragraph(escape(text), style[kind]), Spacer(1, 8)]
    SimpleDocTemplate(out).build(story)
    out.seek(0)
    return send_file(out, mimetype="application/pdf", as_attachment=True, download_name=f"prescription-{appt.id}.pdf")

@bp.post("/feedback/<int:appt_id>")
@role("patient")
def feedback(appt_id):
    appt = db.get_or_404(Appointment, appt_id)
    if appt.patient_id != current_user.id or appt.status != "Completed":
        abort(403)
    rating = request.form.get("rating", type=int)
    if appt.feedback or rating not in range(1, 6):
        flash("Choose 1 to 5 stars. Each visit can be rated once.")
    else:
        db.session.add(Feedback(appointment_id=appt.id, rating=rating,
                                comment=request.form.get("comment", "").strip()[:500]))
        db.session.commit()
        flash("Thanks for your feedback.")
    return redirect(url_for("main.patient"))
