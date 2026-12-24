from flask import Flask


def register_blueprints(app: Flask) -> None:
    from .. import audio
    from . import auth, content, groups, progress, scans, shop, student

    for mod in (auth, groups, content, student, shop, progress, scans, audio):
        app.register_blueprint(mod.bp, url_prefix="/api")
