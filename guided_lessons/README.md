# Guided Lessons for QGIS

**Guided Lessons** is a QGIS plugin that teaches basic QGIS features through short,
hands-on lessons in a panel beside the map. Each lesson gives step-by-step
instructions, optional hints, and checks your progress automatically by looking at the
*result*: what is on the map, which layers are loaded, what is selected, what a new
layer contains, and which files you have made. It does not
care which buttons you pressed, so any correct method counts.

- **Version:** 0.4.0 (experimental)
- **Requires:** QGIS 3.44 or later (tested target: QGIS 3.44.7 LTR on Windows and Linux)
- **Licence:** GNU General Public License, version 2 or (at your option) any later version

## Lessons in this version

| Lesson | What you learn | Time |
| --- | --- | --- |
| Navigate the map | Zoom, pan and find a place at a useful scale | about 5 min |
| Add a vector layer | Add layers from a GeoPackage with the Data Source Manager and the Browser panel | about 8 min |
| Select features | Select by clicking and by expression, then view the attribute table | about 8 min |
| Style a layer | Change a layer's colour and symbol, and colour features by category | about 10 min |
| The attribute table | Open and sort the table, select rows, and show only the selection | about 10 min |
| Save a project | Save a project as a .qgz file, use relative paths, and save changes | about 8 min |
| Change the CRS | Find the project's coordinate reference system, switch it to WGS 84 and back | about 7 min |
| Create buffers | Draw zones around places with the Buffer tool, then buffer only the selected towns | about 10 min |
| The Field Calculator | Create a new field from an expression, round it, and save your edits | about 10 min |
| Make a print layout | Build a layout with a map, title, legend and scale bar, then export it as a PDF | about 12 min |

The lessons use a small practice dataset of **fictional** places in the made-up district
of Brackenford (British National Grid, EPSG:27700). It is copied to a disposable folder
in your QGIS user profile each time a lesson starts, so the bundled data and your own
files are never changed.

## Installing from a ZIP file

The same steps work on Windows and Linux (including Linux Mint).

1. Download `guided_lessons-0.4.0.zip`. **Do not unzip it.**
2. In QGIS, open **Plugins ▸ Manage and Install Plugins…**.
3. Choose **Install from ZIP** on the left.
4. Click **…**, select the ZIP file, then click **Install Plugin**.
5. If QGIS warns about installing plugins from untrusted sources, click **Yes** to continue.
6. Close the Plugin Manager. The **Guided Lessons** panel opens on the right the first
   time; afterwards, use the toolbar button (a white map pin on green) or
   **Plugins ▸ Guided Lessons ▸ Guided Lessons** to show or hide it.

Because version 0.4.0 is marked *experimental*, it only appears in the Plugin Manager
lists if **Show also experimental plugins** is ticked under **Settings**. Installing from
a ZIP works either way.

### Updating and uninstalling

- **Update:** install the newer ZIP in the same way; it replaces the old version.
- **Uninstall:** **Plugins ▸ Manage and Install Plugins… ▸ Installed**, select
  **Guided Lessons** and click **Uninstall Plugin**. To remove your saved progress and
  practice copies too, delete the folder `guided_lessons` inside your QGIS profile folder
  (**Settings ▸ User Profiles ▸ Open Active Profile Folder**).

## Using the lessons

1. Choose a lesson in the panel and click **Start lesson**.
2. If the lesson needs an empty project, you are asked first. QGIS then offers to save
   any unsaved changes, as usual. Choosing *Cancel* leaves your project untouched.
3. Follow the instructions. When the step is done, a green tick appears; click
   **Next step**.
4. Stuck? Click **Show hint**. If a step still is not recognised, click
   **I've done this** to carry on. Some steps cannot be checked automatically; for those,
   click **Done** when you have finished.
5. **Check now** checks the current step immediately (checks also run automatically as
   you work).
6. **Restart lesson** starts again with fresh practice data. **Back to lessons** returns to
   the list.

