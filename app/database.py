from threading import Lock

from flask import current_app
from pymongo import ASCENDING, DESCENDING, MongoClient


class TaskStore:
    def __init__(self, uri, database=None):
        if database is None:
            client = MongoClient(uri, serverSelectionTimeoutMS=3000, tz_aware=True)
            database = client["taskpulse"]
        self.database = database
        self._indexed = False
        self._index_lock = Lock()

    def ping(self):
        self.database.command("ping")

    @property
    def tasks(self):
        collection = self.database["tasks"]
        with self._index_lock:
            if not self._indexed:
                collection.create_index([("status", ASCENDING), ("analysis_status", ASCENDING)])
                collection.create_index([("due_date", ASCENDING)])
                collection.create_index([("priority_score", DESCENDING)])
                self._indexed = True
        return collection


def store():
    return current_app.extensions["task_store"]
