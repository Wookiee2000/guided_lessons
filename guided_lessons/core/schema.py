# -*- coding: utf-8 -*-
"""Declarative schemas for lesson format version 1.

This module is pure Python (no QGIS imports) so that lesson files can be
validated by the automated tests and by contributors without QGIS.

The *implementations* of check types live in ``qgis_integration/checks.py``.
Every check type declared here must have an implementation there; the plugin
verifies this at start-up.
"""

import re

FORMAT_VERSION = 1
SUPPORTED_FORMAT_VERSIONS = (1,)

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]{0,63}$")
CRS_PATTERN = re.compile(r"^EPSG:\d{4,6}$")
FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,99}$")

GEOMETRY_TYPES = ("point", "line", "polygon", "none")
RENDERER_TYPES = ("single_symbol", "categorized", "graduated", "rule_based")
PROJECT_FORMATS = ("qgz", "qgs", "any")
EXPORT_FORMATS = ("pdf", "png", "jpg", "svg", "any")


class ParamSpec(object):
    """Describes one parameter of a check type or setup action."""

    def __init__(self, name, kind, required=False, description="",
                 choices=None, minimum=None, maximum=None, max_length=200):
        self.name = name
        self.kind = kind
        self.required = required
        self.description = description
        self.choices = choices
        self.minimum = minimum
        self.maximum = maximum
        self.max_length = max_length


class TypeSpec(object):
    """Describes a check type or setup action: its parameters and extra rules."""

    def __init__(self, name, description, params=(), rules=None):
        self.name = name
        self.description = description
        self.params = tuple(params)
        self.rules = rules  # callable(params) -> list of error strings

    def param(self, name):
        for spec in self.params:
            if spec.name == name:
                return spec
        return None


def _map_view_rules(params):
    errors = []
    if not params:
        errors.append("map_view needs at least one of 'point', 'extent', "
                      "'min_scale_denominator' or 'max_scale_denominator'")
    if "point" in params and "extent" in params:
        errors.append("use either 'point' or 'extent', not both")
    if ("point" in params or "extent" in params) and "crs" not in params:
        errors.append("'crs' is required when 'point' or 'extent' is given")
    if "crs" in params and "point" not in params and "extent" not in params:
        errors.append("'crs' is only meaningful with 'point' or 'extent'")
    low = params.get("min_scale_denominator")
    high = params.get("max_scale_denominator")
    if _is_number(low) and _is_number(high) and low > high:
        errors.append("'min_scale_denominator' (most zoomed in) must not be "
                      "greater than 'max_scale_denominator' (most zoomed out)")
    return errors


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _feature_selected_rules(params):
    if params.get("exactly_one") and params.get("select_all_matching"):
        return ["use either 'exactly_one' or 'select_all_matching', not both"]
    return []


def _layer_style_rules(params):
    errors = []
    if "renderer" not in params and not params.get("style_changed"):
        errors.append("layer_style needs 'renderer' or \"style_changed\": true")
    classified = params.get("renderer") in ("categorized", "graduated")
    for key in ("field", "min_classes"):
        if key in params and not classified:
            errors.append("'%s' is only allowed with \"renderer\": \"categorized\" or "
                          "\"graduated\"" % key)
    return errors


def _buffer_layer_rules(params):
    if ("field" in params) != ("value" in params):
        return ["use 'field' and 'value' together (to say which features must be buffered)"]
    return []


_SOURCE = ParamSpec(
    "source", "practice_file", required=True,
    description="File name of a practice data file listed in the lesson's "
                "'practice_data'. Resolved inside the lesson's working folder.")
_LAYER_NAME = ParamSpec(
    "layer_name", "string",
    description="Name of the layer inside the file (for example a "
                "GeoPackage table). Matched case-insensitively.")

