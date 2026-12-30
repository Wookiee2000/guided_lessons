# -*- coding: utf-8 -*-
"""Check type implementations (the QGIS integration layer).

Each check type declared in ``core/schema.py`` has a class here, registered in
``CHECK_CLASSES``. Checks look at *outcomes* (what is on the map, which layers
are loaded, what is selected) using the public PyQGIS API, never at which
buttons or menus were used. Keep any QGIS-version-specific code in this
package.

Lifecycle: the controller creates a check for the current step, calls
``connect(trigger)`` so the check can ask for re-evaluation when relevant QGIS
signals fire, calls ``evaluate()`` (debounced), and finally ``disconnect()``.
"""

import os
import time

from qgis.core import (
    NULL,
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCsException,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeatureRequest,
    QgsFields,
    QgsGeometry,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemScaleBar,
    QgsPointXY,
    QgsProviderRegistry,
    QgsReadWriteContext,
    QgsRectangle,
    QgsSettings,
    QgsVectorLayer,
)

from qgis.PyQt.QtCore import QDateTime, QTimer, QVariant
from qgis.PyQt.QtXml import QDomDocument

from ..core.paths import same_file, same_file_name, split_ogr_source


class CheckContext(object):
    """What a check may look at."""

    def __init__(self, iface, project, working_folder):
        self.iface = iface
        self.project = project
        self.working_folder = working_folder

    @property
    def canvas(self):
        return self.iface.mapCanvas()


class CheckResult(object):
    def __init__(self, passed, message=""):
        self.passed = bool(passed)
        self.message = message

    def __repr__(self):
        return "CheckResult(%r, %r)" % (self.passed, self.message)


class BaseCheck(object):
    type_name = None
    automatic = True
    #: If set, also re-evaluate every ``poll_ms`` milliseconds while active
    #: (for outcomes QGIS gives no reliable signal for, such as files written).
    poll_ms = 0

    def __init__(self, params, context):
        self.params = params
        self.context = context
        self._connections = []
        self._trigger = None

    def connect(self, trigger):
        """Start listening; ``trigger()`` requests a (debounced) evaluation."""
        self._trigger = trigger
        self._connect_signals()
        if self.poll_ms:
            self._poll_timer = QTimer()
            self._poll_timer.setInterval(self.poll_ms)
            self._poll_timer.timeout.connect(self._request)
            self._poll_timer.start()

    def disconnect(self):
        timer = getattr(self, "_poll_timer", None)
        if timer is not None:
            timer.stop()
            try:
                timer.timeout.disconnect(self._request)
            except (TypeError, RuntimeError):
                pass
            self._poll_timer = None
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass  # already disconnected, or the sender has been deleted
        self._connections = []
        self._trigger = None

    def _listen(self, signal, slot):
        signal.connect(slot)
        self._connections.append((signal, slot))

    def _request(self, *_args):
        if self._trigger is not None:
            self._trigger()

    def _connect_signals(self):
        pass

    def evaluate(self):
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Helpers for finding practice layers in the project
# ---------------------------------------------------------------------------

def decode_layer_source(layer):
    """Return (path, layer_name) for a file-based layer."""
    try:
        parts = QgsProviderRegistry.instance().decodeUri(layer.providerType(), layer.source())
    except Exception:  # pragma: no cover - defensive; provider may be missing
        parts = {}
    path = parts.get("path") or ""
    layer_name = parts.get("layerName") or None
    if not path:
        path, layer_name = split_ogr_source(layer.source())
    return path, layer_name


def find_practice_layers(project, working_folder, source, layer_name=None):
    """Vector layers whose data source is ``source`` in the working folder.

    Returns (matches, near_misses): near misses have the right file name but
    come from a different folder, which gives the learner a useful hint.
    """
    expected = os.path.join(working_folder or "", source)
    matches, near_misses = [], []
    for layer in project.mapLayers().values():
        if not isinstance(layer, QgsVectorLayer):
            continue
        path, inner_name = decode_layer_source(layer)
        if layer_name and (inner_name or "").casefold() != layer_name.casefold():
            # A single-table file may report no inner layer name at all.
            if inner_name:
                continue
        if working_folder and same_file(path, expected):
            matches.append(layer)
        elif path and same_file_name(path, source):
            near_misses.append(layer)
    return matches, near_misses


