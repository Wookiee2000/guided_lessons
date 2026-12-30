# -*- coding: utf-8 -*-
"""Connects the pure-Python lesson engine to QGIS: runs setup actions,
creates and evaluates checks (event-driven, debounced) and saves progress."""

import os

from qgis.core import Qgis, QgsMessageLog, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import QObject, QTimer, pyqtSignal

from ..core import engine, schema
from ..core.game import Game, MemoryGameStore
from ..core.loader import discover_lessons
from ..core.progress import merge_completed
from ..core.resume import is_lesson_working_folder, plan_resume
from ..core.working_copy import prepare_working_folder
from .checks import (CHECK_CLASSES, CheckContext, create_check, decode_layer_source,
                     find_practice_layers)
from .setup_actions import SetupCancelled, SetupError, run_setup, working_root

LOG_TAG = "Guided Lessons"
DEBOUNCE_MS = 300


def log(message, level=Qgis.MessageLevel.Info):
    QgsMessageLog.logMessage(message, LOG_TAG, level)


class LessonController(QObject):
    #: The run changed (new step, step passed, lesson completed, stopped...)
    runChanged = pyqtSignal()
    #: Feedback from the latest evaluation: (message, passed)
    feedback = pyqtSignal(str, bool)
    #: XP or badges were earned: a core.game.Reward
    rewarded = pyqtSignal(object)

    def __init__(self, iface, plugin_dir, progress_store, parent=None, game_store=None):
        super(LessonController, self).__init__(parent)
        self.game = Game(game_store if game_store is not None else MemoryGameStore())
        self.lesson_reward_xp = 0  # XP earned in the current run, for the summary
        self.lesson_reward_badges = []
        self.iface = iface
        self.lessons_dir = os.path.join(plugin_dir, "lessons")
        self.data_dir = os.path.join(plugin_dir, "data")
        self.progress_store = progress_store
        self.lessons = []
        self.problems = []
        self.run = None
        self.working_folder = None
        self._check = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self.evaluate_now)

        missing = set(schema.CHECK_TYPES) - set(CHECK_CLASSES)
        if missing:  # a programming error: schema and implementation disagree
            log("Check types without an implementation: %s" % ", ".join(sorted(missing)),
                Qgis.MessageLevel.Critical)

    # -- lessons -----------------------------------------------------------
    def load_lessons(self):
        result = discover_lessons(self.lessons_dir, self.data_dir,
                                  known_check_types=set(CHECK_CLASSES))
        self.lessons = result.lessons
        self.problems = result.problems
        self.game.set_lessons(self.lessons)
        for problem in self.problems:
            log("Lesson file skipped because it is not valid:\n%s" % problem,
                Qgis.MessageLevel.Warning)
        log("Loaded %d lesson(s)." % len(self.lessons))
        return self.lessons

    def progress_for(self, lesson):
        return self.progress_store.load(lesson.id)

    # -- running -----------------------------------------------------------
    def resume_plan(self, lesson):
        """How "Continue" would work now: does the project still hold this
        lesson's practice layers, or must its setup be run again?"""
        sources = [decode_layer_source(layer)
                   for layer in QgsProject.instance().mapLayers().values()
                   if isinstance(layer, QgsVectorLayer)]
        return plan_resume(lesson, sources, working_root())

    def start_lesson(self, lesson, confirm_new_project, resume_at=None):
        """Start ``lesson``. Returns True if started, False if the learner cancelled.

        Raises SetupError if setup failed. With ``resume_at`` the lesson
        continues at that step. If the project still holds the lesson's
        practice layers it is left exactly as it is; otherwise (QGIS was
        restarted, another project was opened...) the setup actions are run
        again first, so the step has the layers it needs.
        """
        self.stop()
        plan = self.resume_plan(lesson) if resume_at is not None else None
        if plan is None or plan.needs_setup:
            if plan is not None:
                log("Continuing lesson %r at step %d: its practice layers are not in the "
                    "project, so its setup is run again." % (lesson.id, resume_at + 1))
            try:
                folder = run_setup(lesson, self.iface, QgsProject.instance(), self.data_dir,
                                   confirm_new_project)
            except SetupCancelled:
                return False
            self.working_folder = folder
        else:
            self.working_folder = plan.folder or self._existing_working_folder(lesson)
        self.lesson_reward_xp = 0
        self.lesson_reward_badges = []
        self.run = engine.LessonRun(lesson, self._on_run_event)
        self.run.start(resume_at or 0)
        return True

    def _existing_working_folder(self, lesson):
        """The lesson's working folder on disk, re-created if it has gone."""
        root = working_root()
        folder = os.path.join(root, lesson.id)
        if os.path.isdir(folder) or not lesson.practice_data:
            return folder
        if os.path.isdir(root):  # a fallback "<id>_<digits>" folder, newest first
            others = sorted((name for name in os.listdir(root)
                             if is_lesson_working_folder(os.path.join(root, name), root,
                                                         lesson.id)), reverse=True)
            for name in others:
                if os.path.isdir(os.path.join(root, name)):
                    return os.path.join(root, name)
        return prepare_working_folder(root, lesson.id, lesson.practice_data, self.data_dir)

    def restart(self, confirm_new_project):
        if self.run is None:
            return False
        return self.start_lesson(self.run.lesson, confirm_new_project)

    def stop(self):
        """Stop the current lesson and disconnect from every QGIS signal."""
        self._timer.stop()
        self._release_check()
        self.run = None
        self.runChanged.emit()

    def shutdown(self):
        self.stop()
        try:
            self._timer.timeout.disconnect(self.evaluate_now)
        except (TypeError, RuntimeError):
            pass

    # -- learner actions -----------------------------------------------------
    def check_now(self):
        self._timer.stop()
        self.evaluate_now()

    def confirm_manual(self):
        if self.run is not None:
            self.run.confirm_manual()

    def next_step(self):
        if self.run is not None:
            self.run.next_step()

    def reveal_hint(self):
        return self.run is not None and self.run.reveal_hint()

    @property
    def current_check_is_automatic(self):
        return self._check is not None and self._check.automatic

    # -- internals -----------------------------------------------------------
    def _release_check(self):
        if self._check is not None:
            self._check.disconnect()
            self._check = None

    def _activate_current_step(self):
        self._release_check()
        step = self.run.current_step if self.run else None
        if step is None:
            return
        context = CheckContext(self.iface, QgsProject.instance(), self.working_folder)
        self._check = create_check(step.check, context)
        if self._check.automatic:
            self._check.connect(self.schedule_evaluation)
            self.schedule_evaluation()

    def schedule_evaluation(self):
        self._timer.start()

    def evaluate_now(self):
        if self.run is None or self._check is None or not self._check.automatic:
            return
        step = self.run.current_step
        if step is None or self.run.current_passed:
            return
        try:
            result = self._check.evaluate()
        except Exception as exc:  # never let a check crash QGIS
            log("Check %r on step %r failed: %s" % (step.check.type, step.id, exc),
                Qgis.MessageLevel.Warning)
            self.feedback.emit("This step could not be checked automatically. "
                               "Use \u201cI\u2019ve done this\u201d to continue.", False)
            return
        self.feedback.emit(result.message, result.passed)
        self.run.report_check(step.id, result.passed)

    def reset_all_progress(self):
        """Forget every lesson's progress and all XP and badges."""
        self.stop()
        for lesson in self.lessons:
            self.progress_store.clear(lesson.id)
        self.game.reset()
        self.runChanged.emit()

    def _reward(self, reward):
        if reward:
            self.lesson_reward_xp += reward.xp
            self.lesson_reward_badges.extend(reward.badges)
            self.rewarded.emit(reward)

    def flash_highlight(self, step=None):
        """Flash the step's "highlight" features on the map. Returns how many."""
        step = step or (self.run.current_step if self.run else None)
        spec = step.highlight if step is not None else None
        if not spec:
            return 0
        try:
            layers, _near = find_practice_layers(QgsProject.instance(), self.working_folder,
                                                 spec["source"], spec.get("layer_name"))
            wanted = spec["value"]
            wanted = wanted.casefold() if isinstance(wanted, str) else wanted
            count = 0
            canvas = self.iface.mapCanvas()
            for layer in layers:
                index = layer.fields().lookupField(spec["field"])
                if index < 0:
                    continue
                ids = []
                for feature in layer.getFeatures():
                    value = feature.attributes()[index]
                    value = value.casefold() if isinstance(value, str) else value
                    if value == wanted:
                        ids.append(feature.id())
                if ids:
                    canvas.flashFeatureIds(layer, ids)
                    count += len(ids)
            return count
        except Exception as exc:  # a highlight is a nicety: never break the lesson
            log("Could not highlight features for step %r: %s" % (step.id, exc),
                Qgis.MessageLevel.Warning)
            return 0

    def _on_run_event(self, event, run):
        if event == engine.EVENT_STEP_STARTED:
            self._activate_current_step()
        elif event in (engine.EVENT_STEP_PASSED, engine.EVENT_LESSON_COMPLETED):
            self._release_check()
        if event == engine.EVENT_STEP_PASSED:
            step = run.current_step
            self._reward(self.game.step_finished(run.lesson, step, True, step.id in run.hints_used))
        elif event == engine.EVENT_STEP_CONFIRMED:
            step = run.current_step
            self._reward(self.game.step_finished(run.lesson, step, False, step.id in run.hints_used))
        elif event == engine.EVENT_LESSON_COMPLETED:
            self._reward(self.game.lesson_completed(run))
        elif event == engine.EVENT_HINT_REVEALED:
            self.flash_highlight()
        if event != engine.EVENT_HINT_REVEALED:
            previous = self.progress_store.load(run.lesson.id)
            self.progress_store.save(run.lesson.id,
                                     merge_completed(previous, run.progress_record()))
        self.runChanged.emit()


__all__ = ["LessonController", "SetupError", "log", "LOG_TAG"]
