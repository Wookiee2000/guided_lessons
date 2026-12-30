# Contributing to Guided Lessons

Thank you for helping! There are two kinds of contribution, and they need different
skills:

| You want to… | You need | Python? |
| --- | --- | --- |
| Write a new lesson using existing check types | A text editor and QGIS | No |
| Add a new *check type* or *setup action* | PyQGIS plugin development | Yes |

All user-facing text, documentation and lessons are written in **English (UK)**.

## Repository layout

```
guided_lessons/            <- repository root
├── guided_lessons/        <- the plugin folder (this is what goes in the ZIP)
│   ├── __init__.py        <- classFactory() entry point
│   ├── plugin.py          <- toolbar button, menu entry, dock lifecycle
│   ├── dock.py            <- the panel (view)
│   ├── core/              <- pure Python, NO QGIS imports (unit-tested)
│   │   ├── schema.py          lesson format: check types, setup actions, limits
│   │   ├── lesson_format.py   validation and parsing
│   │   ├── loader.py          lesson discovery
│   │   ├── engine.py          step state machine
│   │   ├── game.py            XP, levels and badges (rules live here)
│   │   ├── text_format.py     safe Markdown-lite renderer
│   │   ├── paths.py           cross-platform path matching
│   │   ├── working_copy.py    disposable copies of practice data
│   │   └── progress.py        progress records
│   ├── qgis_integration/  <- everything that talks to QGIS
│   │   ├── checks.py          check type implementations + registry
│   │   ├── setup_actions.py   setup action implementations
│   │   ├── controller.py      runs lessons: setup, checks, debounce, progress
│   │   └── progress.py        QgsSettings progress store
│   ├── lessons/           <- one JSON file per lesson
│   ├── data/              <- bundled practice data (generated)
│   └── docs/              <- LESSON_FORMAT.md, this file, examples/
├── tests/                 <- tests that run without QGIS
└── tools/                 <- make_practice_data.py, make_icon.py, build_zip.py
```

## Submitting a lesson

1. Read `docs/LESSON_FORMAT.md` and copy `docs/examples/example_lesson.json` into
   `guided_lessons/lessons/`, renaming it (e.g. `40_measure_distances.json`).
2. Choose a unique `id` and an `order` that puts it in the right place.
3. Use the bundled practice data. If you need new data, add it to
   `tools/make_practice_data.py` (fictional, freely redistributable, no real-world or
   workplace data) and regenerate; do not commit hand-edited data files.
4. Test it as described in *Testing a new lesson* in `LESSON_FORMAT.md`, including
   `python -m unittest discover -s tests -v`. Update the expected lesson list in
   `tests/test_core.py` (`test_discovery_order_and_no_problems` and the lesson count).
5. Open a pull request describing what the lesson teaches and which QGIS versions and
   operating systems you tested it on.

Checklist for reviewers: the lesson validates; every automatic step passes when done
correctly by more than one method; feedback is helpful when done wrongly; UK spelling;
no real-world data.

## Adding a new check type (developers)

A check type has two halves that must agree:

1. **Schema** (`core/schema.py`, pure Python): add a `TypeSpec` to `CHECK_TYPES` with a
   description, a `ParamSpec` per parameter (kind, required, limits) and, if needed, a
   `rules` function for cross-parameter rules. This makes the validator accept and check
   the new type, without QGIS.
2. **Implementation** (`qgis_integration/checks.py`): subclass `BaseCheck`:

   ```python
   class LayerVisibleCheck(BaseCheck):
       type_name = "layer_visible"          # must match the schema key

       def _connect_signals(self):
           # Re-evaluate when something relevant changes. Use self._listen so
           # the connection is removed automatically in disconnect().
           root = self.context.project.layerTreeRoot()
           self._listen(root.visibilityChanged, self._request)

       def evaluate(self):
           ...                              # public PyQGIS API only
           return CheckResult(passed, "Helpful message for the learner.")
   ```

   and add the class to `CHECK_CLASSES`.

Guidelines:

- **Check outcomes, not click paths.** Inspect project, layer and canvas state; never
  rely on menu text, toolbar positions, widget names or screen coordinates.
- Use only the public PyQGIS API. Keep any QGIS-version-specific code inside
  `qgis_integration/`.
- `evaluate()` must be quick and must not change anything. Exceptions are caught and
  logged, and the learner is offered "I've done this", but do not rely on that.
- Every signal you connect must be disconnected in `disconnect()`. Use `_listen()` for
  project or canvas signals; for signals on the practice layers themselves, subclass
  `PracticeLayerCheck` and list the signal names in `layer_signals` (as
  `FeatureSelectedCheck` and `LayerStyleCheck` do).
- If QGIS has no signal for what you need (for example items added in the layout
  designer), set the class attribute `poll_ms` (for example `1000`) and the check is
  also re-evaluated on a timer while its step is active. The timer is stopped in
  `disconnect()`. Use it sparingly and keep `evaluate()` cheap.
- Give useful feedback in `CheckResult.message` when the check does not pass yet.
- Document the type and every parameter in `docs/LESSON_FORMAT.md`, add it to the
  example template, and add validation tests in `tests/test_core.py`.

The plugin logs a critical message at start-up if a check type in the schema has no
implementation, and lessons using unimplemented types are rejected.

Adding a **setup action** follows the same pattern: `SETUP_ACTIONS` in `core/schema.py`,
then a branch in `run_setup()` in `qgis_integration/setup_actions.py`. Setup actions must
never change the learner's own data, and anything destructive must ask first.

## Development set-up

- Python code must keep working with the Python bundled with QGIS 3.44 on Windows and
  Linux. Use `qgis.PyQt` imports (never `PyQt5` directly), `os.path`, UTF-8 file I/O,
  and fully qualified Qt enums (e.g. `Qt.DockWidgetArea.RightDockWidgetArea`).
- Keep `core/` free of QGIS and Qt imports; a test enforces this.
- Run the tests: `python -m unittest discover -s tests -v`
- Regenerate data or icon: `python tools/make_practice_data.py`, `python tools/make_icon.py`
- Build the ZIP: `python tools/build_zip.py` (creates `dist/guided_lessons-<version>.zip`)
- To try your working copy in QGIS, install the built ZIP, or link/copy the
  `guided_lessons/` folder into your profile's `python/plugins/` folder.

## Releasing

1. Update `version` and `changelog` in `metadata.txt` and add an entry to `CHANGELOG.md`.
2. Run the tests and build the ZIP.
3. Test the ZIP in QGIS on Windows and Linux.
4. Before publishing to the official QGIS plugin repository, replace the placeholder
   `author`, `email`, `homepage`, `tracker` and `repository` values in `metadata.txt`.

By contributing you agree that your contribution is licensed under the GNU General
Public License, version 2 or later.