CHECK_TYPES = {
    "map_view": TypeSpec(
        "map_view",
        "Passes when the map view shows a point or extent, optionally within "
        "a range of scales.",
        params=[
            ParamSpec("point", "coords2",
                      description="[x, y] that must be inside the visible map extent."),
            ParamSpec("extent", "bbox",
                      description="[xmin, ymin, xmax, ymax] that must be entirely visible."),
            ParamSpec("crs", "crs",
                      description="CRS of 'point' or 'extent', e.g. \"EPSG:27700\"."),
            ParamSpec("min_scale_denominator", "number", minimum=1,
                      description="Most zoomed-in scale allowed, e.g. 1000 for 1:1,000."),
            ParamSpec("max_scale_denominator", "number", minimum=1,
                      description="Most zoomed-out scale allowed, e.g. 25000 for 1:25,000."),
        ],
        rules=_map_view_rules),
    "layer_present": TypeSpec(
        "layer_present",
        "Passes when a layer from the given practice data file is in the project.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("geometry_type", "choice", choices=GEOMETRY_TYPES,
                      description="Required geometry type of the layer."),
        ]),
    "feature_selected": TypeSpec(
        "feature_selected",
        "Passes when a feature whose attribute 'field' equals 'value' is "
        "selected on a layer from the given practice data file.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("field", "string", required=True,
                      description="Attribute field name."),
            ParamSpec("value", "scalar", required=True,
                      description="Attribute value to look for (text is "
                                  "compared case-insensitively)."),
            ParamSpec("exactly_one", "boolean",
                      description="If true, exactly one feature must be selected."),
            ParamSpec("select_all_matching", "boolean",
                      description="If true, every feature whose 'field' equals 'value' "
                                  "must be selected, and no others."),
        ],
        rules=_feature_selected_rules),
    "layer_style": TypeSpec(
        "layer_style",
        "Passes when a practice layer's symbology uses a given renderer and/or "
        "has been changed since the step started.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("renderer", "choice", choices=RENDERER_TYPES,
                      description="Required renderer (the Symbology type)."),
            ParamSpec("field", "string",
                      description="Field the categorized/graduated renderer must "
                                  "classify by (case-insensitive)."),
            ParamSpec("min_classes", "integer", minimum=1, maximum=1000,
                      description="Minimum number of categories or ranges."),
            ParamSpec("style_changed", "boolean",
                      description="If true, the layer's symbology must differ from how "
                                  "it was when the step started."),
        ],
        rules=_layer_style_rules),
    "project_saved": TypeSpec(
        "project_saved",
        "Passes when the current project has been saved to a file, optionally "
        "in a given format, with relative paths, during this step.",
        params=[
            ParamSpec("format", "choice", choices=PROJECT_FORMATS,
                      description="Required file type (default \"any\")."),
            ParamSpec("relative_paths", "boolean",
                      description="If true, the project must store relative paths."),
            ParamSpec("saved_during_step", "boolean",
                      description="If true, the project must have been saved after "
                                  "the step started."),
            ParamSpec("no_unsaved_changes", "boolean",
                      description="If true, there must be no unsaved changes."),
        ]),
    "project_crs": TypeSpec(
        "project_crs",
        "Passes when the project's coordinate reference system (CRS) is the given one.",
        params=[
            ParamSpec("crs", "crs", required=True,
                      description="The CRS the project must use, e.g. \"EPSG:4326\"."),
        ]),
    "buffer_layer": TypeSpec(
        "buffer_layer",
        "Passes when a polygon layer in the project (not a practice layer) contains "
        "buffers of the given distance around the features of a practice layer.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("distance", "number", required=True, minimum=1, maximum=100000,
                      description="Buffer distance in metres (map units of the practice "
                                  "data). About 10% either way is accepted."),
            ParamSpec("field", "string",
                      description="With 'value': only features whose 'field' equals "
                                  "'value' must be buffered, and no others."),
            ParamSpec("value", "scalar",
                      description="See 'field' (text is compared case-insensitively)."),
        ],
        rules=_buffer_layer_rules),
    "field_values": TypeSpec(
        "field_values",
        "Passes when every feature of a practice layer has a field whose value equals "
        "the result of a QGIS expression, for example after using the Field Calculator.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("field", "string", required=True,
                      description="Name of the field to check (case-insensitive)."),
            ParamSpec("expression", "string", required=True, max_length=1000,
                      description="QGIS expression giving the expected value for each "
                                  "feature, e.g. \"population\" / 1000."),
            ParamSpec("tolerance", "number", minimum=0, maximum=1000000,
                      description="Largest difference allowed between numbers "
                                  "(default 0.001)."),
            ParamSpec("saved", "boolean",
                      description="If true, the field must be saved in the data file: no "
                                  "unsaved edits, and not a virtual field."),
        ]),
    "print_layout": TypeSpec(
        "print_layout",
        "Passes when the project has a print layout, optionally with a given name, "
        "containing the requested items.",
        params=[
            ParamSpec("name", "string", max_length=100,
                      description="Required layout name (case-insensitive)."),
            ParamSpec("map", "boolean", description="If true, the layout must have a map."),
            ParamSpec("legend", "boolean", description="If true, it must have a legend."),
            ParamSpec("scale_bar", "boolean", description="If true, it must have a scale bar."),
            ParamSpec("title", "boolean",
                      description="If true, it must have a text label with the learner's "
                                  "own text (not the default \"Lorem ipsum\")."),
        ]),
    "layout_exported": TypeSpec(
        "layout_exported",
        "Passes when a file of the given type is written, after the step started, to the "
        "lesson's practice data folder or to the folder QGIS last used for a layout export.",
        params=[
            ParamSpec("format", "choice", choices=EXPORT_FORMATS,
                      description="Required file type (default \"any\")."),
        ]),
    "manual": TypeSpec(
        "manual",
        "Cannot be detected automatically: the learner clicks a button to confirm.",
        params=[
            ParamSpec("button_label", "string", max_length=40,
                      description="Text for the confirmation button (default \"Done\")."),
        ]),
}