def _geometry_matches(layer, wanted):
    if not wanted:
        return True
    mapping = {
        "point": Qgis.GeometryType.Point,
        "line": Qgis.GeometryType.Line,
        "polygon": Qgis.GeometryType.Polygon,
        "none": Qgis.GeometryType.Null,
    }
    return layer.geometryType() == mapping[wanted]


def _format_scale(denominator):
    return "1:{:,.0f}".format(denominator)


# ---------------------------------------------------------------------------
# Check types
# ---------------------------------------------------------------------------

class ManualCheck(BaseCheck):
    type_name = "manual"
    automatic = False

    def evaluate(self):
        return CheckResult(False, "")


class MapViewCheck(BaseCheck):
    type_name = "map_view"

    def _connect_signals(self):
        canvas = self.context.canvas
        self._listen(canvas.extentsChanged, self._request)
        self._listen(canvas.destinationCrsChanged, self._request)

    def evaluate(self):
        canvas = self.context.canvas
        settings = canvas.mapSettings()
        visible = canvas.extent()
        scale = canvas.scale()
        params = self.params

        if "point" in params or "extent" in params:
            source_crs = QgsCoordinateReferenceSystem(params["crs"])
            transform = QgsCoordinateTransform(source_crs, settings.destinationCrs(),
                                               self.context.project)
            try:
                if "point" in params:
                    x, y = params["point"]
                    target = transform.transform(QgsPointXY(x, y))
                    in_view = visible.contains(target)
                    what = "The place you are looking for"
                else:
                    xmin, ymin, xmax, ymax = params["extent"]
                    target = transform.transformBoundingBox(QgsRectangle(xmin, ymin, xmax, ymax))
                    in_view = visible.contains(target)
                    what = "The whole area"
            except QgsCsException:
                return CheckResult(False, "The map's coordinate reference system cannot "
                                          "show this place.")
            if not in_view:
                return CheckResult(False, "%s is not in view yet." % what)

        low = params.get("min_scale_denominator")
        high = params.get("max_scale_denominator")
        if high is not None and scale > high:
            return CheckResult(False, "Zoom in further. The scale is %s; "
                                      "aim for %s or closer." % (_format_scale(scale),
                                                                 _format_scale(high)))
        if low is not None and scale < low:
            return CheckResult(False, "You have zoomed in too far. The scale is %s; "
                                      "zoom out to %s or further." % (_format_scale(scale),
                                                                      _format_scale(low)))
        return CheckResult(True, "The map view is just right.")


class LayerPresentCheck(BaseCheck):
    type_name = "layer_present"

    def _connect_signals(self):
        project = self.context.project
        self._listen(project.layersAdded, self._request)
        self._listen(project.layersRemoved, self._request)

    def evaluate(self):
        p = self.params
        matches, near = find_practice_layers(self.context.project, self.context.working_folder,
                                             p["source"], p.get("layer_name"))
        good = [l for l in matches if _geometry_matches(l, p.get("geometry_type"))]
        if good:
            return CheckResult(True, "The layer has been added.")
        if matches:
            return CheckResult(False, "A layer from %s is loaded, but it is not the one this "
                                      "step asks for." % p["source"])
        if near:
            return CheckResult(False, "%s is loaded, but from a different folder. Please add "
                                      "the copy in the practice data folder." % p["source"])
        return CheckResult(False, "The layer has not been added yet.")


