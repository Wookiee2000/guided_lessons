# -*- coding: utf-8 -*-
"""Validation and parsing of lesson files (format version 1).

Pure Python: no QGIS imports. Lessons are data only; nothing in a lesson file
is ever executed.
"""

import math

from . import schema


class LessonValidationError(ValueError):
    """Raised when a lesson file does not follow the lesson format."""

    def __init__(self, errors):
        self.errors = list(errors)
        super(LessonValidationError, self).__init__("; ".join(self.errors))


class Check(object):
    def __init__(self, type_name, params):
        self.type = type_name
        self.params = dict(params)

    @property
    def is_manual(self):
        return self.type == "manual"


class SetupAction(object):
    def __init__(self, action, params):
        self.action = action
        self.params = dict(params)


class Step(object):
    def __init__(self, step_id, title, instruction, check, hint=None, xp=None,
                 highlight=None):
        self.id = step_id
        self.title = title
        self.instruction = instruction
        self.check = check
        self.hint = hint
        if xp is None:
            xp = (schema.DEFAULT_STEP_XP_MANUAL if check.is_manual
                  else schema.DEFAULT_STEP_XP_AUTOMATIC)
        self.xp = xp
        self.highlight = dict(highlight) if highlight else None


class Lesson(object):
    def __init__(self, lesson_id, title, summary, objective, estimated_minutes,
                 order, steps, practice_data=(), setup=(), author=None,
                 source_path=None, completion_xp=None, badge=None):
        self.id = lesson_id
        self.title = title
        self.summary = summary
        self.objective = objective
        self.estimated_minutes = estimated_minutes
        self.order = order
        self.steps = tuple(steps)
        self.practice_data = tuple(practice_data)
        self.setup = tuple(setup)
        self.author = author
        self.source_path = source_path
        self.completion_xp = (schema.DEFAULT_COMPLETION_XP if completion_xp is None
                              else completion_xp)
        self.badge = dict(badge) if badge else None

    @property
    def max_xp(self):
        """Most XP this lesson can give (every step plus the completion bonus)."""
        return sum(step.xp for step in self.steps) + self.completion_xp

    def setup_actions(self):
        return [action.action for action in self.setup]

    def __repr__(self):
        return "Lesson(%r)" % self.id


def _is_comment_key(key):
    return isinstance(key, str) and key.startswith("_comment")


def _strip_comments(mapping):
    return dict((k, v) for k, v in mapping.items() if not _is_comment_key(k))


def _is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_text(errors, path, value, max_length, required=True):
    if value is None and not required:
        return
    if not isinstance(value, str):
        errors.append("%s: must be text" % path)
    elif not value.strip():
        errors.append("%s: must not be empty" % path)
    elif len(value) > max_length:
        errors.append("%s: is too long (%d characters, maximum %d)"
                      % (path, len(value), max_length))


def _check_keys(errors, path, mapping, required, optional):
    for key in required:
        if key not in mapping:
            errors.append("%s: missing required field '%s'" % (path, key))
    allowed = set(required) | set(optional)
    for key in mapping:
        if key not in allowed:
            errors.append("%s: unknown field '%s' (allowed: %s)"
                          % (path, key, ", ".join(sorted(allowed)) or "none"))


