# Lesson file format, version 1

This is the complete specification of Guided Lessons lesson files. Writing a lesson
needs **no programming**: a lesson is a plain-text JSON file. The ten lessons that ship
with the plugin use exactly this format.

Lesson files are **data only**. Nothing in a lesson file is ever executed: there is no
way to run Python, open links or embed HTML. Everything a lesson can do is chosen from
the fixed lists of *setup actions* and *check types* below.

## Where lesson files live

Lessons are discovered automatically from the plugin's `lessons/` folder:

- `lessons/<name>.json`, or
- `lessons/<name>/lesson.json` (a folder per lesson).

Files and folders whose names start with `_` or `.` are ignored, which is handy for
drafts (for example `_my_draft.json`). Files must be saved as **UTF-8** (a byte-order
mark is accepted). By convention file names start with the order number, e.g.
`40_measure_distances.json`, but the `order` field is what decides the order.

Practice data files live in the plugin's `data/` folder.

## A complete example

See `docs/examples/example_lesson.json` for an annotated template that uses every setup
action and every check type. Copy it to start a new lesson.

## Top-level fields

| Field | Required | Type | Rules |
| --- | --- | --- | --- |
| `format_version` | yes | whole number | Must be `1`. |
| `id` | yes | text | Unique. Lower-case letters `a–z`, digits and `_`, starting with a letter or digit, at most 64 characters. Progress is saved under this id, so **do not change it** after release. |
| `title` | yes | text | Shown in the lesson list. Not empty, at most 120 characters. |
| `summary` | yes | text | One or two sentences for the lesson list. Not empty, at most 1,000 characters. Simple formatting allowed (see *Text formatting*). |
| `objective` | yes | text | Completes the sentence "You will learn to …". Plain text, at most 1,000 characters. |
| `estimated_minutes` | yes | whole number | From 1 to 240. |
| `order` | yes | whole number | Lessons are listed by `order`, smallest first; ties are sorted by title. The shipped lessons use 10, 20, 30 … 60, leaving gaps for new lessons. |
| `practice_data` | no | list of text | File names in the plugin's `data/` folder that the lesson uses. Plain file names only (no folders); letters, digits, `_`, `-` and `.`. Default: empty list. |
| `setup` | no | list of setup actions | Run in order when the lesson starts or restarts. Default: empty list. |
| `author` | no | text | Credit for the lesson author. |
| `completion_xp` | no | whole number | XP for finishing the lesson the first time. From 0 to 500. Default: 20. See *Game elements*. |
| `badge` | no | badge object | A badge awarded the first time the lesson is finished. See *Game elements*. |
| `steps` | yes | list of steps | At least 1 and at most 50 steps. |

Any other field is an error, which catches typing mistakes such as `"titel"`.

### Comments

JSON has no comments, so any key that starts with `_comment` (for example `_comment`,
`_comment_steps`) is ignored wherever it appears: at the top level, in a step, in a
check or in a check's `params`.

## Setup actions

Each setup action is an object with an `"action"` field and, for some actions, extra
fields. They run in the order listed.

| Action | Extra fields | What it does |
| --- | --- | --- |
| `new_project` | none | Asks the learner whether to start a new, empty project. If they agree, QGIS shows its normal "save changes?" prompt. If they say no or cancel, the lesson does not start. **Must be the first action** if used. |
| `copy_practice_data` | none | Copies every file in `practice_data` into a fresh working folder: `<QGIS profile folder>/guided_lessons/working/<lesson id>/`. The bundled files are never opened or changed. Needs a non-empty `practice_data`. May appear only once. |
| `load_layer` | `source` (required), `layer_name`, `display_name`, `label_field` | Adds a vector layer from the working copy of `source`. Must come after `copy_practice_data`. |
| `zoom_to_full_extent` | none | Zooms the map to show every layer in the project. |

`load_layer` fields:

| Field | Required | Meaning |
| --- | --- | --- |
| `source` | yes | A file name listed in `practice_data`. |
| `layer_name` | no | The layer inside the file, e.g. a GeoPackage table such as `"places"`. |
| `display_name` | no | Name shown in the Layers panel (default: `layer_name`, or the file name). |
| `label_field` | no | If given, features are labelled with this field's values. |

When `load_layer` adds the first layer to a project that `new_project` has just created,
the project's coordinate reference system is set to the layer's.

Example:

```json
"setup": [
  {"action": "new_project"},
  {"action": "copy_practice_data"},
  {"action": "load_layer", "source": "practice_places.gpkg", "layer_name": "places",
   "display_name": "Places", "label_field": "name"},
  {"action": "zoom_to_full_extent"}
]
```

