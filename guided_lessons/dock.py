# -*- coding: utf-8 -*-
"""The Guided Lessons dockable panel (the view)."""

import html

from qgis.core import Qgis
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .core import engine
from .core.game import level_for
from .core.text_format import render
from .qgis_integration.controller import SetupError, log

PAGE_LIST, PAGE_LESSON, PAGE_DONE = range(3)
LESSON_ROLE = Qt.ItemDataRole.UserRole


def _browser(min_height=60):
    browser = QTextBrowser()
    browser.setOpenLinks(False)
    browser.setOpenExternalLinks(False)
    browser.setMinimumHeight(min_height)
    return browser


def _wrapped_label(text=""):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class GuidedLessonsDock(QDockWidget):
    OBJECT_NAME = "GuidedLessonsDock"

    def __init__(self, controller, parent=None):
        super(GuidedLessonsDock, self).__init__("Guided Lessons", parent)
        self.setObjectName(self.OBJECT_NAME)  # lets QGIS remember position/visibility
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea
                             | Qt.DockWidgetArea.RightDockWidgetArea)
        self.controller = controller
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_list_page())
        self.stack.addWidget(self._build_lesson_page())
        self.stack.addWidget(self._build_done_page())
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._build_game_header())
        outer.addWidget(self.stack, 1)
        self.setWidget(container)

        controller.runChanged.connect(self.refresh)
        controller.feedback.connect(self._show_feedback)
        controller.rewarded.connect(self._show_reward)
        self.reload_lessons()
        self.refresh_game_header()

    # ------------------------------------------------------------ game header
    def _build_game_header(self):
        header = QWidget()
        header.setObjectName("GuidedLessonsGameHeader")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(9, 6, 9, 0)
        row = QHBoxLayout()
        self.level_label = QLabel()
        self.level_label.setStyleSheet("font-weight: bold;")
        row.addWidget(self.level_label, 1)
        self.badges_button = QPushButton()
        self.badges_button.setToolTip("See the badges you have earned and how to earn the rest")
        self.badges_button.clicked.connect(self._show_badges)
        row.addWidget(self.badges_button)
        layout.addLayout(row)
        self.xp_bar = QProgressBar()
        self.xp_bar.setTextVisible(True)
        self.xp_bar.setMaximumHeight(16)
        layout.addWidget(self.xp_bar)
        return header

    def refresh_game_header(self):
        game = self.controller.game
        xp = game.state.xp
        level, rank, start, following = level_for(xp)
        self.level_label.setText("Level %d \u00b7 %s \u00b7 %d XP" % (level, rank, xp))
        if following is None:
            self.xp_bar.setRange(0, 1)
            self.xp_bar.setValue(1)
            self.xp_bar.setFormat("Top level reached")
        else:
            self.xp_bar.setRange(0, following - start)
            self.xp_bar.setValue(xp - start)
            self.xp_bar.setFormat("%d XP to level %d" % (following - xp, level + 1))
        catalogue = game.badge_catalogue()
        self.badges_button.setText("Badges %d/%d" % (sum(1 for item in catalogue if item[3]),
                                                     len(catalogue)))

    def _badges_html(self):
        rows = []
        for _bid, title, text, earned in self.controller.game.badge_catalogue():
            mark = "\u2605" if earned else "\u2606"
            colour = "" if earned else " style=\"color: gray;\""
            rows.append("<p%s>%s <b>%s</b> \u2013 %s</p>" % (colour, mark, html.escape(title),
                                                            html.escape(text)))
        return "\n".join(rows)

    def _show_badges(self):
        box = QMessageBox(QMessageBox.Icon.NoIcon, "Badges", "", parent=self)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText("<p>\u2605 earned \u00a0 \u2606 not yet earned</p>" + self._badges_html())
        box.exec()

    def _show_reward(self, reward):
        game = self.controller.game
        if reward.xp:
            text = "+%d XP" % reward.xp
            run = self.controller.run
            step = run.current_step if run is not None else None
            if step is not None and reward.reason != "lesson complete":
                text += " for \u201c%s\u201d" % step.title  # the step just finished
            if reward.reason == "hint used":
                text += " (halved because you used the hint)"
            self.reward_label.setText(text)
            self.reward_label.show()
        messages = []
        if reward.level_up:
            messages.append("Level %d reached: you are now a %s!" % reward.level_up)
        for bid in reward.badges:
            messages.append("New badge: %s" % game.badge_title(bid))
        bar = getattr(self.controller.iface, "messageBar", None)
        for message in messages:
            log(message)
            if bar is not None:
                try:
                    bar().pushSuccess("Guided Lessons", message)
                except Exception as exc:  # pragma: no cover - message bar is a nicety
                    # The message is already in the log; record why the bar failed.
                    log("Could not show message bar notice: %s" % exc,
                        Qgis.MessageLevel.Warning)
        self.refresh_game_header()

    # ------------------------------------------------------------------ pages
    def _build_list_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = _wrapped_label("Choose a lesson. Each one walks you through a basic QGIS task "
                               "using practice data, so your own work is never touched.")
        layout.addWidget(intro)
        self.lesson_list = QListWidget()
        self.lesson_list.setObjectName("GuidedLessonsList")
        self.lesson_list.currentItemChanged.connect(self._update_summary)
        self.lesson_list.itemDoubleClicked.connect(lambda _item: self._start_selected())
        layout.addWidget(self.lesson_list, 2)
        self.summary_view = _browser()
        layout.addWidget(self.summary_view, 1)
        self.problems_label = _wrapped_label()
        self.problems_label.setStyleSheet("color: #a05a00;")
        self.problems_label.hide()
        layout.addWidget(self.problems_label)
        self.start_button = QPushButton("Start lesson")
        self.start_button.clicked.connect(self._start_selected)
        layout.addWidget(self.start_button)
        self.reset_button = QPushButton("Reset all progress\u2026")
        self.reset_button.setToolTip("Forget lesson progress, XP and badges")
        self.reset_button.clicked.connect(self._reset_all)
        layout.addWidget(self.reset_button)
        return page

    def _build_lesson_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.lesson_title = QLabel()
        self.lesson_title.setWordWrap(True)
        self.lesson_title.setTextFormat(Qt.TextFormat.PlainText)
        self.lesson_title.setStyleSheet("font-weight: bold; font-size: 13pt;")
        layout.addWidget(self.lesson_title)
        self.step_counter = _wrapped_label()
        layout.addWidget(self.step_counter)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximumHeight(8)
        layout.addWidget(self.progress_bar)
        self.step_title = QLabel()
        self.step_title.setWordWrap(True)
        self.step_title.setTextFormat(Qt.TextFormat.PlainText)
        self.step_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(self.step_title)
        self.instruction_view = _browser(120)
        layout.addWidget(self.instruction_view, 3)

        self.hint_button = QPushButton("Show hint")
        self.hint_button.setToolTip("Hints halve the XP for an automatic step")
        self.hint_button.clicked.connect(self.controller.reveal_hint)
        layout.addWidget(self.hint_button)
        self.hint_view = _browser(50)
        self.hint_view.hide()
        layout.addWidget(self.hint_view, 2)
        self.flash_button = QPushButton("Show me on the map again")
        self.flash_button.clicked.connect(lambda: self.controller.flash_highlight())
        self.flash_button.hide()
        layout.addWidget(self.flash_button)

        self.status_label = _wrapped_label()
        self.status_label.setMinimumHeight(36)
        layout.addWidget(self.status_label)
        self.reward_label = _wrapped_label()
        self.reward_label.setObjectName("GuidedLessonsRewardLabel")
        self.reward_label.setStyleSheet("color: #8a6d00; font-weight: bold;")
        self.reward_label.hide()
        layout.addWidget(self.reward_label)

        row = QHBoxLayout()
        self.check_button = QPushButton("Check now")
        self.check_button.setToolTip("Check whether this step is done")
        self.check_button.clicked.connect(self.controller.check_now)
        row.addWidget(self.check_button)
        self.manual_button = QPushButton("I\u2019ve done this")
        self.manual_button.clicked.connect(self.controller.confirm_manual)
        row.addWidget(self.manual_button)
        self.next_button = QPushButton("Next step")
        self.next_button.clicked.connect(self.controller.next_step)
        row.addWidget(self.next_button)
        layout.addLayout(row)

        self.folder_button = QPushButton("Open practice data folder")
        self.folder_button.clicked.connect(self._open_working_folder)
        layout.addWidget(self.folder_button)

        row2 = QHBoxLayout()
        restart = QPushButton("Restart lesson")
        restart.clicked.connect(self._restart)
        row2.addWidget(restart)
        back = QPushButton("Back to lessons")
        back.clicked.connect(self._back_to_list)
        row2.addWidget(back)
        layout.addLayout(row2)
        return page

    def _build_done_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.done_view = _browser(120)
        layout.addWidget(self.done_view, 1)
        row = QHBoxLayout()
        again = QPushButton("Restart lesson")
        again.clicked.connect(self._restart)
        row.addWidget(again)
        back = QPushButton("Back to lessons")
        back.clicked.connect(self._back_to_list)
        row.addWidget(back)
        layout.addLayout(row)
        return page

    # --------------------------------------------------------------- list page
    def reload_lessons(self):
        self.controller.load_lessons()
        self._fill_list()
        count = len(self.controller.problems)
        if count:
            self.problems_label.setText(
                "%d lesson file%s could not be loaded. See the \u201cGuided Lessons\u201d tab "
                "in the Log Messages panel for details." % (count, "" if count == 1 else "s"))
            self.problems_label.show()
        else:
            self.problems_label.hide()

    def _fill_list(self):
        current = self.lesson_list.currentItem()
        current_id = current.data(LESSON_ROLE).id if current else None
        self.lesson_list.clear()
        for lesson in self.controller.lessons:
            record = self.controller.progress_for(lesson)
            item = QListWidgetItem("%s\n    %s" % (lesson.title, self._status_text(lesson, record)))
            item.setData(LESSON_ROLE, lesson)
            self.lesson_list.addItem(item)
            if lesson.id == current_id:
                self.lesson_list.setCurrentItem(item)
        if self.lesson_list.currentItem() is None and self.lesson_list.count():
            self.lesson_list.setCurrentRow(0)
        if not self.controller.lessons:
            self.summary_view.setHtml("<p>No lessons are available.</p>")
        self.start_button.setEnabled(bool(self.controller.lessons))

    @staticmethod
    def _status_text(lesson, record):
        minutes = "about %d min" % lesson.estimated_minutes
        status = record.get("status")
        if status == engine.IN_PROGRESS:
            text = "In progress: step %d of %d" % (record["step_index"] + 1, len(lesson.steps))
            if record.get("ever_completed"):
                text += " (completed before)"
        elif status == engine.COMPLETED or record.get("ever_completed"):
            text = "\u2713 Completed"
        else:
            text = "Not started"
        return "%s \u00b7 %s" % (text, minutes)

    def _update_summary(self, item, _previous=None):
        if item is None:
            self.summary_view.clear()
            return
        lesson = item.data(LESSON_ROLE)
        parts = ["<p><b>%s</b></p>" % html.escape(lesson.title),
                 render(lesson.summary),
                 "<p><b>You will learn to:</b> %s</p>" % html.escape(lesson.objective),
                 "<p>%d steps \u00b7 about %d minutes</p>" % (len(lesson.steps),
                                                            lesson.estimated_minutes)]
        if "new_project" in lesson.setup_actions():
            parts.append("<p><i>This lesson starts a new, empty project. You will be asked "
                         "first, and can save your current project.</i></p>")
        self.summary_view.setHtml("\n".join(parts))

    def _selected_lesson(self):
        item = self.lesson_list.currentItem()
        return item.data(LESSON_ROLE) if item else None

    # ----------------------------------------------------------------- actions
    def _confirm_new_project(self):
        answer = QMessageBox.question(
            self, "Start a new project?",
            "This lesson needs a new, empty project.\n\n"
            "If your current project has unsaved changes, QGIS will ask whether to "
            "save them first. Your own files are not changed.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def _start_selected(self):
        lesson = self._selected_lesson()
        if lesson is None:
            return
        resume_at = None
        confirm = self._confirm_new_project
        record = self.controller.progress_for(lesson)
        if record.get("status") == engine.IN_PROGRESS and 0 < record["step_index"] < len(lesson.steps):
            where = "You stopped at step %d of %d last time." % (record["step_index"] + 1,
                                                                 len(lesson.steps))
            needs_setup = self.controller.resume_plan(lesson).needs_setup
            if not needs_setup:
                text = ("%s\n\nContinue from there (your project is left as it is), or start "
                        "again from the beginning?" % where)
            elif "new_project" in lesson.setup_actions():
                text = ("%s\n\nThe lesson\u2019s practice layers are no longer in your project "
                        "(for example, QGIS was restarted or another project was opened).\n\n"
                        "Continue starts a new project with fresh practice data and then takes "
                        "you to that step. If your current project has unsaved changes, QGIS "
                        "will ask whether to save them first. Anything you did in earlier steps "
                        "will not be there, so you may need to repeat some of it.\n\n"
                        "Continue, or start again from the beginning?" % where)
            else:
                text = ("%s\n\nThe lesson\u2019s practice layers are no longer in your project, "
                        "so Continue loads them again and then takes you to that step. Anything "
                        "you did in earlier steps may need repeating.\n\n"
                        "Continue, or start again from the beginning?" % where)
            box = QMessageBox(QMessageBox.Icon.Question, "Continue lesson?", text, parent=self)
            cont = box.addButton("Continue", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Start again", QMessageBox.ButtonRole.DestructiveRole)
            cancel = box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is cancel:
                return
            if box.clickedButton() is cont:
                resume_at = record["step_index"]
                if needs_setup:
                    # This dialog has already explained the new project: don't ask twice.
                    confirm = lambda: True  # noqa: E731
        self._start(lesson, resume_at, confirm)

    def _start(self, lesson, resume_at=None, confirm_new_project=None):
        self.reward_label.clear()
        self.reward_label.hide()
        try:
            started = self.controller.start_lesson(
                lesson, confirm_new_project or self._confirm_new_project, resume_at)
        except (SetupError, IOError, OSError) as exc:
            log("Could not start lesson %r: %s" % (lesson.id, exc))
            QMessageBox.warning(self, "Lesson could not start", str(exc))
            # Leave any stale lesson/complete page so the user is never
            # stranded on a page that no longer matches the run state.
            self.stack.setCurrentIndex(PAGE_LIST)
            self.refresh()
            return
        if not started:
            self.refresh()

    def _restart(self):
        run = self.controller.run
        lesson = run.lesson if run else self._last_lesson
        if lesson is not None:
            self._start(lesson)

    def _back_to_list(self):
        self.controller.stop()
        self.stack.setCurrentIndex(PAGE_LIST)
        self._fill_list()

    def _reset_all(self):
        answer = QMessageBox.question(
            self, "Reset all progress?",
            "This forgets your progress in every lesson, all your XP and all your badges.\n\n"
            "It cannot be undone. Reset everything?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.reset_all_progress()
            self.stack.setCurrentIndex(PAGE_LIST)
            self._fill_list()
            self.refresh_game_header()

    def _open_working_folder(self):
        folder = self.controller.working_folder
        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _show_feedback(self, message, passed):
        if passed:
            self.status_label.setStyleSheet("color: #1a7f37; font-weight: bold;")
            self.status_label.setText("\u2713 " + (message or "Well done!"))
        else:
            self.status_label.setStyleSheet("color: palette(text);")
            self.status_label.setText(message)

    # ------------------------------------------------------------------ refresh
    _last_lesson = None
    _shown_step = None
    _reward_run = None  # the run the reward label belongs to

    def refresh(self):
        run = self.controller.run
        if run is None:
            if self.stack.currentIndex() != PAGE_DONE:
                self.stack.setCurrentIndex(PAGE_LIST)
                self._fill_list()
            return
        self._last_lesson = run.lesson
        if run is not self._reward_run:  # a new lesson run: forget the last reward
            self._reward_run = run
            self.reward_label.clear()
            self.reward_label.hide()
        if run.state == engine.COMPLETED:
            self._show_done(run)
            return
        step = run.current_step
        tokens = {"working_folder": self.controller.working_folder or ""}
        self.stack.setCurrentIndex(PAGE_LESSON)
        self.lesson_title.setText(run.lesson.title)
        self.step_counter.setText("Step %d of %d" % (run.current_index + 1, run.step_count))
        self.progress_bar.setMaximum(run.step_count)
        self.progress_bar.setValue(run.current_index + (1 if run.current_passed else 0))
        self.step_title.setText(step.title)
        self.instruction_view.setHtml(render(step.instruction, tokens))

        self.hint_button.setVisible(bool(step.hint) and not run.hint_visible)
        self.hint_view.setVisible(bool(step.hint) and run.hint_visible)
        if run.hint_visible:
            self.hint_view.setHtml(render(step.hint, tokens))
        self.flash_button.setVisible(bool(step.highlight) and run.hint_visible)

        manual = step.check.is_manual
        self.check_button.setVisible(not manual)
        self.check_button.setEnabled(not run.current_passed)
        self.manual_button.setVisible(not run.current_passed)
        if manual:
            self.manual_button.setText(step.check.params.get("button_label") or "Done")
            self.manual_button.setToolTip("Click when you have finished this step")
        else:
            self.manual_button.setText("I\u2019ve done this")
            self.manual_button.setToolTip("Skip the automatic check and continue")
        self.next_button.setVisible(run.current_passed)
        self.next_button.setText("Finish lesson" if run.is_last_step else "Next step")
        self.folder_button.setVisible(bool(run.lesson.practice_data and self.controller.working_folder))
        step_key = (run.lesson.id, run.current_index, id(run))
        if step_key != self._shown_step and not run.current_passed:
            self._shown_step = step_key
            self._show_feedback("Click \u201c%s\u201d when you have finished." %
                                self.manual_button.text() if manual else "", False)
        if run.current_passed:
            self.next_button.setFocus()

    def _show_done(self, run):
        self.stack.setCurrentIndex(PAGE_DONE)
        controller = self.controller
        game = controller.game
        parts = ["<h3>Lesson complete \u2013 well done!</h3>",
                 "<p>You have finished <b>%s</b>.</p><p><b>You have learnt to:</b> %s</p>"
                 % (html.escape(run.lesson.title), html.escape(run.lesson.objective))]
        if controller.lesson_reward_xp:
            parts.append("<p><b>+%d XP</b> this time.</p>" % controller.lesson_reward_xp)
        else:
            parts.append("<p>No new XP this time: you had already earned it. Replaying is "
                         "still great practice.</p>")
        skipped = len(run.skipped_steps()) if not run.resumed else 0
        if skipped:
            parts.append("<p>You skipped %d automatic check%s. Replay the lesson and let the "
                         "plugin check your work to earn %s XP.</p>"
                         % (skipped, "" if skipped == 1 else "s",
                            "its" if skipped == 1 else "their"))
        for bid in controller.lesson_reward_badges:
            parts.append("<p>\u2605 New badge: <b>%s</b></p>" % html.escape(game.badge_title(bid)))
        parts.append("<p>Your progress has been saved. Choose <i>Back to lessons</i> to try "
                     "another, or <i>Restart lesson</i> to practise again with fresh data.</p>")
        self.done_view.setHtml("\n".join(parts))