def _validate_param(errors, path, spec, value, practice_data):
    kind = spec.kind
    if kind in ("string", "crs", "practice_file", "badge_id"):
        if not isinstance(value, str) or not value.strip():
            errors.append("%s: must be non-empty text" % path)
            return
        if len(value) > spec.max_length:
            errors.append("%s: is too long (maximum %d characters)" % (path, spec.max_length))
        if kind == "badge_id" and not schema.ID_PATTERN.match(value):
            errors.append("%s: must be lower-case letters, digits and underscores (got %r)"
                          % (path, value))
        if kind == "crs" and not schema.CRS_PATTERN.match(value):
            errors.append("%s: must look like \"EPSG:27700\" (got %r)" % (path, value))
        if kind == "practice_file" and practice_data is not None and value not in practice_data:
            errors.append("%s: %r is not listed in the lesson's 'practice_data'" % (path, value))
    elif kind == "number":
        if not _is_number(value):
            errors.append("%s: must be a number" % path)
            return
        if spec.minimum is not None and value < spec.minimum:
            errors.append("%s: must be at least %s" % (path, spec.minimum))
        if spec.maximum is not None and value > spec.maximum:
            errors.append("%s: must be at most %s" % (path, spec.maximum))
    elif kind == "integer":
        if not _is_int(value):
            errors.append("%s: must be a whole number" % path)
            return
        if spec.minimum is not None and value < spec.minimum:
            errors.append("%s: must be at least %s" % (path, spec.minimum))
        if spec.maximum is not None and value > spec.maximum:
            errors.append("%s: must be at most %s" % (path, spec.maximum))
    elif kind == "boolean":
        if not isinstance(value, bool):
            errors.append("%s: must be true or false" % path)
    elif kind == "scalar":
        if not (isinstance(value, str) or _is_number(value)):
            errors.append("%s: must be text or a number" % path)
        elif isinstance(value, str) and not value.strip():
            errors.append("%s: must not be empty" % path)
    elif kind == "choice":
        if value not in spec.choices:
            errors.append("%s: must be one of %s (got %r)"
                          % (path, ", ".join(spec.choices), value))
    elif kind == "coords2":
        if (not isinstance(value, list) or len(value) != 2
                or not all(_is_number(v) for v in value)):
            errors.append("%s: must be a list of two numbers [x, y]" % path)
    elif kind == "bbox":
        if (not isinstance(value, list) or len(value) != 4
                or not all(_is_number(v) for v in value)):
            errors.append("%s: must be a list of four numbers [xmin, ymin, xmax, ymax]" % path)
        elif value[0] >= value[2] or value[1] >= value[3]:
            errors.append("%s: xmin must be less than xmax and ymin less than ymax" % path)
    else:  # pragma: no cover - programming error in schema.py
        errors.append("%s: unsupported parameter kind %r" % (path, kind))


def _validate_typed_object(errors, path, obj, type_key, registry, label,
                           practice_data, nested_params):
    """Validate a check ({type, params}) or a setup action ({action, ...})."""
    if not isinstance(obj, dict):
        errors.append("%s: must be an object" % path)
        return None, {}
    obj = _strip_comments(obj)
    type_name = obj.get(type_key)
    if not isinstance(type_name, str):
        errors.append("%s: missing or invalid '%s'" % (path, type_key))
        return None, {}
    spec = registry.get(type_name)
    if spec is None:
        errors.append("%s.%s: unknown %s %r (known: %s)"
                      % (path, type_key, label, type_name, ", ".join(sorted(registry))))
        return None, {}

    if nested_params:
        _check_keys(errors, path, obj, (type_key,), ("params",))
        params = obj.get("params", {})
        params_path = path + ".params"
        if not isinstance(params, dict):
            errors.append("%s: must be an object" % params_path)
            return type_name, {}
        params = _strip_comments(params)
    else:
        params = dict((k, v) for k, v in obj.items() if k != type_key)
        params_path = path

    allowed = [p.name for p in spec.params]
    for key in params:
        if key not in allowed:
            errors.append("%s: unknown parameter '%s' for %s %r (allowed: %s)"
                          % (params_path, key, label, type_name,
                             ", ".join(allowed) or "none"))
    for p in spec.params:
        if p.name in params:
            _validate_param(errors, "%s.%s" % (params_path, p.name), p,
                            params[p.name], practice_data)
        elif p.required:
            errors.append("%s: missing required parameter '%s' for %s %r"
                          % (params_path, p.name, label, type_name))
    if spec.rules is not None:
        for message in spec.rules(params):
            errors.append("%s: %s" % (params_path, message))
    return type_name, params


