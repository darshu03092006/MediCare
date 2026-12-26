import json, logging, os, socket, time, urllib.request
import xml.etree.ElementTree as ET
from logging.handlers import RotatingFileHandler
from urllib.parse import urlparse
import psutil
from flask import Blueprint, render_template, request, g, abort, current_app
from .extensions import db
from .views import role

bp = Blueprint("devops", __name__)
START = time.time()
STATS = {"requests": 0, "errors": 0, "seconds": 0.0}

def setup_logging(app):
    os.makedirs("logs", exist_ok=True)
    handler = RotatingFileHandler("logs/app.log", maxBytes=500_000, backupCount=3)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    app.logger.addHandler(handler)

@bp.before_app_request
def begin():
    g.t0 = time.perf_counter()

@bp.after_app_request
def record(response):
    STATS["requests"] += 1
    STATS["errors"] += response.status_code >= 500
    STATS["seconds"] += time.perf_counter() - g.get("t0", time.perf_counter())
    return response

def database():
    try:
        t = time.perf_counter()
        db.session.execute(db.text("SELECT 1"))
        return f"Connected ({(time.perf_counter() - t) * 1000:.1f} ms)"
    except Exception:
        db.session.rollback()
        return "Unavailable"

def redis():
    url = os.getenv("REDIS_URL")
    if not url:
        return "Not Configured"
    try:
        u = urlparse(url)
        with socket.create_connection((u.hostname, u.port or 6379), timeout=2) as s:
            s.sendall(b"PING\r\n")
            return "Connected" if s.recv(20).startswith(b"+PONG") else "Reachable, ping refused"
    except OSError:
        return "Unavailable"

def github():
    repo = os.getenv("GITHUB_REPO")
    if not repo:
        return "Not Configured"
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.getenv("GITHUB_TOKEN")
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/runs?per_page=1", headers=headers)
        with urllib.request.urlopen(req, timeout=3) as res:
            run = json.load(res)["workflow_runs"][0]
        return f"{run['name']}: {run['conclusion'] or run['status']} ({run['created_at']})"
    except Exception:
        return "Unavailable"

def test_reports():
    result = {"Last test run": "Unavailable", "Coverage": "Unavailable"}
    try:
        suite = ET.parse("test-results.xml").getroot().find("testsuite")
        result["Last test run"] = (f"{suite.get('tests')} tests, {suite.get('failures')} failures, "
                                   f"{suite.get('errors')} errors ({suite.get('timestamp', '')[:16]})")
        result["Coverage"] = f"{float(ET.parse('coverage.xml').getroot().get('line-rate')) * 100:.0f}% of lines"
    except (OSError, ET.ParseError, AttributeError, TypeError):
        pass
    return result

@bp.get("/devops")
@role("admin")
def page():
    n = STATS["requests"]
    services = {"Application": f"Running for {int(time.time() - START) // 60} min", "Database": database(),
                "Redis": redis(), "Celery worker": "Not Configured (a built-in background thread is used)",
                "Container": "Running in Docker" if os.path.exists("/.dockerenv") else "Unavailable (not in Docker)",
                "GitHub Actions": github(), **test_reports()}
    metrics = {"Requests since start": n, "Server errors": STATS["errors"],
               "Average response": f"{STATS['seconds'] / n * 1000:.0f} ms" if n else "No data",
               "CPU": f"{psutil.cpu_percent(interval=0.2)}%", "Memory": f"{psutil.virtual_memory().percent}%",
               "Disk": f"{psutil.disk_usage('.').percent}%"}
    try:
        with open("logs/app.log", errors="replace") as f:
            logs = f.readlines()[-30:]
    except OSError:
        logs = []
    return render_template("devops.html", services=services, metrics=metrics, logs="".join(logs))

@bp.get("/metrics")
def metrics():
    token = os.getenv("METRICS_TOKEN")
    if not token or request.headers.get("Authorization") != f"Bearer {token}":
        abort(403)
    values = {"medicare_requests_total": STATS["requests"], "medicare_errors_total": STATS["errors"],
              "medicare_response_seconds_total": STATS["seconds"], "medicare_database_up": int(database() != "Unavailable")}
    body = "".join(f"{k} {v}\n" for k, v in values.items())
    return current_app.response_class(body, mimetype="text/plain")