class PracticeLayerCheck(BaseCheck):
    """Base for checks that watch signals on the practice layer(s) themselves.

    Subclasses list the layer signal names in ``layer_signals``; connections
    are re-made whenever layers are added or removed, and all are removed in
    ``disconnect()``.
    """

    layer_signals = ()

    def _connect_signals(self):
        project = self.context.project
        self._layer_connections = []
        self._listen(project.layersAdded, self._layers_changed)
        self._listen(project.layersRemoved, self._layers_changed)
        self._hook_layers()

    def disconnect(self):
        self._unhook_layers()
        super(PracticeLayerCheck, self).disconnect()

    def practice_layers(self):
        return find_practice_layers(self.context.project, self.context.working_folder,
                                    self.params["source"], self.params.get("layer_name"))

    def _layers_changed(self, *_args):
        self._hook_layers()
        self._request()

    def _hook_layers(self):
        self._unhook_layers()
        matches, _ = self.practice_layers()
        for layer in matches:
            for name in self.layer_signals:
                signal = getattr(layer, name, None)
                if signal is not None:
                    signal.connect(self._request)
                    self._layer_connections.append(signal)
            self._layer_hooked(layer)

    def _layer_hooked(self, layer):
        pass

    def _unhook_layers(self):
        for signal in getattr(self, "_layer_connections", []):
            try:
                signal.disconnect(self._request)
            except (TypeError, RuntimeError):
                pass  # already disconnected, or the layer has been deleted
        self._layer_connections = []


class FeatureSelectedCheck(PracticeLayerCheck):
    type_name = "feature_selected"
    layer_signals = ("selectionChanged",)

    @staticmethod
    def _values_equal(actual, wanted):
        if actual is None:
            return False
        if isinstance(wanted, (int, float)) and not isinstance(wanted, bool):
            try:
                return float(actual) == float(wanted)
            except (TypeError, ValueError):
                return False
        return str(actual).strip().casefold() == str(wanted).strip().casefold()

    def evaluate(self):
        p = self.params
        matches, near = find_practice_layers(self.context.project, self.context.working_folder,
                                             p["source"], p.get("layer_name"))
        if not matches:
            if near:
                return CheckResult(False, "Please use the practice layer from the practice "
                                          "data folder.")
            return CheckResult(False, "The practice layer is not in the project. Try "
                                      "restarting the lesson.")
        field = p["field"]
        if p.get("select_all_matching"):
            return self._evaluate_all_matching(matches, field, p["value"])
        wrong_count = False
        for layer in matches:
            index = layer.fields().lookupField(field)
            if index < 0:
                continue
            count = layer.selectedFeatureCount()
            if count == 0:
                continue
            request = QgsFeatureRequest().setFlags(QgsFeatureRequest.Flag.NoGeometry)
            request.setSubsetOfAttributes([index])
            found = any(self._values_equal(f.attribute(index), p["value"])
                        for f in layer.getSelectedFeatures(request))
            if found:
                if p.get("exactly_one") and count != 1:
                    wrong_count = True
                    continue
                return CheckResult(True, "The right feature is selected.")
        if wrong_count:
            return CheckResult(False, "The right feature is selected, but so are others. "
                                      "Select only that one.")
        if any(l.selectedFeatureCount() for l in matches):
            return CheckResult(False, "Something is selected, but not the feature this step "
                                      "asks for.")
        return CheckResult(False, "Nothing is selected yet.")

    def _evaluate_all_matching(self, layers, field, value):
        for layer in layers:
            index = layer.fields().lookupField(field)
            if index < 0:
                continue
            request = QgsFeatureRequest().setFlags(QgsFeatureRequest.Flag.NoGeometry)
            request.setSubsetOfAttributes([index])
            wanted = set(f.id() for f in layer.getFeatures(request)
                         if self._values_equal(f.attribute(index), value))
            selected = set(layer.selectedFeatureIds())
            if wanted and selected == wanted:
                return CheckResult(True, "Exactly the right features are selected.")
            if not selected:
                return CheckResult(False, "Nothing is selected yet.")
            missing = len(wanted - selected)
            extra = len(selected - wanted)
            if extra:
                return CheckResult(False, "%d selected feature%s should not be selected."
                                   % (extra, " is" if extra == 1 else "s are"))
            return CheckResult(False, "Nearly: %d more feature%s still to be selected."
                               % (missing, " is" if missing == 1 else "s are"))
        return CheckResult(False, "Nothing is selected yet.")


RENDERER_NAMES = {
    "single_symbol": ("singleSymbol", "Single Symbol"),
    "categorized": ("categorizedSymbol", "Categorized"),
    "graduated": ("graduatedSymbol", "Graduated"),
    "rule_based": ("RuleRenderer", "Rule-based"),
}