def _validate_plain_object(errors, path, obj, spec, practice_data):
    """Validate an object whose keys are exactly ``spec``'s parameters."""
    if not isinstance(obj, dict):
        errors.append("%s: must be an object" % path)
        return
    obj = _strip_comments(obj)
    allowed = [p.name for p in spec.params]
    for key in obj:
        if key not in allowed:
            errors.append("%s: unknown field '%s' (allowed: %s)" % (path, key, ", ".join(allowed)))
    for p in spec.params:
        if p.name in obj:
            _validate_param(errors, "%s.%s" % (path, p.name), p, obj[p.name], practice_data)
        elif p.required:
            errors.append("%s: missing required field '%s'" % (path, p.name))


def _validate_xp(errors, path, value):
    if not _is_int(value) or not 0 <= value <= schema.MAX_XP:
        errors.append("%s: must be a whole number from 0 to %d" % (path, schema.MAX_XP))


def validate_lesson(data, available_data_files=None, known_check_types=None):
    """Return a list of human-readable error messages (empty if valid).

    ``available_data_files``: optional collection of file names present in the
    plugin's data folder; if given, every 'practice_data' entry must exist.
    ``known_check_types``: optional collection restricting which check types
    are accepted (used by the plugin to match the implemented check types).
    """
    errors = []
    if not isinstance(data, dict):
        return ["lesson: the file must contain a JSON object ({ ... })"]
    data = _strip_comments(data)
    _check_keys(errors, "lesson", data, schema.LESSON_REQUIRED_KEYS,
                schema.LESSON_OPTIONAL_KEYS)

    version = data.get("format_version")
    if "format_version" in data and (not _is_int(version)
                                     or version not in schema.SUPPORTED_FORMAT_VERSIONS):
        errors.append("format_version: unsupported value %r (this plugin supports %s)"
                      % (version, ", ".join(str(v) for v in schema.SUPPORTED_FORMAT_VERSIONS)))
        return errors  # do not guess at the rest of an unknown format

    lesson_id = data.get("id")
    if "id" in data and (not isinstance(lesson_id, str) or not schema.ID_PATTERN.match(lesson_id)):
        errors.append("id: must be lower-case letters, digits and underscores, "
                      "starting with a letter or digit (got %r)" % (lesson_id,))
    if "title" in data:
        _check_text(errors, "title", data.get("title"), schema.MAX_TITLE_LENGTH)
    for key in ("summary", "objective"):
        if key in data:
            _check_text(errors, key, data.get(key), schema.MAX_SUMMARY_LENGTH)
    if "author" in data:
        _check_text(errors, "author", data.get("author"), schema.MAX_TITLE_LENGTH)
    minutes = data.get("estimated_minutes")
    if "estimated_minutes" in data and (not _is_int(minutes) or not 1 <= minutes <= 240):
        errors.append("estimated_minutes: must be a whole number from 1 to 240")
    if "order" in data and not _is_int(data.get("order")):
        errors.append("order: must be a whole number")
    if "completion_xp" in data:
        _validate_xp(errors, "completion_xp", data["completion_xp"])

    practice_data = data.get("practice_data", [])
    if not isinstance(practice_data, list):
        errors.append("practice_data: must be a list of file names")
        practice_data = []
    for i, name in enumerate(practice_data):
        path = "practice_data[%d]" % i
        if not isinstance(name, str) or not schema.FILE_NAME_PATTERN.match(name):
            errors.append("%s: must be a plain file name (no folders), got %r" % (path, name))
        elif available_data_files is not None and name not in available_data_files:
            errors.append("%s: %r was not found in the plugin's data folder" % (path, name))
    if len(set(n for n in practice_data if isinstance(n, str))) != len(practice_data):
        errors.append("practice_data: contains duplicate file names")
    names = set(n for n in practice_data if isinstance(n, str))
    if "badge" in data:
        _validate_plain_object(errors, "badge", data["badge"], schema.BADGE, names)

    setup = data.get("setup", [])
    if not isinstance(setup, list):
        errors.append("setup: must be a list of actions")
        setup = []
    seen_copy = False
    for i, action in enumerate(setup):
        path = "setup[%d]" % i
        name, _ = _validate_typed_object(errors, path, action, "action",
                                         schema.SETUP_ACTIONS, "setup action",
                                         names, nested_params=False)
        if name == "new_project" and i != 0:
            errors.append("%s: 'new_project' must be the first setup action" % path)
        if name == "copy_practice_data":
            if seen_copy:
                errors.append("%s: 'copy_practice_data' appears more than once" % path)
            if not names:
                errors.append("%s: 'copy_practice_data' needs a non-empty 'practice_data' list" % path)
            seen_copy = True
        if name == "load_layer" and not seen_copy:
            errors.append("%s: 'load_layer' needs 'copy_practice_data' earlier in the list" % path)

    check_registry = schema.CHECK_TYPES
    if known_check_types is not None:
        check_registry = dict((k, v) for k, v in schema.CHECK_TYPES.items()
                              if k in known_check_types)

    steps = data.get("steps")
    if "steps" in data:
        if not isinstance(steps, list) or not steps:
            errors.append("steps: must be a non-empty list")
            steps = []
        elif len(steps) > schema.MAX_STEPS:
            errors.append("steps: too many steps (maximum %d)" % schema.MAX_STEPS)
        step_ids = set()
        for i, step in enumerate(steps):
            path = "steps[%d]" % i
            if not isinstance(step, dict):
                errors.append("%s: must be an object" % path)
                continue
            step = _strip_comments(step)
            _check_keys(errors, path, step, schema.STEP_REQUIRED_KEYS, schema.STEP_OPTIONAL_KEYS)
            step_id = step.get("id")
            if "id" in step:
                if not isinstance(step_id, str) or not schema.ID_PATTERN.match(step_id):
                    errors.append("%s.id: must be lower-case letters, digits and "
                                  "underscores (got %r)" % (path, step_id))
                elif step_id in step_ids:
                    errors.append("%s.id: duplicate step id %r" % (path, step_id))
                else:
                    step_ids.add(step_id)
            if "title" in step:
                _check_text(errors, path + ".title", step.get("title"), schema.MAX_TITLE_LENGTH)
            if "instruction" in step:
                _check_text(errors, path + ".instruction", step.get("instruction"),
                            schema.MAX_TEXT_LENGTH)
            if "hint" in step:
                _check_text(errors, path + ".hint", step.get("hint"), schema.MAX_TEXT_LENGTH)
            if "xp" in step:
                _validate_xp(errors, path + ".xp", step["xp"])
            if "highlight" in step:
                _validate_plain_object(errors, path + ".highlight", step["highlight"],
                                       schema.HIGHLIGHT, names)
            if "check" in step:
                _validate_typed_object(errors, path + ".check", step["check"], "type",
                                       check_registry, "check type", names,
                                       nested_params=True)
    return errors


