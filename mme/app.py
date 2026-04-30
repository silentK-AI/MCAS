from __future__ import annotations

from flask import Flask

from mme.config import BASE_DIR, Config
from mme.repositories.db import close_db
from mme.repositories.attempt_repository import AttemptRepository
from mme.routes.web import web_bp
from mme.services.history_service import HistoryService
from mme.services.question_service import QuestionService
from mme.services.scoring_service import ScoringService
from mme.services.session_service import SessionService


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.from_object(Config)

    question_service = QuestionService(app.config["QUESTION_BANK_PATH"])
    scoring_service = ScoringService()
    attempt_repository = AttemptRepository()
    history_service = HistoryService(attempt_repository)
    session_service = SessionService()

    app.extensions["question_service"] = question_service
    app.extensions["scoring_service"] = scoring_service
    app.extensions["attempt_repository"] = attempt_repository
    app.extensions["history_service"] = history_service
    app.extensions["session_service"] = session_service

    app.teardown_appcontext(close_db)

    with app.app_context():
        attempt_repository.init_db()
        attempt_repository.migrate_legacy_history(app.config["OUTPUT_DIR"] / "history.json")

    app.register_blueprint(web_bp)
    return app
