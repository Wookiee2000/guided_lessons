# -*- coding: utf-8 -*-
"""Cross-platform path helpers for matching layer sources. Pure Python.

Windows paths are compared case-insensitively and with either slash; Linux
paths are compared exactly (after normalisation).
"""

import ntpath
import os
import posixpath


def split_ogr_source(source):
    """Split an OGR-style source ``path|layername=x|...`` into (path, layer_name).

    This is a fallback; the plugin prefers QgsProviderRegistry.decodeUri().
    """
    if not source:
        return "", None
    parts = source.split("|")
    layer_name = None
    for part in parts[1:]:
        key, _, value = part.partition("=")
        if key.strip().lower() == "layername":
            layer_name = value
    return parts[0], layer_name


def normalise_path(path, windows=None):
    """Return a canonical form of ``path`` for comparison.

    ``windows`` forces Windows (True) or POSIX (False) rules; by default the
    rules of the running operating system are used.
    """
    if windows is None:
        windows = os.name == "nt"
    if windows:
        mod = ntpath
        path = path.replace("/", "\\")
    else:
        mod = posixpath
    if mod is os.path:
        path = os.path.abspath(path)
    path = mod.normpath(path)
    if windows:
        path = path.casefold()
    return path


def same_file(path_a, path_b, windows=None):
    """True if both paths refer to the same file."""
    if not path_a or not path_b:
        return False
    if normalise_path(path_a, windows) == normalise_path(path_b, windows):
        return True
    if windows is None:  # only touch the file system for real local paths
        try:
            return os.path.samefile(path_a, path_b)
        except (OSError, ValueError):
            return False
    return False


def same_file_name(path_a, path_b, windows=None):
    """True if the final path components match (used for friendly hints)."""
    if windows is None:
        windows = os.name == "nt"
    mod = ntpath if windows else posixpath
    a = mod.basename(path_a.replace("/", "\\") if windows else path_a)
    b = mod.basename(path_b.replace("/", "\\") if windows else path_b)
    return a.casefold() == b.casefold() if windows else a == b
