# -*- coding: utf-8 -*-
"""Implementations of the fixed list of lesson setup actions."""

import os

from qgis.core import (
    QgsApplication,
    QgsCoordinateTransform,
    QgsPalLayerSettings,
    QgsRectangle,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)

from ..core.working_copy import prepare_working_folder


class SetupCancelled(Exception):
    """The learner chose not to continue (for example, kept their project)."""


class SetupError(Exception):
    """Setup failed; the message is suitable for showing to the learner."""


def working_root():
    """Root of all working folders, inside the active QGIS user profile."""
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "guided_lessons", "working")


def run_setup(lesson, iface, project, data_dir, confirm_new_project, working_folder=None):
    """Run the lesson's setup actions in order. Returns the working folder.

    ``confirm_new_project()`` must ask the learner and return True to continue.
    """
    started_new_project = False
    for action in lesson.setup:
        name = action.action
        if name == "new_project":
            if not confirm_new_project():
                raise SetupCancelled()
            # QGIS shows its usual "save changes?" prompt; False means cancelled.
            if not iface.newProject(True):
                raise SetupCancelled()
            started_new_project = True
        elif name == "copy_practice_data":
            try:
                working_folder = prepare_working_folder(working_root(), lesson.id,
                                                        lesson.practice_data, data_dir)
            except (IOError, OSError) as exc:
                raise SetupError("The practice data could not be copied: %s" % exc)
        elif name == "load_layer":
            _load_layer(action.params, project, working_folder, started_new_project)
        elif name == "zoom_to_full_extent":
            zoom_to_full_extent(iface.mapCanvas(), project)
        else:  # pragma: no cover - prevented by validation
            raise SetupError("Unknown setup action %r" % name)
    return working_folder


def _load_layer(params, project, working_folder, started_new_project):
    path = os.path.join(working_folder, params["source"])
    layer_name = params.get("layer_name")
    uri = path + ("|layername=%s" % layer_name if layer_name else "")
    display = params.get("display_name") or layer_name or os.path.splitext(params["source"])[0]
    layer = QgsVectorLayer(uri, display, "ogr")
    if not layer.isValid():
        raise SetupError("The practice layer %s could not be opened." % display)
    first_layer = started_new_project and not project.mapLayers()
    if params.get("label_field"):
        settings = QgsPalLayerSettings()
        settings.fieldName = params["label_field"]
        settings.enabled = True
        layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        layer.setLabelsEnabled(True)
    project.addMapLayer(layer)
    if first_layer and layer.crs().isValid():
        # Only in a project this lesson has just created.
        project.setCrs(layer.crs())


def zoom_to_full_extent(canvas, project):
    """Show every layer in the project (computed directly so it does not
    depend on the canvas having picked up newly added layers yet)."""
    dest_crs = canvas.mapSettings().destinationCrs()
    full = QgsRectangle()
    full.setNull()
    for layer in project.mapLayers().values():
        extent = layer.extent()
        if extent.isNull():
            continue
        if layer.crs() != dest_crs and layer.crs().isValid() and dest_crs.isValid():
            extent = QgsCoordinateTransform(layer.crs(), dest_crs, project).transformBoundingBox(extent)
        full.combineExtentWith(extent)
    if full.isNull():
        canvas.zoomToFullExtent()
    else:
        full.scale(1.05)
        canvas.setExtent(full)
    canvas.refresh()
