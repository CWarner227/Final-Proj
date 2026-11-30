from pathlib import Path

from flask import Flask, render_template, send_from_directory
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

from app.config import environment_config
from app.database import TaskStore
from app.errors import ApiError, error_response
from app.routes.health import bp as health_bp
from app.routes.stats import bp as stats_bp
from app.routes.tasks import bp as tasks_bp
from app.services.ai_service import AIService


def create_app(config=None, *, database=None):
    app = Flask(__name__)
    app.config.update(environment_config())
    if config:
        app.config.update(config)
    if app.config["AI_MODE"] not in {"real", "mock"}:
        raise ValueError("AI_MODE must be real or mock.")

    app.extensions["task_store"] = TaskStore(app.config["MONGO_URI"], database)
    app.extensions["task_ai"] = AIService(
        model=app.config["GEMINI_MODEL"],
        api_key=app.config["GEMINI_API_KEY"],
        mode=app.config["AI_MODE"],
    )
    app.register_blueprint(health_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(stats_bp)

    @app.get("/")
    def dashboard():
        mode = app.config["AI_MODE"]
        return render_template("index.html", ai_mode=mode,
                               ai_configured=mode == "mock" or bool(app.config["GEMINI_API_KEY"]))

    @app.get("/examples/<filename>")
    def example(filename):
        if filename not in {"sample_tasks.txt", "sample_tasks.csv"}:
            raise ApiError("not_found", "Sample file not found.", 404)
        directory = Path(app.root_path).parent / "examples"
        return send_from_directory(directory, filename, as_attachment=True)

    @app.errorhandler(ApiError)
    def api_error(error):
        return error_response(error)

    @app.errorhandler(PyMongoError)
    def database_error(_error):
        app.logger.warning("A task database operation failed.")
        return error_response(ApiError("database_unavailable", "The task database is unavailable.", 503))

    @app.errorhandler(HTTPException)
    def http_error(error):
        errors = {
            400: ("invalid_request", "The request could not be read."),
            404: ("not_found", "The requested resource was not found."),
            405: ("method_not_allowed", "This method is unavailable for the requested resource."),
            413: ("upload_too_large", "The request exceeds the upload size limit."),
            500: ("server_error", "An unexpected server error occurred."),
        }
        code, message = errors.get(error.code, ("request_failed", "The request could not be completed."))
        return error_response(ApiError(code, message, error.code))

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    return app
