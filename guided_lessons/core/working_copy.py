# -*- coding: utf-8 -*-
"""Disposable working copies of practice data. Pure Python: no QGIS imports.

The bundled files in the plugin's ``data`` folder are never opened or
modified; each lesson start copies them into ``<root>/<lesson_id>``.
"""

import os
import shutil
import sys
import time


def _remove_tree(path):
    def _make_writable(func, target, _exc):
        os.chmod(target, 0o700)
        func(target)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_make_writable)
    else:
        shutil.rmtree(path, onerror=_make_writable)


def prepare_working_folder(root, lesson_id, file_names, data_dir):
    """Copy ``file_names`` from ``data_dir`` into a fresh folder and return it.

    If the previous working folder cannot be removed (on Windows a file that
    is still open in QGIS is locked), a new uniquely named folder is used
    instead, so a restart always gets pristine data.
    """
    os.makedirs(root, exist_ok=True)
    target = os.path.join(root, lesson_id)
    _cleanup_stale(root, lesson_id)
    if os.path.exists(target):
        try:
            _remove_tree(target)
        except OSError:
            target = os.path.join(root, "%s_%d" % (lesson_id, int(time.time() * 1000)))
    os.makedirs(target, exist_ok=True)
    for name in file_names:
        source = os.path.join(data_dir, name)
        if not os.path.isfile(source):
            raise IOError("Practice data file not found: %s" % source)
        destination = os.path.join(target, name)
        shutil.copyfile(source, destination)  # copyfile: do not copy read-only flags
    return target


def _cleanup_stale(root, lesson_id):
    """Best-effort removal of older uniquely named folders for this lesson."""
    prefix = lesson_id + "_"
    for name in os.listdir(root):
        suffix = name[len(prefix):]
        if name.startswith(prefix) and suffix.isdigit():
            try:
                _remove_tree(os.path.join(root, name))
            except OSError:
                pass
