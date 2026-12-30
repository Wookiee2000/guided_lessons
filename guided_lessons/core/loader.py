# -*- coding: utf-8 -*-
"""Discovery of lesson files on disk. Pure Python: no QGIS imports.

A lesson is either ``<lessons_dir>/<name>.json`` or
``<lessons_dir>/<name>/lesson.json``. Files and folders whose names start with
``_`` or ``.`` are ignored. Invalid lessons are reported as problems and
skipped; they never stop the other lessons from loading.
"""

import json
import os

from .lesson_format import LessonValidationError, parse_lesson


class LessonProblem(object):
    """A lesson file that could not be loaded, with the reasons why."""

    def __init__(self, path, messages):
        self.path = path
        self.messages = list(messages)

    def __str__(self):
        return "%s:\n  - %s" % (self.path, "\n  - ".join(self.messages))


class DiscoveryResult(object):
    def __init__(self, lessons, problems):
        self.lessons = lessons
        self.problems = problems


def find_lesson_files(lessons_dir):
    """Return candidate lesson file paths, sorted by name for determinism."""
    if not os.path.isdir(lessons_dir):
        return []
    found = []
    for name in sorted(os.listdir(lessons_dir)):
        if name.startswith((".", "_")):
            continue
        path = os.path.join(lessons_dir, name)
        if os.path.isfile(path) and name.lower().endswith(".json"):
            found.append(path)
        elif os.path.isdir(path):
            candidate = os.path.join(path, "lesson.json")
            if os.path.isfile(candidate):
                found.append(candidate)
    return found


def read_json_file(path):
    """Read a UTF-8 JSON file (a byte-order mark is tolerated).

    Raises LessonValidationError with a readable message on failure.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except UnicodeDecodeError as exc:
        raise LessonValidationError(["file is not valid UTF-8 text (%s)" % exc])
    except ValueError as exc:  # json.JSONDecodeError is a ValueError
        line = getattr(exc, "lineno", None)
        col = getattr(exc, "colno", None)
        msg = getattr(exc, "msg", str(exc))
        where = " at line %s, column %s" % (line, col) if line else ""
        raise LessonValidationError(["invalid JSON%s: %s" % (where, msg)])
    except OSError as exc:
        raise LessonValidationError(["could not read file: %s" % exc])


def load_lesson_file(path, available_data_files=None, known_check_types=None):
    data = read_json_file(path)
    return parse_lesson(data, source_path=path, available_data_files=available_data_files,
                        known_check_types=known_check_types)


def list_data_files(data_dir):
    if not data_dir or not os.path.isdir(data_dir):
        return set()
    return set(n for n in os.listdir(data_dir) if os.path.isfile(os.path.join(data_dir, n)))


def discover_lessons(lessons_dir, data_dir=None, known_check_types=None):
    """Load every valid lesson in ``lessons_dir``, sorted by (order, title, id)."""
    available = list_data_files(data_dir) if data_dir is not None else None
    lessons = []
    problems = []
    seen = {}
    for path in find_lesson_files(lessons_dir):
        try:
            lesson = load_lesson_file(path, available, known_check_types)
        except LessonValidationError as exc:
            problems.append(LessonProblem(path, exc.errors))
            continue
        if lesson.id in seen:
            problems.append(LessonProblem(path, [
                "duplicate lesson id %r (already used by %s); this file was skipped"
                % (lesson.id, seen[lesson.id])]))
            continue
        seen[lesson.id] = path
        lessons.append(lesson)
    lessons.sort(key=lambda l: (l.order, l.title.casefold(), l.id))
    return DiscoveryResult(lessons, problems)
