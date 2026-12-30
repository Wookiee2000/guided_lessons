# -*- coding: utf-8 -*-
"""Decide how to continue a half-finished lesson. Pure Python: no QGIS imports.

When a learner chooses "Continue", the project may no longer be the one the
lesson set up (QGIS was restarted, another project was opened, layers were
removed). ``plan_resume`` looks at the data sources of the layers currently in
the project and tells the controller whether the lesson's setup must be run
again before jumping to the saved step.
"""

import ntpath
import posixpath
import os

from .paths import normalise_path


class ResumePlan(object):
    """``needs_setup``: run the setup actions again before resuming.
    ``folder``: the working folder the project's layers come from (or None)."""

    def __init__(self, needs_setup, folder=None):
        self.needs_setup = bool(needs_setup)
        self.folder = folder

    def __repr__(self):
        return "ResumePlan(needs_setup=%r, folder=%r)" % (self.needs_setup, self.folder)


def expected_layers(lesson):
    """(source, layer_name) for every ``load_layer`` setup action."""
    return [(a.params["source"], a.params.get("layer_name"))
            for a in lesson.setup if a.action == "load_layer"]


def _path_module(windows):
    if windows is None:
        windows = os.name == "nt"
    return (ntpath if windows else posixpath), windows


def is_lesson_working_folder(folder, root, lesson_id, windows=None):
    """True if ``folder`` is ``<root>/<lesson_id>`` or ``<root>/<lesson_id>_<digits>``
    (the fallback name used when the old folder was locked)."""
    if not folder or not root:
        return False
    mod, windows = _path_module(windows)
    folder = folder.replace("/", "\\") if windows else folder
    parent, name = mod.split(mod.normpath(folder))
    if normalise_path(parent, windows) != normalise_path(root, windows):
        return False
    if windows:
        name, lesson_id = name.casefold(), lesson_id.casefold()
    if name == lesson_id:
        return True
    prefix = lesson_id + "_"
    return name.startswith(prefix) and name[len(prefix):].isdigit()


def plan_resume(lesson, layer_sources, root, windows=None):
    """Return a ResumePlan for ``lesson``.

    ``layer_sources`` is an iterable of (path, layer_name) for the vector layers
    in the current project. Setup is needed only if the lesson loads layers
    itself and they are not all present from one of its working folders.
    Lessons that load no layers (the learner adds them) never need setup:
    resuming just reuses whichever working folder the project points to.
    """
    mod, windows = _path_module(windows)
    found = {}  # normalised folder -> (folder, [(file name, layer name)])
    for path, layer_name in layer_sources:
        if not path:
            continue
        native = path.replace("/", "\\") if windows else path
        folder, file_name = mod.split(native)
        if not is_lesson_working_folder(folder, root, lesson.id, windows):
            continue
        key = normalise_path(folder, windows)
        found.setdefault(key, (folder, []))[1].append((file_name, layer_name))

    def _same(a, b):
        return a.casefold() == b.casefold() if windows else a == b

    def _has(entries, source, layer_name):
        for file_name, inner in entries:
            if not _same(file_name, source):
                continue
            # A single-table file may report no inner layer name at all.
            if not layer_name or not inner or inner.casefold() == layer_name.casefold():
                return True
        return False

    targets = expected_layers(lesson)
    if not targets:
        folder = next(iter(found.values()))[0] if found else None
        return ResumePlan(False, folder)
    for folder, entries in found.values():
        if all(_has(entries, source, name) for source, name in targets):
            return ResumePlan(False, folder)
    return ResumePlan(True, None)