def renderer_signature(layer):
    """A text snapshot of the layer's whole symbology, for change detection."""
    renderer = layer.renderer()
    if renderer is None:
        return ""
    document = QDomDocument()
    document.appendChild(renderer.save(document, QgsReadWriteContext()))
    return document.toString()


def _field_matches(attribute, wanted):
    attribute = (attribute or "").strip().strip('"').strip()
    return attribute.casefold() == wanted.strip().casefold()


class LayerStyleCheck(PracticeLayerCheck):
    type_name = "layer_style"
    # rendererChanged: a new renderer is set (Layer Styling panel, Properties).
    # styleChanged / repaintRequested: a symbol is edited in place (e.g. the
    # colour wheel in the Layers panel context menu).
    layer_signals = ("rendererChanged", "styleChanged", "repaintRequested")

    def connect(self, trigger):
        self._baseline = {}
        super(LayerStyleCheck, self).connect(trigger)

    def _layer_hooked(self, layer):
        # First time a layer is seen during this step: remember its style.
        if self.params.get("style_changed") and layer.id() not in self._baseline:
            self._baseline[layer.id()] = renderer_signature(layer)

    def evaluate(self):
        p = self.params
        matches, near = self.practice_layers()
        if not matches:
            if near:
                return CheckResult(False, "Please use the practice layer from the practice "
                                          "data folder.")
            return CheckResult(False, "The practice layer is not in the project. Try "
                                      "restarting the lesson.")
        baseline = getattr(self, "_baseline", {})
        messages = []
        for layer in matches:
            message = self._evaluate_layer(layer, baseline)
            if message is None:
                return CheckResult(True, "The layer's style has been changed.")
            messages.append(message)
        return CheckResult(False, messages[0])

    def _evaluate_layer(self, layer, baseline):
        """Return None if this layer passes, or feedback text."""
        p = self.params
        if p.get("style_changed"):
            before = baseline.setdefault(layer.id(), renderer_signature(layer))
            if renderer_signature(layer) == before:
                return "The style has not been changed yet."
        wanted = p.get("renderer")
        if wanted is None:
            return None
        renderer = layer.renderer()
        internal, label = RENDERER_NAMES[wanted]
        if renderer is None or renderer.type() != internal:
            return "Change the symbology type to \u201c%s\u201d." % label
        if wanted in ("categorized", "graduated"):
            if "field" in p and not _field_matches(renderer.classAttribute(), p["field"]):
                return "Choose the field \u201c%s\u201d as the Value." % p["field"]
            classes = (renderer.categories() if wanted == "categorized"
                       else renderer.ranges())
            minimum = p.get("min_classes", 1)
            if len(classes) < minimum:
                return ("There are no classes yet. Click \u201cClassify\u201d to create them."
                        if not classes else
                        "There are only %d classes; at least %d are needed."
                        % (len(classes), minimum))
        return None


class ProjectSavedCheck(BaseCheck):
    type_name = "project_saved"

    def _connect_signals(self):
        project = self.context.project
        self._baseline = QDateTime(project.lastSaveDateTime())
        self._saw_save = False
        self._listen(project.fileNameChanged, self._request)
        self._listen(project.isDirtyChanged, self._request)
        # dirtySet fires on every change, even when the project already had
        # unsaved changes (isDirtyChanged only fires when the state flips).
        dirty_set = getattr(project, "dirtySet", None)
        if dirty_set is not None:
            self._listen(dirty_set, self._request)
        saved = getattr(project, "projectSaved", None)
        if saved is not None:
            self._listen(saved, self._on_saved)

    def _on_saved(self, *_args):
        self._saw_save = True
        self._request()

    @staticmethod
    def _uses_relative_paths(project):
        try:
            return project.filePathStorage() == Qgis.FilePathType.Relative
        except AttributeError:  # pragma: no cover - older API
            absolute, _ok = project.readBoolEntry("Paths", "/Absolute", False)
            return not absolute

    def evaluate(self):
        p = self.params
        project = self.context.project
        file_name = project.fileName()
        if not file_name:
            return CheckResult(False, "The project has not been saved to a file yet.")
        if p.get("saved_during_step"):
            last = project.lastSaveDateTime()
            baseline = getattr(self, "_baseline", QDateTime())
            saved_now = getattr(self, "_saw_save", False) or (
                last.isValid() and (not baseline.isValid() or last > baseline))
            if not saved_now:
                return CheckResult(False, "Save the project now (Project \u25b8 Save, or "
                                          "Ctrl+S).")
        wanted = p.get("format", "any")
        extension = os.path.splitext(file_name)[1].casefold()
        if wanted != "any" and extension != "." + wanted:
            return CheckResult(False, "The project was saved as a %s file; save it as a "
                                      ".%s file instead." % (extension or "different", wanted))
        if p.get("relative_paths") and not self._uses_relative_paths(project):
            return CheckResult(False, "The project is set to save absolute paths. Change "
                                      "\u201cSave paths\u201d to Relative, then save again.")
        if p.get("no_unsaved_changes") and project.isDirty():
            return CheckResult(False, "There are unsaved changes. Save the project again.")
        return CheckResult(True, "The project has been saved.")