def parse_lesson(data, source_path=None, available_data_files=None, known_check_types=None):
    """Validate ``data`` and build a :class:`Lesson`. Raises LessonValidationError."""
    errors = validate_lesson(data, available_data_files, known_check_types)
    if errors:
        raise LessonValidationError(errors)
    data = _strip_comments(data)
    steps = []
    for raw in data["steps"]:
        raw = _strip_comments(raw)
        check_raw = _strip_comments(raw["check"])
        check = Check(check_raw["type"], _strip_comments(check_raw.get("params", {})))
        highlight = _strip_comments(raw["highlight"]) if "highlight" in raw else None
        steps.append(Step(raw["id"], raw["title"].strip(), raw["instruction"], check,
                          raw.get("hint"), xp=raw.get("xp"), highlight=highlight))
    setup = []
    for raw in data.get("setup", []):
        raw = _strip_comments(raw)
        setup.append(SetupAction(raw["action"],
                                 dict((k, v) for k, v in raw.items() if k != "action")))
    return Lesson(
        data["id"], data["title"].strip(), data["summary"].strip(), data["objective"].strip(),
        data["estimated_minutes"], data["order"], steps,
        practice_data=data.get("practice_data", []), setup=setup,
        author=data.get("author"), source_path=source_path,
        completion_xp=data.get("completion_xp"),
        badge=_strip_comments(data["badge"]) if "badge" in data else None)
