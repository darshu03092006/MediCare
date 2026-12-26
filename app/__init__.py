from flask import Flask
from config import Config
from .extensions import db, login, migrate, csrf, socketio

def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if not app.config["SECRET_KEY"] or not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("Set SECRET_KEY and DATABASE_URL in .env")
    db.init_app(app)
    login.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    socketio.init_app(app, async_mode="threading")
    login.login_view = "auth.login_page"
    from . import models  # noqa: F401
    from .auth import bp as auth
    from .views import bp as main
    app.register_blueprint(auth)
    app.register_blueprint(main)
    from .care import bp as care
    app.register_blueprint(care)
    from .queueing import bp as queue
    app.register_blueprint(queue)
    from . import alerts, chatbot, analytics, devops
    for module in (alerts, chatbot, analytics, devops):
        app.register_blueprint(module.bp)
    if not app.config.get("TESTING"):
        devops.setup_logging(app)
    return app