def _is_null(value):
    return value is None or value == NULL or (isinstance(value, QVariant) and value.isNull())


def _values_match(actual, expected, tolerance):
    """Compare an attribute with an expected value: numbers within ``tolerance``,
    text ignoring surrounding spaces and upper/lower case."""
    if _is_null(actual) or _is_null(expected):
        return _is_null(actual) and _is_null(expected)
    if not isinstance(expected, str) or not isinstance(actual, str):
        try:
            a, e = float(actual), float(expected)
            return abs(a - e) <= tolerance + 1e-9 * abs(e)
        except (TypeError, ValueError):
            pass
    return str(actual).strip().casefold() == str(expected).strip().casefold()


def _describe_crs(crs):
    description = crs.description()
    return "%s (%s)" % (crs.authid(), description) if description else crs.authid()


def _plural(count, word):
    return "%d %s%s" % (count, word, "" if count == 1 else "s")


def _missing_layer_result(near):
    if near:
        return CheckResult(False, "Please use the practice layer from the practice data folder.")
    return CheckResult(False, "The practice layer is not in the project. Try restarting the "
                              "lesson.")


class ProjectCrsCheck(BaseCheck):
    type_name = "project_crs"

    def _connect_signals(self):
        self._listen(self.context.project.crsChanged, self._request)

    def evaluate(self):
        wanted_id = self.params["crs"]
        wanted = QgsCoordinateReferenceSystem(wanted_id)
        current = self.context.project.crs()
        if current.isValid() and (current.authid().upper() == wanted_id.upper()
                                  or (wanted.isValid() and current == wanted)):
            return CheckResult(True, "The project now uses %s." % _describe_crs(current))
        now = _describe_crs(current) if current.isValid() else "not set"
        target = _describe_crs(wanted) if wanted.isValid() else wanted_id
        return CheckResult(False, "The project CRS is %s. Change it to %s." % (now, target))


