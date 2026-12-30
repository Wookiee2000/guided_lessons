# -*- coding: utf-8 -*-
"""Progress stored locally with QgsSettings (per QGIS user profile)."""

from qgis.core import QgsSettings

from ..core.game import decode_state, encode_state
from ..core.progress import decode_record, encode_record

SETTINGS_PREFIX = "GuidedLessons/progress/"


class SettingsProgressStore(object):
    def load(self, lesson_id):
        return decode_record(QgsSettings().value(SETTINGS_PREFIX + lesson_id, "", type=str))

    def save(self, lesson_id, record):
        QgsSettings().setValue(SETTINGS_PREFIX + lesson_id, encode_record(record))

    def clear(self, lesson_id):
        QgsSettings().remove(SETTINGS_PREFIX + lesson_id)


GAME_KEY = "GuidedLessons/game"


class SettingsGameStore(object):
    """XP, levels and badges, stored with QgsSettings (per QGIS user profile)."""

    def load(self):
        return decode_state(QgsSettings().value(GAME_KEY, "", type=str))

    def save(self, state):
        QgsSettings().setValue(GAME_KEY, encode_state(state))
