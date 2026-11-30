from flask import jsonify


class ApiError(Exception):
    def __init__(self, code, message, status=400, *, details=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


def error_response(error):
    body = {"code": error.code, "message": str(error)}
    if error.details is not None:
        body["details"] = error.details
    return jsonify(error=body), error.status