class BufferLayerCheck(BaseCheck):
    """Looks at the *result* of a buffer, whichever tool or options made it.

    A polygon layer passes when, in the practice data's CRS:

    * every wanted input feature lies inside it, at about ``distance`` from its
      edge (so dissolved and separate buffers both pass), and
    * every vertex of it is within about ``distance`` of a wanted feature (so
      buffers that are too large, or around other features, do not pass).
    """

    type_name = "buffer_layer"
    LOW, HIGH = 0.9, 1.1

    def _connect_signals(self):
        project = self.context.project
        self._order = list(project.mapLayers().keys())
        self._listen(project.layersAdded, self._layers_added)
        self._listen(project.layersRemoved, self._request)

    def _layers_added(self, layers):
        for layer in layers:
            self._order.append(layer.id())
        self._request()

    def _inputs(self):
        """(crs, wanted geometries, all geometries) from the working copy."""
        p = self.params
        path = os.path.join(self.context.working_folder or "", p["source"])
        uri = path + ("|layername=%s" % p["layer_name"] if p.get("layer_name") else "")
        layer = QgsVectorLayer(uri, "buffer check input", "ogr")
        if not layer.isValid():
            return None, [], []
        index = layer.fields().lookupField(p["field"]) if "field" in p else -1
        wanted, everything = [], []
        for feature in layer.getFeatures():
            geometry = feature.geometry()
            if geometry is None or geometry.isEmpty():
                continue
            everything.append(QgsGeometry(geometry))
            if "field" not in p or (index >= 0 and FeatureSelectedCheck._values_equal(
                    feature.attribute(index), p["value"])):
                wanted.append(QgsGeometry(geometry))
        return layer.crs(), wanted, everything

    def _candidates(self):
        project = self.context.project
        expected = os.path.join(self.context.working_folder or "", self.params["source"])
        order = dict((layer_id, i) for i, layer_id in enumerate(getattr(self, "_order", [])))
        found = []
        for layer_id, layer in project.mapLayers().items():
            if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
                continue
            if layer.geometryType() != Qgis.GeometryType.Polygon:
                continue
            if same_file(decode_layer_source(layer)[0], expected):
                continue  # the practice data itself
            found.append(layer)
        found.sort(key=lambda l: order.get(l.id(), -1), reverse=True)  # newest first
        return found

    def evaluate(self):
        p = self.params
        crs, wanted, everything = self._inputs()
        if crs is None:
            return CheckResult(False, "The practice data could not be read. Try restarting the "
                                      "lesson.")
        if not wanted:
            return CheckResult(False, "None of the practice features match this step. The "
                                      "lesson file may contain a mistake.")
        candidates = self._candidates()
        if not candidates:
            return CheckResult(False, "No buffer layer yet. When the Buffer tool has run, its "
                                      "result appears in the Layers panel as a new layer.")
        messages = []
        for layer in candidates:
            message = self._evaluate_layer(layer, crs, wanted, everything, p["distance"])
            if message is None:
                return CheckResult(True, "\u201c%s\u201d contains the right buffers." % layer.name())
            messages.append("\u201c%s\u201d: %s" % (layer.name(), message))
        return CheckResult(False, messages[0])

    def _evaluate_layer(self, layer, crs, wanted, everything, distance):
        transform = QgsCoordinateTransform(layer.crs(), crs, self.context.project)
        geometries = []
        try:
            for feature in layer.getFeatures():
                geometry = QgsGeometry(feature.geometry())
                if geometry.isEmpty():
                    continue
                if layer.crs() != crs:
                    geometry.transform(transform)
                geometries.append(geometry)
        except QgsCsException:
            return "its coordinates cannot be compared with the practice data."
        if not geometries:
            return "the layer has no features."
        union = QgsGeometry.unaryUnion(geometries)
        if union is None or union.isEmpty():
            return "its polygons could not be read."
        boundary = QgsGeometry(union.constGet().boundary())
        uncovered = sum(1 for g in wanted if not union.contains(g))
        if uncovered:
            return ("%s that should be buffered %s not inside it. If you ticked "
                    "\u201cSelected features only\u201d, check which features were selected."
                    % (_plural(uncovered, "feature"), "is" if uncovered == 1 else "are"))
        size = min(g.distance(boundary) for g in wanted)
        if size < self.LOW * distance:
            return ("the buffers are only about %s m wide; this step asks for %s m."
                    % ("{:,.0f}".format(size), "{:,.0f}".format(distance)))
        target = QgsGeometry.collectGeometry(wanted)
        every = QgsGeometry.collectGeometry(everything)
        limit = self.HIGH * distance
        far = []
        for vertex in union.vertices():
            point = QgsGeometry.fromPointXY(QgsPointXY(vertex.x(), vertex.y()))
            if target.distance(point) > limit:
                far.append(point)
        if not far:
            return None
        if size <= limit and all(every.distance(point) <= limit for point in far):
            return ("it also has buffers around features this step does not ask for. Select "
                    "the right features first and tick \u201cSelected features only\u201d.")
        return ("the buffers are larger than %s m. Check the distance and that its unit is "
                "metres." % "{:,.0f}".format(distance))


EXPRESSION_ORIGIN = (Qgis.FieldOrigin.Expression if hasattr(Qgis, "FieldOrigin")
                     else QgsFields.OriginExpression)  # a virtual field


