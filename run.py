from app import create_app
from app.extensions import socketio
app = create_app()
from app.alerts import worker
socketio.start_background_task(worker, app)

if __name__ == "__main__":
    socketio.run(app, host="127.0.0.1", port=5000, debug=True, use_reloader=False, allow_unsafe_werkzeug=True)
