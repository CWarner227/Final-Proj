from flask import Blueprint, jsonify
from pymongo.errors import PyMongoError

from app.database import store

bp = Blueprint("health", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    try:
        store().ping()
    except PyMongoError:
        return jsonify(status="unavailable", database="unavailable",
                       error={"code": "database_unavailable",
                              "message": "The task database is unavailable."}), 503
    return jsonify(status="ok", database="ok")