## Steps

| Field | Required | Type | Rules |
| --- | --- | --- | --- |
| `id` | yes | text | Unique within the lesson; same rules as the lesson `id`. |
| `title` | yes | text | Short heading, at most 120 characters. |
| `instruction` | yes | text | What to do. At most 5,000 characters. Formatting allowed. |
| `hint` | no | text | Extra help, hidden until the learner clicks **Show hint**. Formatting allowed. |
| `check` | yes | check object | How the plugin decides the step is done. |
| `xp` | no | whole number | XP for finishing the step. From 0 to 500. Default: 10 for automatic checks, 5 for manual ones. See *Game elements*. |
| `highlight` | no | highlight object | Features to flash on the map when the learner reveals the hint. See *Game elements*. |

Every step, whatever its check, also offers the learner a way to carry on: **I've done
this** for automatic checks and **Done** (or your `button_label`) for manual ones. A
learner can never get stuck, so write checks that are reliable rather than strict.

## Checks

A check object has a `"type"` and an optional `"params"` object:

```json
"check": {"type": "layer_present", "params": {"source": "practice_places.gpkg"}}
```

Checks look at the **outcome**, never at which buttons, menus or tools were used, so any
correct method passes. Automatic checks run whenever something relevant changes (the map
view, the project's layers, a layer's selection, style or attributes, the project CRS or
the project file), after a
short pause, and when the learner clicks **Check now**. Once a step has passed it stays
passed.

| Check type | Looks at |
| --- | --- |
| `map_view` | The visible map area and scale |
| `layer_present` | Which practice layers are in the project |
| `feature_selected` | Which features are selected on a practice layer |
| `layer_style` | A practice layer's symbology (renderer type, field, classes, changes) |
| `project_saved` | Whether and how the project has been saved |
| `project_crs` | The project's coordinate reference system |
| `buffer_layer` | Whether a new polygon layer holds buffers of a given distance around practice features |
| `field_values` | Whether a field of a practice layer matches a QGIS expression for every feature |
| `print_layout` | The project's print layouts and the items in them |
| `layout_exported` | Whether a layout has been exported to a new file |
| `manual` | Nothing: the learner confirms |

### `map_view`

Passes when the map shows a point or an area, optionally within a range of scales.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `point` | `[x, y]` | This point must be inside the visible map. |
| `extent` | `[xmin, ymin, xmax, ymax]` | This whole rectangle must be visible. `xmin < xmax`, `ymin < ymax`. |
| `crs` | text | The CRS of `point` or `extent`, written like `"EPSG:27700"`. Required with `point` or `extent`; not allowed without them. |
| `min_scale_denominator` | number ≥ 1 | Most zoomed-**in** scale allowed. `1000` means 1:1,000. |
| `max_scale_denominator` | number ≥ 1 | Most zoomed-**out** scale allowed. `25000` means 1:25,000. |

Rules: at least one parameter is required; use `point` **or** `extent`, not both;
`min_scale_denominator` must not be greater than `max_scale_denominator`. The point or
extent is transformed into the map's CRS before checking, so it works whatever CRS the
project uses. Scale-only checks (for example "zoom in to 1:50,000 or closer") are fine.

```json
{"type": "map_view", "params": {"point": [423400, 291750], "crs": "EPSG:27700",
  "min_scale_denominator": 1000, "max_scale_denominator": 25000}}
```

### `layer_present`

Passes when the project contains a vector layer loaded from the **working copy** of a
practice data file.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `source` | text, required | A file name listed in `practice_data`. |
| `layer_name` | text | The layer inside the file (matched without regard to capitals). |
| `geometry_type` | `"point"`, `"line"`, `"polygon"` or `"none"` | Required geometry type. |

Layers are matched by their **data source path**, not by the name shown in the Layers
panel, so renaming a layer does not matter. Paths are normalised before comparison, and
on Windows the comparison ignores capitals and accepts either kind of slash. If the
learner loads the same file name from a different folder, they are told to use the copy
in the practice data folder.

### `feature_selected`

Passes when a feature is selected on a practice layer and its attribute `field` equals
`value`.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `source` | text, required | A file name listed in `practice_data`. |
| `layer_name` | text | The layer inside the file. |
| `field` | text, required | Attribute field name. |
| `value` | text or number, required | Value to look for. Text is compared ignoring capitals and leading/trailing spaces; numbers are compared as numbers. |
| `exactly_one` | `true` / `false` | If `true`, exactly one feature must be selected on that layer. Default `false`. |
| `select_all_matching` | `true` / `false` | If `true`, **every** feature whose `field` equals `value` must be selected, and nothing else (for example all hamlets). Default `false`. Cannot be combined with `exactly_one`. |

