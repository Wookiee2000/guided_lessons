# -*- coding: utf-8 -*-
"""Game elements: experience points (XP), levels and badges. Pure Python.

Rules (kept deliberately simple and generous):

* A step finished by its automatic check earns its ``xp``. Revealing the hint
  first halves it (rounded up), so hints cost something but never everything.
* A manual step ("Done") always earns its ``xp``: there is nothing to check.
* Skipping an automatic check with "I've done this" earns nothing for that
  step, but it can be earned later by replaying the lesson.
* Finishing a lesson earns its ``completion_xp``.
* XP for each step and each lesson completion is earned **once**: replaying a
  lesson is encouraged, but cannot be used to farm points.
* Badges are awarded for milestones (see ``BUILTIN_BADGES``) and, optionally,
  by the lesson itself (its ``badge`` field) the first time it is completed.
"""

import json

#: (XP needed, rank title). Level n is the n-th entry, starting at 1.
LEVELS = (
    (0, "Newcomer"),
    (50, "Map Reader"),
    (120, "Explorer"),
    (220, "Surveyor"),
    (350, "Cartographer"),
    (520, "Geographer"),
    (750, "GIS Expert"),
)

#: Built-in badges: (id, title, description). They are awarded in
#: Game.lesson_completed() and Game._grant(). Lesson badges are stored as
#: "lesson:<badge id>".
BUILTIN_BADGES = (
    ("first_lesson", "First steps", "Finish your first lesson."),
    ("sharp_eyes", "Sharp eyes", "Finish a whole lesson without revealing any hints."),
    ("no_shortcuts", "No shortcuts",
     "Finish a whole lesson without skipping any automatic check."),
    ("xp_100", "Century", "Earn 100 XP."),
    ("xp_250", "Seasoned", "Earn 250 XP."),
    ("all_lessons", "Graduate", "Finish every lesson that is installed."),
)

LESSON_BADGE_PREFIX = "lesson:"


def level_for(xp):
    """Return (level, rank, xp at start of level, xp for next level or None)."""
    level = 1
    for index, (needed, _rank) in enumerate(LEVELS):
        if xp >= needed:
            level = index + 1
    start, rank = LEVELS[level - 1]
    following = LEVELS[level][0] if level < len(LEVELS) else None
    return level, rank, start, following


def step_xp(step, by_check, hint_used):
    """XP a step is worth for this way of finishing it (before 'earned once')."""
    if step.check.is_manual:
        return step.xp
    if not by_check:
        return 0
    if hint_used:
        return (step.xp + 1) // 2
    return step.xp


class GameState(object):
    """Everything the game remembers. JSON-serialisable via to_dict()."""

    def __init__(self, xp=0, earned_steps=(), completed_lessons=(), badges=()):
        self.xp = xp
        self.earned_steps = set(earned_steps)  # "lesson_id/step_id"
        self.completed_lessons = set(completed_lessons)
        self.badges = list(badges)  # in the order they were earned

    def to_dict(self):
        return {"xp": self.xp, "earned_steps": sorted(self.earned_steps),
                "completed_lessons": sorted(self.completed_lessons), "badges": self.badges}

    @classmethod
    def from_dict(cls, data):
        """Build from stored data, ignoring anything damaged."""
        if not isinstance(data, dict):
            return cls()

        def strings(key):
            value = data.get(key)
            return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []

        xp = data.get("xp")
        xp = xp if isinstance(xp, int) and not isinstance(xp, bool) and xp >= 0 else 0
        badges = []
        for badge in strings("badges"):
            if badge not in badges:
                badges.append(badge)
        return cls(xp, strings("earned_steps"), strings("completed_lessons"), badges)

    @property
    def level(self):
        return level_for(self.xp)


def encode_state(state):
    return json.dumps(state.to_dict(), sort_keys=True)


def decode_state(text):
    try:
        data = json.loads(text) if text else {}
    except (TypeError, ValueError):
        data = {}
    return GameState.from_dict(data)


