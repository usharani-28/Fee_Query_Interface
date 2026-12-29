"""Flask application factory for the Education Fee Query Assistant API."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy import text

from backend.config import ensure_directories, get_config
from backend.database.db_connection import db
from backend.routes.admin_routes import admin_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.chat_routes import chat_bp
from backend.routes.document_routes import document_bp
from backend.routes.fee_routes import fee_bp
from backend.routes.language_routes import language_bp
from backend.routes.parent_routes import parent_bp
from backend.routes.student_routes import student_bp
from backend.utils.errors import register_error_handlers
from backend.services.serializers import iso

API_VERSION = "1.0.0"


def create_app(config_object=None, overrides: dict | None = None) -> Flask:
    config_cls = get_config(config_object) if isinstance(config_object, str) or config_object is None else config_object
    if hasattr(config_cls, "validate"):
        config_cls.validate()

    app = Flask(__name__)
    app.config.from_object(config_cls)
    if overrides:
        app.config.update(overrides)
    app.config["API_VERSION"] = API_VERSION

    if not app.config.get("TESTING"):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    ensure_directories()
    db.init_app(app)

    origins = list(app.config.get("CORS_ORIGINS") or [])
    if origins:
        CORS(
            app,
            resources={r"/api/*": {"origins": origins}},
            supports_credentials=False,
            allow_headers=["Content-Type", "Authorization"],
            methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            max_age=600,
        )

    for blueprint in (auth_bp, student_bp, parent_bp, admin_bp, fee_bp, document_bp, language_bp, chat_bp):
        app.register_blueprint(blueprint)

    register_error_handlers(app)

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if request.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
            if response.mimetype == "application/json":
                response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return response

    @app.get("/api")
    def api_index():
        return jsonify({
            "success": True,
            "data": {
                "service": "Education Fee Query Assistant API",
                "version": API_VERSION,
                "message": "Use the /api/* endpoints. See README.md for the full API reference.",
                "health": "/api/health",
            },
        })

    @app.get("/api/health")
    def health():
        from backend.database.db_connection import check_connection

        db_ok = check_connection()
        payload = {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "unavailable",
            "version": API_VERSION,
            "time": iso(datetime.now(timezone.utc)),
        }
        response = jsonify({"success": db_ok, "data": payload})
        response.status_code = 200 if db_ok else 503
        return response

    return app


__all__ = ["create_app", "API_VERSION"]
