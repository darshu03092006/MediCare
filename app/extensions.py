from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf import CSRFProtect
from flask_socketio import SocketIO

db, login, migrate, csrf = SQLAlchemy(), LoginManager(), Migrate(), CSRFProtect()
socketio = SocketIO()
