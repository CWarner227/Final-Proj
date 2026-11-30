from flask import Blueprint, current_app, jsonify, request, url_for
from pymongo import ReturnDocument

from app.database import store
from app.errors import ApiError
from app.models.task import PRIORITIES, STATUSES, TASK_FIELDS, new_task, now, object_id, utc_iso, validate_task
from app.services.ai_service import AIError, SENTIMENTS
from app.services.import_service import MAX_TASKS, parse_file, parse_text, validate_rows
from app.services.prioritizer import calculate_priority, ranking_key, recommendation_key

bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")
SORTS = {
    "priority": ranking_key, "due_date": lambda task: task["due_date"],
    "title": lambda task: task["title"].casefold(), "created_at": lambda task: task["created_at"],
    "updated_at": lambda task: task["updated_at"],
}


def serialize(task, *, today=None):
    public = {key: value for key, value in task.items() if key not in {"_id", "revision"}}
    public.update(calculate_priority(task, today=today))
    return {**public, "id": str(task["_id"]), "created_at": utc_iso(task["created_at"]),
            "updated_at": utc_iso(task["updated_at"])}


def task_view(query):
    today = now().date()
    return [serialize(task, today=today) for task in store().tasks.find(query)]


def require_task(identifier):
    task = store().tasks.find_one({"_id": object_id(identifier)})
    if task is None:
        raise ApiError("not_found", "Task not found.", 404)
    return task


def stored_priority(task):
    priority = calculate_priority(task)
    return {key: priority[key] for key in ("priority_score", "priority_level")}


def insert_documents(rows):
    documents = [new_task(row) for row in rows]
    for document in documents:
        document.update(stored_priority(document))
    store().tasks.insert_many(documents)
    return documents


