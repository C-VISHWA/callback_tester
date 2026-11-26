"""Flask wrapper. ACK body is configurable: copy the exact '200 - Correct
Acknowledgement' example from Decentro's docs into ACK_BODY."""
from flask import Flask, request, jsonify
from . import store, core

ACK_BODY = {"response_code": "CB_S00000"}

def create_app(db=None, clock=None):
    app = Flask(__name__)
    app.config["DB"] = db or store.connect()
    app.config["CLOCK"] = clock or (lambda: __import__("time").time())

    @app.post("/callback")
    def callback():
        payload = request.get_json(silent=True)
        try:
            res = core.handle_callback(app.config["DB"], payload, app.config["CLOCK"]())
        except core.BadPayload as e:
            return jsonify({"error": str(e)}), 400   # nothing is saved; per the docs a non-correct ack may be retriggered
        return jsonify(ACK_BODY), 200                # 200 for applied AND duplicate, so retries stop
    return app
