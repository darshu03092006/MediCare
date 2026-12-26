from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db, login

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="patient")
    created_at = db.Column(db.DateTime, default=datetime.now)

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

class Doctor(db.Model):
    __tablename__ = "doctors"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id"), unique=True, nullable=False)
    department = db.Column(db.String(80), nullable=False, index=True)
    user = db.relationship(User)

class Slot(db.Model):
    __tablename__ = "appointment_slots"
    __table_args__ = (db.UniqueConstraint("doctor_id", "starts_at"),)
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.ForeignKey("doctors.id"), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    minutes = db.Column(db.Integer, nullable=False, default=15)
    is_booked = db.Column(db.Boolean, nullable=False, default=False)
    doctor = db.relationship(Doctor, backref="slots")

class Appointment(db.Model):
    __tablename__ = "appointments"
    __table_args__ = (db.UniqueConstraint("doctor_id", "day", "token"),)
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.ForeignKey("users.id"), nullable=False, index=True)
    doctor_id = db.Column(db.ForeignKey("doctors.id"), nullable=False)
    slot_id = db.Column(db.ForeignKey("appointment_slots.id"), nullable=False)
    # Filled only while active, so the database itself blocks double booking
    active_slot_id = db.Column(db.Integer, unique=True)
    day = db.Column(db.Date, nullable=False)
    token = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="Booked")
    patient = db.relationship(User)
    doctor = db.relationship(Doctor)
    slot = db.relationship(Slot)

@login.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

class WaitEntry(db.Model):
    __tablename__ = "waitlist_entries"
    __table_args__ = (db.UniqueConstraint("patient_id", "doctor_id"),)
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    doctor_id = db.Column(db.ForeignKey("doctors.id"), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="Waiting")
    joined_at = db.Column(db.DateTime, default=datetime.now)
    slot_id = db.Column(db.ForeignKey("appointment_slots.id"), unique=True)  # held slot
    expires_at = db.Column(db.DateTime)
    doctor = db.relationship(Doctor)
    slot = db.relationship(Slot)

class Prescription(db.Model):
    __tablename__ = "prescriptions"
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.ForeignKey("appointments.id"), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    appointment = db.relationship(Appointment, backref=db.backref("prescription", uselist=False))
    items = db.relationship("PrescriptionItem", cascade="all, delete-orphan")

class PrescriptionItem(db.Model):
    __tablename__ = "prescription_items"
    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(db.ForeignKey("prescriptions.id"), nullable=False)
    medicine = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(60), nullable=False)
    duration = db.Column(db.String(60), nullable=False)
    instructions = db.Column(db.String(200), nullable=False, default="")

class Feedback(db.Model):
    __tablename__ = "feedback"
    __table_args__ = (db.CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.ForeignKey("appointments.id"), unique=True, nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(500), nullable=False, default="")
    appointment = db.relationship(Appointment, backref=db.backref("feedback", uselist=False))

class QueueState(db.Model):
    """One row per doctor per day. `version` rejects conflicting queue updates."""
    __tablename__ = "queue_state"
    doctor_id = db.Column(db.ForeignKey("doctors.id"), primary_key=True)
    day = db.Column(db.Date, primary_key=True)
    current_id = db.Column(db.ForeignKey("appointments.id"))
    version = db.Column(db.Integer, nullable=False, default=0)

class QueueEvent(db.Model):
    __tablename__ = "queue_events"
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.ForeignKey("appointments.id"), nullable=False, index=True)
    actor_id = db.Column(db.ForeignKey("users.id"))
    action = db.Column(db.String(12), nullable=False)
    at = db.Column(db.DateTime, default=datetime.now)

class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id"), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    key = db.Column(db.String(60), unique=True)  # stops repeat alerts
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    email_status = db.Column(db.String(16), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now)
