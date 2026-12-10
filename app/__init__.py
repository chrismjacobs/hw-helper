"""Flask app factory: JSON API under /api, built Vue PWA served for everything else."""
from __future__ import annotations

from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .config import Config
from .extensions import db, migrate, socketio


def create_app(config_object: type[Config] | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_object or Config)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db, compare_type=True)
    # Same-origin only, unless SOCKETIO_CORS_ORIGINS lists others (the Vite dev server).
    socketio.init_app(app, async_mode="threading", cors_allowed_origins=app.config["SOCKETIO_CORS_ORIGINS"])

    from . import models  # noqa: F401  (register models for Alembic)
    from .api import register_blueprints
    from .cli import register_cli
    from .quest import init_quest

    register_blueprints(app)
    init_quest(app)
    register_cli(app)

    @app.errorhandler(HTTPException)
    def _json_errors(e: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify(error=e.name, message=e.description), e.code
        return e

    _register_frontend(app)
    return app


def _register_frontend(app: Flask) -> None:
    dist: Path = app.config["FRONTEND_DIST"]
    no_cache = {"sw.js", "registerSW.js", "manifest.webmanifest", "index.html"}

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def frontend(path: str):
        if path.startswith(("api/", "socket.io")):
            abort(404)
        if not (dist / "index.html").is_file():
            return ("Frontend not built. Run `npm run build` in frontend/ "
                    "(or `npm run dev` and open the Vite dev server)."), 503
        target = dist / path
        if path and target.is_file():
            resp = send_from_directory(dist, path)
            name = Path(path).name
            if name in no_cache or name.startswith("workbox-"):
                resp.headers["Cache-Control"] = "no-cache"
            elif path.startswith("assets/"):
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp
        resp = send_from_directory(dist, "index.html")  # SPA fallback
        resp.headers["Cache-Control"] = "no-cache"
        return resp