Because the attribute table and the map share one selection, this check also detects
rows selected in the attribute table.

```json
{"type": "feature_selected", "params": {"source": "practice_places.gpkg",
  "layer_name": "places", "field": "type", "value": "hamlet", "select_all_matching": true}}
```

### `layer_style`

Passes when a practice layer's symbology (the *renderer*, chosen at the top of the
**Symbology** page or the Layer Styling panel) matches, and/or has been changed.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `source` | text, required | A file name listed in `practice_data`. |
| `layer_name` | text | The layer inside the file. |
| `renderer` | `"single_symbol"`, `"categorized"`, `"graduated"` or `"rule_based"` | Required symbology type (QGIS shows these as Single Symbol, Categorized, Graduated and Rule-based). |
| `field` | text | Only with `categorized` or `graduated`: the field used as the **Value** (matched without regard to capitals or surrounding double quotes). |
| `min_classes` | whole number, 1–1,000 | Only with `categorized` or `graduated`: minimum number of categories or ranges. Default 1, so an unclassified renderer (the learner forgot **Classify**) does not pass. |
| `style_changed` | `true` / `false` | If `true`, the layer's symbology must be different from how it was when the step started. Any change counts: colour, symbol, size, outline, opacity or renderer. |

Rules: give `renderer`, or `"style_changed": true`, or both. `style_changed` compares the
complete symbology with a snapshot taken when the step starts, so changes made during an
*earlier* step do not count; ask for the change in the same step that checks it. The
check reacts to the Layer Styling panel, Layer Properties and the colour wheel in the
Layers panel context menu.

```json
{"type": "layer_style", "params": {"source": "practice_places.gpkg", "layer_name": "places",
  "renderer": "categorized", "field": "type", "min_classes": 2}}
```

### `project_saved`

Passes when the current project has been saved to a file.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `format` | `"qgz"`, `"qgs"` or `"any"` | Required file type, judged by the file extension (ignoring capitals). Default `"any"`. |
| `relative_paths` | `true` / `false` | If `true`, the project's **Save paths** setting (Project ▸ Properties ▸ General) must be **Relative**. |
| `saved_during_step` | `true` / `false` | If `true`, the project must have been saved after the step started, so a project saved earlier does not count. |
| `no_unsaved_changes` | `true` / `false` | If `true`, there must be no unsaved changes (no asterisk in the title bar). |

All parameters are optional; with none, the check passes as soon as the project has a
file name. The learner chooses where to save: the check never looks for a particular
folder or file name.

```json
{"type": "project_saved", "params": {"format": "qgz", "saved_during_step": true}}
```

### `project_crs`

Passes when the project's coordinate reference system (shown at the bottom right of the
QGIS window) is the given one.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `crs` | text, required | The CRS, written like `"EPSG:4326"`. |

```json
{"type": "project_crs", "params": {"crs": "EPSG:4326"}}
```

### `buffer_layer`

Passes when the project contains a polygon layer (not a practice layer) whose shapes are
buffers of about `distance` around the features of a practice layer.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `source` | text, required | A file name listed in `practice_data`. |
| `layer_name` | text | The layer inside the file. |
| `distance` | number, 1–100,000, required | Buffer distance in the practice data's map units (metres for the bundled data). |
| `field` | text | With `value`: only the features whose `field` equals `value` must be buffered, and **no others**. |
| `value` | text or number | See `field`. Text is compared ignoring capitals. |

Rules: give `field` and `value` together or not at all.

The check looks only at the **result**: the geometry of each polygon layer in the
project, newest first. It does not matter which tool made it, whether the buffers are
dissolved or separate, how many segments were used, whether the output is a temporary
layer or a file, or which CRS the output uses. A layer passes when:

- every wanted feature lies inside the buffers,
- every wanted feature is at least 90% of `distance` from the buffer edge, and
- no part of the buffers is more than 110% of `distance` from a wanted feature.

So about 10% either way is accepted. Buffers that are too small, too large, or that
include features the step does not ask for get a message explaining what is wrong.

```json
{"type": "buffer_layer", "params": {"source": "practice_places.gpkg", "layer_name": "places",
  "distance": 5000, "field": "type", "value": "town"}}
```

### `field_values`

