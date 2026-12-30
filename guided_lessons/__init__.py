# -*- coding: utf-8 -*-
"""Guided Lessons: interactive, guided tutorials for basic QGIS features.

Copyright (C) 2026 Guided Lessons contributors.
Licensed under the GNU General Public License, version 2 or (at your option)
any later version. See the LICENSE file.
"""


def classFactory(iface):  # noqa: N802 - name required by QGIS
    # Imported here so the pure-Python core can be tested without QGIS.
    from .plugin import GuidedLessonsPlugin
    return GuidedLessonsPlugin(iface)
