# -*- coding: utf-8 -*-
"""Progress storage interface. Pure Python: no QGIS imports.

The plugin uses a QgsSettings-backed store (qgis_integration/progress.py);
tests use :class:`MemoryProgressStore`. Records are small dicts::

    {"status": "not_started" | "in_progress" | "completed",
     "step_index": int, "step_count": int, "ever_completed": bool}
"""

import json

from .engine import COMPLETED, IN_PROGRESS, NOT_STARTED

EMPTY_RECORD = {"status": NOT_STARTED, "step_index": 0, "step_count": 0,
                "ever_completed": False}


def decode_record(text):
    """Parse a stored record, falling back to 'not started' if it is damaged."""
    try:
        data = json.loads(text) if text else {}
    except (TypeError, ValueError):
        data = {}
    if not isinstance(data, dict) or data.get("status") not in (NOT_STARTED, IN_PROGRESS, COMPLETED):
        return dict(EMPTY_RECORD)
    record = dict(EMPTY_RECORD)
    record["status"] = data["status"]
    for key in ("step_index", "step_count"):
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            record[key] = value
    record["ever_completed"] = bool(data.get("ever_completed")) or record["status"] == COMPLETED
    return record


def encode_record(record):
    return json.dumps(record, sort_keys=True)


def merge_completed(previous, new):
    """Once a lesson has been completed, keep showing it as completed even if
    the learner starts it again and leaves part-way through."""
    merged = dict(new)
    merged["ever_completed"] = bool(previous.get("ever_completed")
                                    or previous.get("status") == COMPLETED
                                    or new.get("status") == COMPLETED)
    return merged


class MemoryProgressStore(object):
    def __init__(self):
        self._data = {}

    def load(self, lesson_id):
        return decode_record(self._data.get(lesson_id))

    def save(self, lesson_id, record):
        self._data[lesson_id] = encode_record(record)

    def clear(self, lesson_id):
        self._data.pop(lesson_id, None)
