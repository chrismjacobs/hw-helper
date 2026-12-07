from flask import Flask


def register_blueprints(app: Flask) -> None:
    from . import auth, content, groups, progress, scans, student

    for mod in (auth, groups, content, student, progress, scans):
        app.register_blueprint(mod.bp, url_prefix="/api")