Your progress (not started, in progress, completed) is saved in your QGIS settings for
the current user profile. If you leave a lesson part-way through, you can continue from
the same step later or start again. If the lesson's practice layers are still in your
project, **Continue** leaves the project exactly as it is. If they have gone (for example,
QGIS was restarted or another project was opened), **Continue** sets the lesson up again
first, then takes you to the same step.

## Experience points, levels and badges

Learning QGIS is more fun with a little game on top, so the panel keeps score:

- **XP (experience points).** Each step you finish earns XP (usually 10 for a checked
  step, 5 for a step you confirm yourself), and finishing a lesson earns a bonus. The bar
  at the top of the panel shows how far you are from the next level.
- **Hints cost half.** Revealing the hint halves that step's XP, so try first, but never
  struggle: half the points is better than being stuck.
- **Skipping earns nothing, for now.** If you use **I've done this** on a checked step, you
  earn no XP for it, but you can earn it later by replaying the lesson.
- **Earned once.** XP for each step and each lesson is earned only once, so replaying is
  for practice, not for points.
- **Levels.** Newcomer, Map Reader, Explorer, Surveyor, Cartographer, Geographer and
  GIS Expert. Reaching a new level shows a message at the top of the map.
- **Badges.** Each lesson has its own badge, and there are badges for your first lesson,
  finishing a lesson without hints, finishing without skipping, 100 XP, 250 XP and
  finishing every lesson. Click **Badges** at the top of the panel to see them all.
- **Show me on the map.** On some steps, revealing the hint also flashes the place you
  are looking for on the map. **Show me on the map again** repeats the flash.
- **Reset all progress…** on the lesson list clears your XP, badges and lesson progress.
  It asks first and does not touch any files.

## Where things are stored

| What | Where |
| --- | --- |
| Progress, XP and badges | QGIS settings, under `GuidedLessons/` |
| Practice data copies | `<QGIS profile folder>/guided_lessons/working/<lesson id>/` |

## For lesson authors and developers

- `docs/LESSON_FORMAT.md` – the complete lesson file format (no programming needed)
- `docs/CONTRIBUTING.md` – how to submit a lesson and how to add a new check type
- `docs/examples/example_lesson.json` – an annotated lesson template to copy
- `CHANGELOG.md` – changes between versions

The source repository also contains automated tests, the practice-data generator and
the ZIP build script.

## Known limitations (0.4.0)

- English (UK) only.
- Opening the Layer Styling panel or the attribute table, sorting the table and
  filtering its rows cannot be detected reliably, so those steps are confirmed manually.
- *Save a project* asks you to save a .qgz file in a folder of your choice; the plugin
  never deletes it. The project points to the lesson's practice data copy, which is
  replaced if you restart the lesson.
- When **Continue** has to set a lesson up again, changes made in earlier steps (a
  saved project, a new style, a selection) are not restored, so some may need repeating.
- *Create buffers* checks the shapes in a new polygon layer, whichever tool made them.
  About 10% either way on the distance is accepted.
- *Make a print layout* looks at the layout once a second while you work in the layout
  designer, so the tick can take a moment to appear.
- The PDF export is recognised by a new file appearing in the lesson's practice data
  folder (or the folder QGIS remembers for layout exports). If you save it somewhere
  else, click **I've done this**.
- *The Field Calculator* saves its new field in the practice data copy, never in the
  bundled data.
- XP and badges are kept per QGIS user profile on this computer. They are not shared
  between computers or profiles.
- A badge for finishing without hints or without skipping is only awarded when you play
  the lesson from the first step (not after **Continue**).
- If a working copy is still open in QGIS on Windows, a restart uses a new folder rather
  than overwriting the locked file; old folders are tidied up later.

## Licence

Copyright © 2026 Guided Lessons contributors.

This program is free software; you can redistribute it and/or modify it under the terms
of the GNU General Public License as published by the Free Software Foundation; either
version 2 of the License, or (at your option) any later version. See `LICENSE`.

The practice data and lesson texts are part of this plugin and are distributed under the
same licence. All place names in the practice data are invented; any resemblance to real
places is coincidental.