class FieldValuesCheck(PracticeLayerCheck):
    type_name = "field_values"
    layer_signals = ("attributeAdded", "attributeDeleted", "attributeValueChanged",
                     "updatedFields", "afterCommitChanges", "afterRollBack",
                     "editingStarted", "editingStopped", "layerModified")

    def evaluate(self):
        p = self.params
        matches, near = self.practice_layers()
        if not matches:
            return _missing_layer_result(near)
        expression = QgsExpression(p["expression"])
        if expression.hasParserError():
            return CheckResult(False, "This lesson's expression cannot be read (%s). The lesson "
                                      "file contains a mistake." % expression.parserErrorString())
        messages = []
        for layer in matches:
            message = self._evaluate_layer(layer, expression)
            if message is None:
                return CheckResult(True, "Every value in \u201c%s\u201d is right." % p["field"])
            messages.append(message)
        return CheckResult(False, messages[0])

    def _evaluate_layer(self, layer, expression):
        p = self.params
        field = p["field"]
        fields = layer.fields()
        index = fields.lookupField(field)
        if index < 0:
            return "There is no field called \u201c%s\u201d on the %s layer yet." % (field, layer.name())
        tolerance = p.get("tolerance", 0.001)
        context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
        expression.prepare(context)
        name_index = fields.lookupField("name")
        wrong, total, example, whole_numbers = 0, 0, None, False
        for feature in layer.getFeatures():
            context.setFeature(feature)
            expected = expression.evaluate(context)
            actual = feature.attribute(index)
            total += 1
            if _values_match(actual, expected, tolerance):
                continue
            wrong += 1
            if isinstance(actual, int) and isinstance(expected, float) and expected != int(expected):
                whole_numbers = True
            if example is None:
                label = feature.attribute(name_index) if name_index >= 0 else feature.id()
                example = (label, "empty" if _is_null(expected) else expected,
                           "empty" if _is_null(actual) else actual)
        if total == 0:
            return "The layer has no features."
        if wrong:
            message = ("%d of %d values in \u201c%s\u201d are not right yet. For example, for %s it "
                       "should be %s but is %s." % ((wrong, total, field) + example))
            if whole_numbers:
                message += (" The field holds whole numbers: create it as a "
                            "\u201cDecimal number (real)\u201d field instead.")
            return message
        if p.get("saved"):
            if fields.fieldOrigin(index) == EXPRESSION_ORIGIN:
                return ("\u201c%s\u201d is a virtual field, so it is not saved in the data file. "
                        "Create it again without ticking \u201cCreate virtual field\u201d." % field)
            if layer.isEditable() and layer.isModified():
                return ("The values are right, but not saved yet. Click \u201cSave Layer "
                        "Edits\u201d (or turn editing off and choose Save).")
        return None


def _layout_items(layout):
    return [item for item in layout.items() if hasattr(item, "uuid")]


class PrintLayoutCheck(BaseCheck):
    type_name = "print_layout"
    poll_ms = 1000  # items added in the layout designer have no project-level signal

    def _connect_signals(self):
        manager = self.context.project.layoutManager()
        for name in ("layoutAdded", "layoutRemoved", "layoutRenamed"):
            signal = getattr(manager, name, None)
            if signal is not None:
                self._listen(signal, self._request)

    def evaluate(self):
        p = self.params
        layouts = list(self.context.project.layoutManager().printLayouts())
        if not layouts:
            return CheckResult(False, "There is no print layout yet. Choose Project \u25b8 New "
                                      "Print Layout\u2026")
        wanted_name = p.get("name")
        if wanted_name:
            named = [l for l in layouts
                     if l.name().strip().casefold() == wanted_name.strip().casefold()]
            if not named:
                return CheckResult(False, "There is a layout called \u201c%s\u201d, but this step "
                                          "looks for one called \u201c%s\u201d. Rename it in "
                                          "Project \u25b8 Layout Manager\u2026"
                                   % (layouts[0].name(), wanted_name))
            layouts = named
        best = None
        for layout in layouts:
            missing = self._missing(layout)
            if not missing:
                return CheckResult(True, "The layout \u201c%s\u201d has everything it needs."
                                   % layout.name())
            if best is None or len(missing) < len(best[1]):
                best = (layout, missing)
        layout, missing = best
        if len(missing) > 1:
            missing = ", ".join(missing[:-1]) + " and " + missing[-1]
        else:
            missing = missing[0]
        return CheckResult(False, "The layout \u201c%s\u201d still needs %s." % (layout.name(), missing))

    def _missing(self, layout):
        p = self.params
        items = _layout_items(layout)
        missing = []
        if p.get("map") and not any(isinstance(i, QgsLayoutItemMap) for i in items):
            missing.append("a map")
        if p.get("title"):
            texts = [i.text().strip() for i in items if isinstance(i, QgsLayoutItemLabel)]
            if not any(t and t.casefold() != "lorem ipsum" for t in texts):
                missing.append("a title (a text label with your own words)")
        if p.get("legend") and not any(isinstance(i, QgsLayoutItemLegend) for i in items):
            missing.append("a legend")
        if p.get("scale_bar") and not any(isinstance(i, QgsLayoutItemScaleBar) for i in items):
            missing.append("a scale bar")
        return missing


