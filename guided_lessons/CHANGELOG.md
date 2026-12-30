# Changelog

All notable changes to Guided Lessons are recorded here. Versions follow
[Semantic Versioning](https://semver.org/).

## 0.4.1 – 2026-12-30

### Fixed

- The panel no longer stays on the "Lesson complete" page if setting up the next lesson
  fails; it returns to the lesson list.
- Lesson and step titles are shown as plain text.
- If the QGIS message bar cannot show a level-up or badge notice, the reason is now
  logged as a warning instead of being silently ignored (Bandit B110).

### Changed

- `metadata.txt`: author details filled in and category set to *Vector*.

## 0.4.0 – 2026-12-17

### Added

- **Four new lessons:** *Change the CRS*, *Create buffers*, *The Field Calculator* and
  *Make a print layout* (ending with a PDF export), each with its own badge. There are
  now ten lessons and sixteen badges.
- **New check types**, defined in `core/schema.py` and documented in
  `docs/LESSON_FORMAT.md`:
  - `project_crs` – the project's coordinate reference system.
  - `buffer_layer` – a new polygon layer holds buffers of a given distance (about 10%
    either way) around practice features, optionally only those with a given attribute
    value. Dissolved and separate buffers, temporary and saved layers, and any output
    CRS all pass.
  - `field_values` – a field matches a QGIS expression for every feature, optionally
    saved (no unsaved edits, not a virtual field).
  - `print_layout` – a print layout, optionally with a given name, containing a map,
    title, legend and/or scale bar.
  - `layout_exported` – a new PDF or image file in the practice data folder or the
    folder QGIS last exported a layout to.
- Checks can now also re-check on a timer (`poll_ms`), for things QGIS does not announce.
- The example lesson template shows every check type.

## 0.3.0 – 2026-12-16

### Added

- **Game elements.** Learners earn experience points (XP) for each step and for finishing
  a lesson, climb seven levels (Newcomer to GIS Expert) shown by a progress bar at the top
  of the panel, and collect badges (one per lesson plus six built-in milestones).
- Revealing a hint halves that step's XP; skipping a checked step earns nothing until the
  lesson is replayed; XP is earned once per step and once per lesson completion.
- Level-ups and new badges are announced in the QGIS message bar. The lesson-complete
  page shows what was earned.
- **Show me on the map:** revealing the hint on some steps flashes the target features
  on the map, with a button to flash them again.
- **Reset all progress…** on the lesson list clears XP, badges and lesson progress.
- Lesson format: new optional fields `completion_xp`, `badge`, step `xp` and step
  `highlight`, documented in *Game elements* in `docs/LESSON_FORMAT.md`. Existing lesson
  files remain valid.

## 0.2.1 – 2026-12-16

### Fixed

- **Continue** on a half-finished lesson now checks whether the lesson's practice layers
  are still in the project. If they are, the project is left exactly as it is, as before.
  If they have gone (QGIS was restarted, another project was opened, a layer was
  removed), the lesson's setup is run again before jumping to the saved step, so the step
  always has the layers it needs. The Continue dialogue explains which will happen.
- Continuing a lesson now finds its practice data even when it is in a fallback working
  folder (used on Windows when the usual folder was locked).

## 0.2.0 – 2026-12-16

### Added

- Three new lessons: *Style a layer* (Layer Styling panel, changing a colour, the
  Categorized renderer), *The attribute table* (opening, sorting, selecting rows, matching
  table and map selections, showing selected rows) and *Save a project* (.qgz files,
  relative paths, saving changes).
- New check type `layer_style`: renderer type, classification field, minimum number of
  classes, and/or any change to a layer's symbology since the step started.
- New check type `project_saved`: file type (.qgz/.qgs), relative paths, saved during
  the step, no unsaved changes.
- `feature_selected` has a new `select_all_matching` option: every feature with the given
  value must be selected, and no others.
- New `integer` parameter kind in the lesson schema.
- Documentation for the new check types in `LESSON_FORMAT.md`; the example lesson now
  uses every check type.

### Changed

- Checks that watch practice layers share a common base class, so per-layer signals
  are always disconnected when a step ends.

## 0.1.0 – 2026-12-16

First experimental release.

### Added

- Dockable **Guided Lessons** panel (right-hand side by default), toggled from the toolbar
  and the **Plugins** menu; QGIS remembers its position.
- Lesson engine: automatic discovery of JSON lesson files, validation with clear error
  messages (invalid lessons are skipped and logged), step state machine, hints,
  "I've done this" fallback, restart, and progress saved in QGIS settings.
- Check types: `map_view`, `layer_present`, `feature_selected` and `manual`,
  evaluated automatically when the map, layers or selection change, plus **Check now**.
- Setup actions: `new_project` (asks first and respects QGIS's save prompt),
  `copy_practice_data`, `load_layer` and `zoom_to_full_extent`.
- Lessons: *Navigate the map*, *Add a vector layer*, *Select features*.
- Fictional practice data (`practice_places.gpkg`, EPSG:27700) with a reproducible
  generator script.
- Documentation: README, lesson format specification, contributing guide and an
  annotated example lesson.