SETUP_ACTIONS = {
    "new_project": TypeSpec(
        "new_project",
        "Start a new, empty project. The learner is asked first, and QGIS's "
        "normal 'save changes?' prompt is respected. Must be the first action."),
    "copy_practice_data": TypeSpec(
        "copy_practice_data",
        "Copy the lesson's 'practice_data' files into a fresh working folder "
        "in the QGIS user profile."),
    "load_layer": TypeSpec(
        "load_layer",
        "Add a layer from the working copy of a practice data file. Requires "
        "'copy_practice_data' earlier in the list.",
        params=[
            _SOURCE,
            _LAYER_NAME,
            ParamSpec("display_name", "string", max_length=80,
                      description="Name shown in the Layers panel."),
            ParamSpec("label_field", "string",
                      description="If given, label features using this field."),
        ]),
    "zoom_to_full_extent": TypeSpec(
        "zoom_to_full_extent",
        "Zoom the map to show all layers in the project."),
}

# -- Game elements (all optional; sensible defaults apply) -------------------

#: XP for a step finished by its automatic check / by a manual "Done" step.
DEFAULT_STEP_XP_AUTOMATIC = 10
DEFAULT_STEP_XP_MANUAL = 5
#: Bonus XP for finishing a lesson.
DEFAULT_COMPLETION_XP = 20
MAX_XP = 500

#: A step's optional "highlight": features flashed on the map with the hint.
HIGHLIGHT = TypeSpec(
    "highlight",
    "Features to flash on the map when the learner reveals the step's hint.",
    params=[
        _SOURCE,
        _LAYER_NAME,
        ParamSpec("field", "string", required=True,
                  description="Attribute field to match."),
        ParamSpec("value", "scalar", required=True,
                  description="Features whose field equals this value are flashed "
                              "(text is matched case-insensitively)."),
    ])

#: A lesson's optional "badge", awarded the first time the lesson is completed.
BADGE = TypeSpec(
    "badge",
    "A badge awarded the first time the lesson is completed.",
    params=[
        ParamSpec("id", "badge_id", required=True,
                  description="Unique badge id: lower-case letters, digits and underscores."),
        ParamSpec("title", "string", required=True, max_length=40,
                  description="Short badge name."),
        ParamSpec("description", "string", required=True, max_length=200,
                  description="What the learner did to earn it."),
    ])

LESSON_REQUIRED_KEYS = ("format_version", "id", "title", "summary", "objective",
                        "estimated_minutes", "order", "steps")
LESSON_OPTIONAL_KEYS = ("practice_data", "setup", "author", "completion_xp", "badge")
STEP_REQUIRED_KEYS = ("id", "title", "instruction", "check")
STEP_OPTIONAL_KEYS = ("hint", "xp", "highlight")

MAX_TITLE_LENGTH = 120
MAX_SUMMARY_LENGTH = 1000
MAX_TEXT_LENGTH = 5000
MAX_STEPS = 50
