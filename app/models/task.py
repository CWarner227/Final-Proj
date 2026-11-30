import re
from datetime import UTC, date, datetime

from bson import ObjectId

from app.errors import ApiError

TASK_FIELDS = ("title", "description", "due_date", "estimated_minutes", "category")
STATUSES = ("pending", "completed")
PRIORITIES = ("low", "medium", "high", "critical")
TEXT_LIMITS = {"title": 200, "description": 4000, "category": 80}
DEFAULTS = {
    "description": "", "due_date": None, "estimated_minutes": None,
    "category": "", "status": "pending", "priority_override": None,
}


def now():
    return datetime.now(UTC)


def object_id(value):
    if not ObjectId.is_valid(value):
        raise ApiError("invalid_id", "Task ID must be a 24-character MongoDB ObjectId.")
    return ObjectId(value)


def validate_task(data, *, partial=False, import_row=False):
    if not isinstance(data, dict) or (partial and not data):
        raise ApiError("invalid_input", "Provide task fields in a JSON object.")
    fields = set(TASK_FIELDS)
    if not import_row:
        fields.update(("status", "priority_override"))
    if data.keys() - fields:
        raise ApiError("invalid_input", "One or more fields are unsupported.")
    if not partial and "title" not in data:
        raise ApiError("invalid_input", "Title is required.")

    clean = {} if partial or import_row else DEFAULTS.copy()
    for field, value in data.items():
        if field in TEXT_LIMITS:
            if not isinstance(value, str) or "\x00" in value:
                raise ApiError("invalid_input", f"{field.capitalize()} must be text without null characters.")
            value = value.strip()
            if field == "title" and not value:
                raise ApiError("invalid_input", "Title is required.")
            if len(value) > TEXT_LIMITS[field]:
                raise ApiError("invalid_input", f"{field.capitalize()} must be at most {TEXT_LIMITS[field]} characters.")
        elif field == "due_date" and value is not None:
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ApiError("invalid_input", "Due date must use YYYY-MM-DD.")
            try:
                date.fromisoformat(value)
            except ValueError:
                raise ApiError("invalid_input", "Due date must be a valid calendar date.") from None
        elif field == "estimated_minutes" and value is not None:
            if type(value) is not int or not 1 <= value <= 10080:
                raise ApiError("invalid_input", "Estimated minutes must be a whole number from 1 to 10080.")
        elif field == "status" and value not in STATUSES:
            raise ApiError("invalid_input", "Status must be pending or completed.")
        elif field == "priority_override" and value is not None and value not in PRIORITIES:
            raise ApiError("invalid_input", "Priority override must be low, medium, high, critical, or null.")
        clean[field] = value
    return clean


def new_task(data):
    timestamp = now()
    return {**DEFAULTS, **data, "revision": 1, "created_at": timestamp,
            "updated_at": timestamp, "analysis_status": "pending",
            "analysis_current": False, "ai_analysis": None}


def utc_iso(value):
    return value.replace(tzinfo=UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