EXPORT_EXTENSIONS = {
    "pdf": (".pdf",),
    "png": (".png",),
    "jpg": (".jpg", ".jpeg"),
    "svg": (".svg",),
}
EXPORT_EXTENSIONS["any"] = tuple(e for v in list(EXPORT_EXTENSIONS.values()) for e in v)
EXPORT_LABELS = {"pdf": "PDF", "png": "PNG image", "jpg": "JPEG image", "svg": "SVG file",
                 "any": "PDF or image"}
#: Where QGIS remembers the folder of the last layout export (QGIS 3.x).
LAST_EXPORT_DIR_KEYS = ("app/lastLayoutExportDir", "lastLayoutExportDir")


def last_layout_export_dir():
    settings = QgsSettings()
    for key in LAST_EXPORT_DIR_KEYS:
        try:
            value = settings.value(key, "")
        except Exception:  # pragma: no cover - defensive
            value = ""
        if value and isinstance(value, str) and os.path.isdir(value):
            return value
    return None


class LayoutExportedCheck(BaseCheck):
    """Passes when a new export file appears. QGIS has no public signal for a
    layout export, so the folders are looked at once a second."""

    type_name = "layout_exported"
    poll_ms = 1000
    SLACK_SECONDS = 2  # file-system timestamps can be coarse

    def _connect_signals(self):
        self._since = time.time() - self.SLACK_SECONDS

    def _folders(self):
        """[(folder, look in sub-folders too)]"""
        folders = []
        if self.context.working_folder and os.path.isdir(self.context.working_folder):
            folders.append((self.context.working_folder, True))
        last = last_layout_export_dir()
        if last:
            folders.append((last, False))
        return folders

    def _new_files(self, extensions):
        since = getattr(self, "_since", 0)
        found = []
        for folder, recurse in self._folders():
            for root, dirs, files in os.walk(folder):
                for name in files:
                    if not name.casefold().endswith(extensions):
                        continue
                    path = os.path.join(root, name)
                    try:
                        info = os.stat(path)
                    except OSError:
                        continue
                    if info.st_mtime >= since and info.st_size > 0:
                        found.append(path)
                if not recurse or root.count(os.sep) - folder.count(os.sep) >= 2:
                    dirs[:] = []
        return found

    def evaluate(self):
        wanted = self.params.get("format", "any")
        found = self._new_files(EXPORT_EXTENSIONS[wanted])
        if found:
            return CheckResult(True, "Exported: %s" % os.path.basename(found[0]))
        other = self._new_files(EXPORT_EXTENSIONS["any"])
        if other:
            return CheckResult(False, "%s was exported, but this step asks for a %s."
                               % (os.path.basename(other[0]), EXPORT_LABELS[wanted]))
        return CheckResult(False, "No new %s found yet. Export the layout and save it in the "
                                  "lesson's practice data folder." % EXPORT_LABELS[wanted])


CHECK_CLASSES = dict((cls.type_name, cls) for cls in
                     (MapViewCheck, LayerPresentCheck, FeatureSelectedCheck, LayerStyleCheck,
                      ProjectSavedCheck, ProjectCrsCheck, BufferLayerCheck, FieldValuesCheck,
                      PrintLayoutCheck, LayoutExportedCheck, ManualCheck))


def create_check(check, context):
    """Create the implementation object for a parsed lesson ``Check``."""
    return CHECK_CLASSES[check.type](check.params, context)
