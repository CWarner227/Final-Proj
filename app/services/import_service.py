import csv
import io
from pathlib import PurePath

from app.errors import ApiError
from app.models.task import TASK_FIELDS, validate_task

MAX_TASKS = 50
MAX_FILE_BYTES = 512 * 1024


def parse_text(text):
    if not isinstance(text, str):
        raise ApiError("invalid_input", "Pasted tasks must be text.")
    return validate_rows([(number, {"title": line}) for number, line in
                          enumerate(text.splitlines(), 1) if line.strip()])


def parse_csv(text):
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = [value.strip().lower() for value in next(reader, [])]
        if "title" not in header or len(set(header)) != len(header) or set(header) - set(TASK_FIELDS):
            raise ApiError("invalid_csv", "CSV must have a title header and only supported, distinct column names.")
        rows = []
        for values in reader:
            if not values or (len(values) == 1 and not values[0].strip() and len(header) > 1):
                continue
            if len(values) > len(header):
                raise ApiError("invalid_csv", f"CSV row ending on line {reader.line_num} has too many columns.")
            row = dict(zip(header, values))
            for field in ("due_date", "estimated_minutes"):
                if field in row:
                    row[field] = row[field].strip() or None
            minutes = row.get("estimated_minutes")
            if minutes is not None:
                if not minutes.isascii() or not minutes.isdecimal() or len(minutes) > 5:
                    raise ApiError("invalid_csv", f"CSV row ending on line {reader.line_num} has invalid estimated minutes.")
                row["estimated_minutes"] = int(minutes)
            rows.append((reader.line_num, row))
            if len(rows) > MAX_TASKS:
                break
    except csv.Error:
        raise ApiError("invalid_csv", "The CSV could not be read. Check its quoting and field lengths.") from None
    return validate_rows(rows)


def parse_file(upload):
    extension = PurePath(upload.filename or "").suffix.lower()
    if extension not in {".txt", ".csv"}:
        raise ApiError("unsupported_file", "Choose a .txt or .csv file.")
    raw = upload.stream.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ApiError("upload_too_large", "Files must be 512 KiB or smaller.", 413)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError("invalid_file", "Save the file as UTF-8 text and upload it again.") from None
    return parse_csv(text) if extension == ".csv" else parse_text(text)


def validate_rows(rows):
    if not rows or len(rows) > MAX_TASKS:
        raise ApiError("invalid_import_count", f"Import between 1 and {MAX_TASKS} tasks at a time.")
    clean = []
    for number, data in rows:
        try:
            clean.append(validate_task(data, import_row=True))
        except ApiError as error:
            raise ApiError("invalid_import_row", f"Row {number}: {error}") from None
    return clean
