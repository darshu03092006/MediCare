import pytest
from flask import g
from app import create_app
from app.extensions import db

@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "WTF_CSRF_ENABLED": False,
                      "SQLALCHEMY_DATABASE_URI": "sqlite://"})
    # Tests share one app context, so forget the cached login before each request
    app.before_request(lambda: g.pop("_login_user", None) and None)
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()