Passes when every feature of a practice layer has a field whose value equals the result
of a QGIS expression. Use it for the Field Calculator, or for typing values into the
attribute table.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `source` | text, required | A file name listed in `practice_data`. |
| `layer_name` | text | The layer inside the file. |
| `field` | text, required | The field to check (matched without regard to capitals). |
| `expression` | text, required, at most 1,000 characters | A QGIS expression giving the expected value for each feature, for example `"population" / 1000`. |
| `tolerance` | number, 0–1,000,000 | Largest difference allowed between numbers. Default `0.001`. |
| `saved` | `true` / `false` | If `true`, the values must also be saved: no unsaved edits on the layer, and the field must not be a *virtual* field. |

The expression is evaluated for each feature with the usual global, project and layer
variables. Numbers are compared with `tolerance`; text is compared ignoring capitals
and leading and trailing spaces; an empty (NULL) value only matches NULL. When
values are wrong the message names one example, and it points out when a whole-number
field has cut off the decimals. Unsaved edits count until `saved` is asked for, so the
learner can be told to save in a later step. An expression that QGIS cannot parse makes
the check fail with an error, so test it in the Expression dialogue first.

```json
{"type": "field_values", "params": {"source": "practice_places.gpkg", "layer_name": "places",
  "field": "pop_k", "expression": "round(\"population\" / 1000, 1)", "saved": true}}
```

### `print_layout`

Passes when the project has a print layout, optionally with a given name, containing the
requested items.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `name` | text, at most 100 characters | Required layout name (matched without regard to capitals or surrounding spaces). Without it, any layout can pass. |
| `map` | `true` / `false` | If `true`, the layout must contain a map item. |
| `legend` | `true` / `false` | If `true`, it must contain a legend. |
| `scale_bar` | `true` / `false` | If `true`, it must contain a scale bar. |
| `title` | `true` / `false` | If `true`, it must contain a text label with the learner's own text: not empty, and not the default "Lorem ipsum". |

QGIS does not announce every change made inside the layout designer, so besides reacting
to layouts being added, removed or renamed, this check also looks again **once a second**
while the step is active. It reads the layout held in memory, so the learner does not
need to save the project.

```json
{"type": "print_layout", "params": {"name": "My first map", "map": true, "legend": true}}
```

### `layout_exported`

Passes when a new file of the given type appears after the step started.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `format` | `"pdf"`, `"png"`, `"jpg"`, `"svg"` or `"any"` | Required file type, judged by the extension (ignoring capitals; `.jpeg` counts as `jpg`). Default `"any"`. |

The check looks, once a second, in two places: the lesson's practice data folder (and up
to two levels of folders inside it), and the folder QGIS remembers as the last place a
layout was exported to. A file counts if it is not empty and was written after the step
started. Tell the learner where to save, for example with `{working_folder}` in the
instruction. If they export to another folder that QGIS did not remember, the check
cannot see it, so add a hint suggesting the practice data folder.

```json
{"type": "layout_exported", "params": {"format": "pdf"}}
```

### `manual`

For things the plugin cannot detect reliably (for example "open the attribute table").
The learner clicks a button to confirm.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `button_label` | text, at most 40 characters | Button text. Default `"Done"`. |

`params` may be left out entirely: `{"type": "manual"}`.

## Game elements

Learners earn **experience points (XP)**, climb **levels** (Newcomer, Map Reader,
Explorer, Surveyor, Cartographer, Geographer, GIS Expert) and collect **badges**. Every
field below is optional; a lesson without them still earns the default XP.

### XP rules

- A step finished by its automatic check earns its `xp`. If the learner revealed the hint
  first, they earn half (rounded up).
- A manual step earns its `xp` when the learner clicks its button.
- Skipping an automatic check with **I've done this** earns nothing for that step. The
  learner can earn it later by replaying the lesson.
- Finishing the lesson earns `completion_xp`.
- XP for each step, and for finishing each lesson, is earned **once**. Replaying is
  welcome but does not farm points.

Keep values modest and similar to the shipped lessons (10 per automatic step, 5 per manual
step, 20 for finishing), so that one lesson cannot outweigh the rest of the course.

### `badge`

| Field | Required | Type | Rules |
| --- | --- | --- | --- |
| `id` | yes | text | Unique across all lessons; same rules as the lesson `id`. Saved in the learner's progress, so **do not change it** after release. |
| `title` | yes | text | At most 40 characters. |
| `description` | yes | text | Plain text, at most 200 characters. Say what earned it. |

