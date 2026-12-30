# -*- coding: utf-8 -*-
"""The lesson step state machine. Pure Python: no QGIS or Qt imports.

States of a run::

    not_started --start()--> in_progress --(last step finished)--> completed
                                  ^                                      |
                                  +-------------- restart() ------------+

Within ``in_progress`` the current step is either *waiting* (its check has not
passed yet) or *passed* (the check passed; the learner clicks Next).
``confirm_manual()`` ("Done" / "I've done this") always finishes the current
step immediately, so a learner can never get stuck.
"""

NOT_STARTED = "not_started"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"

# How a step was finished
BY_CHECK = "check"
BY_LEARNER = "learner"

# Events sent to listeners: listener(event, run)
EVENT_STEP_STARTED = "step_started"
EVENT_STEP_PASSED = "step_passed"
#: The learner finished a step themselves ("Done" / "I've done this").
EVENT_STEP_CONFIRMED = "step_confirmed"
EVENT_HINT_REVEALED = "hint_revealed"
EVENT_LESSON_COMPLETED = "lesson_completed"


class LessonRun(object):
    def __init__(self, lesson, listener=None):
        self.lesson = lesson
        self._listeners = [listener] if listener else []
        self._reset()

    def _reset(self):
        self.state = NOT_STARTED
        self.current_index = 0
        self.current_passed = False
        self.hint_visible = False
        self.results = {}  # step id -> BY_CHECK / BY_LEARNER
        self.hints_used = set()  # ids of steps whose hint was revealed
        self.resumed = False  # started part-way through (earlier steps not seen)

    # -- listeners -------------------------------------------------------
    def add_listener(self, listener):
        self._listeners.append(listener)

    def _emit(self, event):
        for listener in list(self._listeners):
            listener(event, self)

    # -- properties ------------------------------------------------------
    @property
    def step_count(self):
        return len(self.lesson.steps)

    @property
    def current_step(self):
        if self.state != IN_PROGRESS:
            return None
        return self.lesson.steps[self.current_index]

    @property
    def finished_count(self):
        return len(self.results)

    @property
    def is_last_step(self):
        return self.current_index == self.step_count - 1

    # -- transitions -----------------------------------------------------
    def start(self, at_index=0):
        """Start (or resume) the lesson at ``at_index`` (clamped to valid range)."""
        self._reset()
        at_index = max(0, min(int(at_index), self.step_count - 1))
        for step in self.lesson.steps[:at_index]:
            self.results[step.id] = BY_LEARNER
        self.state = IN_PROGRESS
        self.current_index = at_index
        self.resumed = at_index > 0
        self._emit(EVENT_STEP_STARTED)

    def restart(self):
        self.start(0)

    def report_check(self, step_id, passed):
        """Report a check result. Returns True if it changed the state.

        Results for a step that is no longer current (stale signals) are ignored.
        A passed step stays passed even if the condition later stops holding.
        """
        step = self.current_step
        if step is None or step.id != step_id or not passed or self.current_passed:
            return False
        self.current_passed = True
        self.results[step.id] = BY_CHECK
        self._emit(EVENT_STEP_PASSED)
        return True

    def confirm_manual(self):
        """The learner says the step is done: record it and move on."""
        step = self.current_step
        if step is None:
            return False
        if not self.current_passed:
            self.results[step.id] = BY_LEARNER
            self.current_passed = True
            self._emit(EVENT_STEP_CONFIRMED)
        self._advance()
        return True

    def next_step(self):
        """Move on after a passed step. Returns False if not allowed yet."""
        if self.current_step is None or not self.current_passed:
            return False
        self._advance()
        return True

    def reveal_hint(self):
        step = self.current_step
        if step is None or not step.hint or self.hint_visible:
            return False
        self.hint_visible = True
        self.hints_used.add(step.id)
        self._emit(EVENT_HINT_REVEALED)
        return True

    def _advance(self):
        if self.is_last_step:
            self.state = COMPLETED
            self.current_passed = False
            self.hint_visible = False
            self._emit(EVENT_LESSON_COMPLETED)
            return
        self.current_index += 1
        self.current_passed = False
        self.hint_visible = False
        self._emit(EVENT_STEP_STARTED)

    def skipped_steps(self):
        """Ids of automatic-check steps the learner skipped with "I've done this"."""
        return set(step.id for step in self.lesson.steps
                   if not step.check.is_manual and self.results.get(step.id) == BY_LEARNER)

    # -- persistence -----------------------------------------------------
    def progress_record(self):
        """A small JSON-serialisable summary for the progress store."""
        return {
            "status": self.state,
            "step_index": self.current_index if self.state == IN_PROGRESS else 0,
            "step_count": self.step_count,
        }