def update_document(task, changes):
    changes.update(stored_priority({**task, **changes}))
    changes["updated_at"] = now()
    collection = store().tasks
    updated = collection.find_one_and_update(
        {"_id": task["_id"], "revision": task["revision"]},
        {"$set": changes, "$inc": {"revision": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        require_task(task["_id"])
        raise ApiError("task_changed", "The task changed during this request. Refresh and try again.", 409)
    return updated


@bp.get("")
def list_tasks():
    filters = {}
    for name, allowed in (("status", STATUSES), ("priority", PRIORITIES), ("sentiment", (*SENTIMENTS, "unanalysed"))):
        value = request.args.get(name)
        if value is not None:
            if value not in allowed:
                raise ApiError("invalid_filter", f"Invalid {name} filter.")
            filters[name] = value
    sort = request.args.get("sort", "priority")
    order = request.args.get("order", "asc" if sort in {"due_date", "title"} else "desc")
    if sort not in SORTS or order not in {"asc", "desc"}:
        raise ApiError("invalid_sort", "Use a supported sort field and asc or desc order.")
    status = filters.get("status")
    category = request.args.get("category")
    query = {}
    if status is not None:
        query["status"] = status
    if category is not None:
        query["category"] = category

    tasks = task_view(query)
    if "priority" in filters:
        tasks = [task for task in tasks if task["priority_level"] == filters["priority"]]
    if "sentiment" in filters:
        tasks = [task for task in tasks if task_sentiment(task) == filters["sentiment"]]
    tasks.sort(key=lambda task: task["id"])
    if sort == "priority" and order == "desc":
        tasks.sort(key=recommendation_key)
    elif sort == "due_date":
        dated = [task for task in tasks if task["due_date"]]
        dated.sort(key=SORTS[sort], reverse=order == "desc")
        tasks = dated + [task for task in tasks if not task["due_date"]]
    else:
        tasks.sort(key=SORTS[sort], reverse=order == "desc")
    return jsonify(data=tasks)


def task_sentiment(task):
    if task.get("analysis_current") and task["ai_analysis"]:
        return task["ai_analysis"]["sentiment"]
    return "unanalysed"


@bp.get("/recommended")
def recommended():
    tasks = task_view({"status": "pending"})
    return jsonify(data=min(tasks, key=recommendation_key, default=None))


@bp.get("/<identifier>")
def get_task(identifier):
    return jsonify(data=serialize(require_task(identifier)))


@bp.post("")
def create_task():
    task = insert_documents([validate_task(request.get_json(silent=True))])[0]
    public = serialize(task)
    return jsonify(data=public), 201, {"Location": url_for("tasks.get_task", identifier=public["id"])}


@bp.patch("/<identifier>")
def edit_task(identifier):
    task = require_task(identifier)
    changes = validate_task(request.get_json(silent=True), partial=True)
    changes = {key: value for key, value in changes.items() if value != task.get(key)}
    if any(field in changes for field in TASK_FIELDS):
        changes["analysis_current"] = False
        changes["analysis_status"] = "outdated" if task.get("ai_analysis") else "pending"
    return jsonify(data=serialize(update_document(task, changes) if changes else task))


@bp.delete("/<identifier>")
def delete_task(identifier):
    result = store().tasks.delete_one({"_id": object_id(identifier)})
    if result.deleted_count == 0:
        raise ApiError("not_found", "Task not found.", 404)
    return "", 204


@bp.post("/import")
def import_tasks():
    preview = request.args.get("preview", "false")
    if preview not in {"true", "false"}:
        raise ApiError("invalid_input", "Preview must be true or false.")
    if request.mimetype == "multipart/form-data":
        if "file" not in request.files or len(request.files.getlist("file")) != 1:
            raise ApiError("invalid_input", "Upload one .txt or .csv file.")
        rows = parse_file(request.files["file"])
    else:
        payload = request.get_json(silent=True)
        if isinstance(payload, dict) and payload.keys() == {"text"}:
            rows = parse_text(payload["text"])
        elif isinstance(payload, dict) and payload.keys() == {"tasks"} and isinstance(payload["tasks"], list):
            rows = validate_rows(list(enumerate(payload["tasks"], 1)))
        else:
            raise ApiError("invalid_input", "Provide a file, pasted text, or a list of tasks.")
    if preview == "true":
        return jsonify(data=rows)
    return jsonify(data=[serialize(task) for task in insert_documents(rows)]), 201


def analyze_task(task, service):
    try:
        result = service.analyze(task)
    except AIError:
        update_document(task, {"analysis_status": "failed"})
        raise
    return update_document(task, {"ai_analysis": result, "analysis_status": "completed",
                                  "analysis_current": True})


def analysis_service():
    service = current_app.extensions["task_ai"]
    if not service.lock.acquire(blocking=False):
        raise ApiError("analysis_busy", "An analysis is already running. Try again when it finishes.", 429)
    return service


@bp.post("/<identifier>/analyze")
def analyze_one(identifier):
    task = require_task(identifier)
    service = analysis_service()
    try:
        return jsonify(data=serialize(analyze_task(task, service)))
    finally:
        service.lock.release()


@bp.post("/analyze-all")
def analyze_all():
    query = {"status": "pending"}
    requested_ids = None
    if request.get_data():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.keys() != {"ids"}:
            raise ApiError("invalid_input", "Provide an object containing an ids list.")
        values = payload["ids"]
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_TASKS or any(not isinstance(value, str) for value in values):
            raise ApiError("invalid_input", f"Provide between 1 and {MAX_TASKS} task IDs.")
        requested_ids = list(dict.fromkeys(object_id(value) for value in values))

    service = analysis_service()
    try:
        if requested_ids is not None:
            found = list(store().tasks.find({"_id": {"$in": requested_ids}}))
            if len(found) != len(requested_ids):
                raise ApiError("not_found", "One or more selected tasks were not found.", 404)
            query["_id"] = {"$in": requested_ids}
        model = "mock" if service.mode == "mock" else service.model
        query["$or"] = [{"analysis_status": {"$ne": "completed"}}, {"ai_analysis.model": {"$ne": model}}]
        collection = store().tasks
        candidates = list(collection.find(query).sort("created_at", 1).limit(MAX_TASKS + 1))
        summary = {"analyzed": 0, "failed": [], "remaining": int(len(candidates) > MAX_TASKS)}
        if summary["remaining"]:
            summary["remaining"] = collection.count_documents(query) - MAX_TASKS
        for task in candidates[:MAX_TASKS]:
            try:
                analyze_task(task, service)
                summary["analyzed"] += 1
            except ApiError as error:
                summary["failed"].append({"id": str(task["_id"]), "code": error.code, "message": str(error)})
                remaining = len(candidates[:MAX_TASKS]) - summary["analyzed"] - len(summary["failed"])
                summary["remaining"] += remaining
                raise ApiError(error.code, str(error), error.status, details=summary) from None
        return jsonify(data=summary)
    finally:
        service.lock.release()