```json
"badge": {"id": "pathfinder", "title": "Pathfinder", "description": "Finished “Navigate the map”."}
```

The plugin also has built-in badges (first lesson, no hints, no skipped checks, 100 XP,
250 XP, every lesson finished). They need nothing in the lesson file.

### `highlight`

When the learner clicks **Show hint**, the plugin flashes the matching features on the map
so they can see where to look. It changes nothing in the data.

| Field | Required | Type | Rules |
| --- | --- | --- | --- |
| `source` | yes | text | A file listed in `practice_data`. Only layers loaded from the lesson's working copy are searched. |
| `layer_name` | no | text | The layer inside the file, for files with more than one layer. |
| `field` | yes | text | Attribute to match. |
| `value` | yes | text or number | Value to match. Text is compared ignoring upper and lower case. |

```json
"highlight": {"source": "practice_places.gpkg", "layer_name": "places", "field": "type", "value": "hamlet"}
```

If the layer is not on the map (for example the learner removed it), nothing flashes and
the lesson carries on as normal.

## Text formatting

`summary`, `instruction` and `hint` support a small, safe subset of Markdown:

| Write | Result |
| --- | --- |
| A blank line | New paragraph |
| `**bold**` | **bold** |
| `*italic*` | *italic* |
| `` `code` `` | `code` (use for paths, expressions and keyboard input) |
| Lines starting `- ` or `* ` | Bulleted list (the whole paragraph must be list lines) |
| Lines starting `1. ` | Numbered list |
| `{working_folder}` | The full path of the lesson's practice data folder |

Everything else is shown exactly as written; HTML tags are displayed as text, not
interpreted. In JSON, write a line break as `\n` and a blank line as `\n\n`. Use `\u25b8`
for the ▸ menu arrow if your editor makes it awkward to type.

## Writing style

- English (UK): *colour*, *organise*, *favourite*, *centre*, *dialogue*, *licence* (noun).
- Address the learner as "you". One task per step. Bold the names of things to click.
- Quote QGIS interface labels exactly as they appear, even where QGIS uses US spelling
  (for example the **Categorized** symbology type), but write your own prose in UK
  English. Where a label would put US spelling in your sentence, describe the control
  instead (e.g. "the coloured bar under the symbol preview").
- Name menus and tools as they appear in QGIS, but give an alternative (shortcut, other
  panel) where you can: menus and toolbars can be rearranged.
- Use only the bundled practice data. Never refer to real organisations' data.

## Validation

A lesson file is rejected, with every problem listed, if:

- it is not valid JSON or not UTF-8 (the line and column of a JSON error are reported);
- `format_version` is not a supported version;
- a required field is missing, or an unknown field is present;
- a value has the wrong type, is empty or too long, or a whole number is out of range;
- an `id` breaks the naming rules, or step ids are repeated;
- a lesson `id` is already used by another lesson file (the later file is skipped);
- a setup action or check type is unknown, a parameter is unknown, missing, or invalid;
- a `source` is not listed in `practice_data`, or a `practice_data` file is not in `data/`;
- the setup rules above are broken (`new_project` not first, `load_layer` before
  `copy_practice_data`, and so on).

Invalid lessons never stop the plugin: they are left out of the list, the panel says how
many files could not be loaded, and the details appear in **View ▸ Panels ▸ Log
Messages**, on the **Guided Lessons** tab.

## Testing a new lesson

1. Save your file in the plugin's `lessons/` folder. While working on it, you can edit
   the installed copy directly: **Settings ▸ User Profiles ▸ Open Active Profile Folder**,
   then `python/plugins/guided_lessons/lessons/`.
2. If you have the source repository, run the automated tests, which validate every
   shipped lesson (Python 3, no QGIS needed):

   ```
   python -m unittest discover -s tests -v
   ```

   On Windows use `py` instead of `python` if needed.
3. Restart QGIS, or reload the plugin with the *Plugin Reloader* plugin, so the lesson
   list is refreshed.
4. If the lesson does not appear, read the **Guided Lessons** tab in the Log Messages
   panel.
5. Work through the lesson at least twice: once doing every step correctly (each check
   should pass on its own) and once doing something wrong (the feedback should help,
   and **I've done this** should still let you finish). Try **Restart lesson** too.
6. Test on both Windows and Linux if you can.

## Versioning

`format_version` will only change if a future release makes an incompatible change to
this format. New optional fields, setup actions or check types may be added within
version 1; lessons that use them will be rejected by older plugin versions with a clear
"unknown ..." message rather than misbehaving.