class Reward(object):
    """What one event earned, for showing to the learner."""

    def __init__(self, xp=0, badges=(), level_up=None, reason=""):
        self.xp = xp
        self.badges = list(badges)  # badge ids
        self.level_up = level_up  # (level, rank) if a new level was reached
        self.reason = reason

    def __bool__(self):
        return bool(self.xp or self.badges or self.level_up)

    __nonzero__ = __bool__


class Game(object):
    """Applies the rules above to a GameState kept in ``store``.

    ``store`` has ``load() -> GameState`` and ``save(GameState)``.
    ``lessons`` is the list of installed lessons (for lesson badges and
    the "every lesson" badge).
    """

    def __init__(self, store, lessons=()):
        self.store = store
        self.lessons = list(lessons)
        self.state = store.load()

    def set_lessons(self, lessons):
        self.lessons = list(lessons)

    def reload(self):
        self.state = self.store.load()

    def reset(self):
        self.state = GameState()
        self.store.save(self.state)

    # -- events ----------------------------------------------------------
    def step_finished(self, lesson, step, by_check, hint_used):
        key = "%s/%s" % (lesson.id, step.id)
        if key in self.state.earned_steps:
            return Reward(reason="already earned")
        xp = step_xp(step, by_check, hint_used)
        if xp <= 0 and not step.check.is_manual:
            return Reward(reason="skipped")  # can still be earned on a replay
        self.state.earned_steps.add(key)
        return self._grant(xp, [], "hint used" if hint_used and not step.check.is_manual else "")

    def lesson_completed(self, run):
        lesson = run.lesson
        new_badges = []
        xp = 0
        if lesson.id not in self.state.completed_lessons:
            self.state.completed_lessons.add(lesson.id)
            xp = lesson.completion_xp
            if lesson.badge:
                new_badges.append(LESSON_BADGE_PREFIX + lesson.badge["id"])
        if not run.resumed:  # a resumed run has not shown us its earlier steps
            if not run.hints_used:
                new_badges.append("sharp_eyes")
            if not run.skipped_steps():
                new_badges.append("no_shortcuts")
        new_badges.append("first_lesson")
        installed = set(l.id for l in self.lessons)
        if installed and installed <= self.state.completed_lessons:
            new_badges.append("all_lessons")
        return self._grant(xp, new_badges, "lesson complete")

    # -- badges ----------------------------------------------------------
    def badge_catalogue(self):
        """[(badge id, title, description, earned)] for every known badge."""
        items = [(bid, title, text) for bid, title, text in BUILTIN_BADGES]
        known = set(bid for bid, _, _ in items)
        for lesson in self.lessons:
            if lesson.badge:
                bid = LESSON_BADGE_PREFIX + lesson.badge["id"]
                if bid not in known:
                    known.add(bid)
                    items.append((bid, lesson.badge["title"], lesson.badge["description"]))
        earned = set(self.state.badges)
        return [(bid, title, text, bid in earned) for bid, title, text in items]

    def badge_title(self, badge_id):
        for bid, title, _text, _earned in self.badge_catalogue():
            if bid == badge_id:
                return title
        return badge_id

    # -- internals -------------------------------------------------------
    def _grant(self, xp, candidate_badges, reason):
        before = self.state.level[0]
        self.state.xp += xp
        for threshold, bid in ((100, "xp_100"), (250, "xp_250")):
            if self.state.xp >= threshold:
                candidate_badges.append(bid)
        new_badges = []
        for bid in candidate_badges:
            if bid not in self.state.badges and bid not in new_badges:
                new_badges.append(bid)
        self.state.badges.extend(new_badges)
        level, rank, _start, _next = self.state.level
        self.store.save(self.state)
        return Reward(xp, new_badges, (level, rank) if level > before else None, reason)


class MemoryGameStore(object):
    def __init__(self, text=""):
        self.text = text

    def load(self):
        return decode_state(self.text)

    def save(self, state):
        self.text = encode_state(state)


__all__ = ["BUILTIN_BADGES", "Game", "GameState", "LEVELS", "MemoryGameStore", "Reward",
           "level_for", "step_xp"]
