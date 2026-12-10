"""Homework Quest (focusMode.MD): a parent-run focus display for homework at the desk."""
from flask import Flask


def init_quest(app: Flask) -> None:
    from . import models, sockets  # noqa: F401  (register tables)
    from .api import bp

    app.register_blueprint(bp, url_prefix="/api")
    sockets.register()
