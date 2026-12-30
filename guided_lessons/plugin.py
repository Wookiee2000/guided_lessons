# -*- coding: utf-8 -*-
"""Guided Lessons plugin: toolbar button, Plugins menu entry and the dock."""

import os

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .dock import GuidedLessonsDock
from .qgis_integration.controller import LessonController
from .qgis_integration.progress import SettingsGameStore, SettingsProgressStore

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
MENU_NAME = "&Guided Lessons"
FIRST_RUN_KEY = "GuidedLessons/first_run_done"


class GuidedLessonsPlugin(object):
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.controller = None

    def initGui(self):
        icon = QIcon(os.path.join(PLUGIN_DIR, "icon.png"))
        self.action = QAction(icon, "Guided Lessons", self.iface.mainWindow())
        self.action.setObjectName("GuidedLessonsToggleAction")
        self.action.setToolTip("Show or hide the Guided Lessons panel")
        self.action.setCheckable(True)
        self.action.triggered.connect(self._toggle_dock)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu(MENU_NAME, self.action)

        self.controller = LessonController(self.iface, PLUGIN_DIR, SettingsProgressStore(),
                                           game_store=SettingsGameStore())
        self.dock = GuidedLessonsDock(self.controller, self.iface.mainWindow())
        self.dock.visibilityChanged.connect(self._sync_action)
        # Created at start-up so QGIS can restore its saved position; docked on
        # the right by default, like other tool panels.
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)

        settings = QgsSettings()
        if settings.value(FIRST_RUN_KEY, False, type=bool):
            self.dock.hide()
        else:
            settings.setValue(FIRST_RUN_KEY, True)
            self.dock.show()
            self.dock.raise_()
        self._sync_action()

    def _sync_action(self, *_args):
        if self.action is not None and self.dock is not None:
            self.action.setChecked(self.dock.isVisible())

    def _toggle_dock(self, *_args):
        if self.dock is None:
            return
        # A dock tabbed behind another panel is "visible" but not on screen:
        # bring it to the front rather than hiding it.
        if self.dock.isVisible() and not self.dock.visibleRegion().isEmpty():
            self.dock.hide()
        else:
            self.dock.show()
            self.dock.raise_()
        self._sync_action()

    def unload(self):
        if self.controller is not None:
            if self.dock is not None:
                try:
                    self.controller.runChanged.disconnect(self.dock.refresh)
                    self.controller.feedback.disconnect(self.dock._show_feedback)
                    self.controller.rewarded.disconnect(self.dock._show_reward)
                except (TypeError, RuntimeError):
                    pass
            self.controller.shutdown()  # disconnects every QGIS signal
            self.controller.deleteLater()
            self.controller = None
        if self.dock is not None:
            try:
                self.dock.visibilityChanged.disconnect(self._sync_action)
            except (TypeError, RuntimeError):
                pass
            self.iface.removeDockWidget(self.dock)
            self.dock.setParent(None)
            self.dock.deleteLater()
            self.dock = None
        if self.action is not None:
            self.iface.removePluginMenu(MENU_NAME, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
