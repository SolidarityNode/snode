"""QGIS Processing script: direction and speed fields on a package's network edges (ADR 0024).

Adds, per mode (walk, car), the fields that QGIS's network analysis reads (Processing → Network
analysis, for example "Shortest path (point to point)"):

* ``direction_<mode>``: ``forward`` (one-way as drawn), ``backward`` (one-way against the
  drawing), ``both``, or ``none`` (the mode cannot use the edge: filter these out);
* ``speed_<mode>_kmh``: the speed that makes QGIS's time (geometry length ÷ speed) equal the
  package's time. QGIS has one speed per edge, so where the two directions differ the time of
  the forward direction is used; check those times in the platform (docs/data-processing/
  network-qgis.md).

Install: Processing Toolbox → Scripts → Add Script to Toolbox…, then run "SolidarityNode →
Package network: direction and speed fields" on the ``network_edges`` layer of a package's
``layers.gpkg``. The same result with the field calculator: see network-qgis.md.

QGIS is a tool for preparing and checking data, never a runtime dependency of the platform.
"""

from __future__ import annotations

from typing import Any

from qgis.core import (  # type: ignore[import-not-found]
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
)
from qgis.PyQt.QtCore import QMetaType  # type: ignore[import-not-found]

MODES = ("walk", "car")


def direction_and_speed(
    length_km: float, there: float | None, back: float | None
) -> tuple[str, float | None]:
    """Return the QGIS direction value and speed (km/h) of one edge and mode.

    Args:
        length_km: Length of the edge geometry in kilometres (what QGIS divides by the speed).
        there: Minutes from → to (``travel_time_<mode>_min``); ``None``: not passable that way.
        back: Minutes to → from (``travel_time_<mode>_tf_min``); ``None``: not passable.
    """
    if there is None and back is None:
        return "none", None
    if back is None:
        direction, minutes = "forward", there
    elif there is None:
        direction, minutes = "backward", back
    else:
        direction, minutes = "both", there
    assert minutes is not None
    if minutes <= 0:
        return direction, None
    return direction, length_km / (minutes / 60)


class PackageNetworkDirections(QgsProcessingAlgorithm):  # type: ignore[misc]
    """Add direction and speed fields per mode to a package's network edges."""

    INPUT = "INPUT"
    OUTPUT = "OUTPUT"

    def name(self) -> str:
        return "package_network_directions"

    def displayName(self) -> str:  # noqa: N802 (QGIS API)
        return "Package network: direction and speed fields"

    def group(self) -> str:
        return "SolidarityNode"

    def groupId(self) -> str:  # noqa: N802 (QGIS API)
        return "solidaritynode"

    def shortHelpString(self) -> str:  # noqa: N802 (QGIS API)
        return (
            "Adds direction_walk, direction_car (forward, backward, both, none) and "
            "speed_walk_kmh, speed_car_kmh to the network_edges layer of a SolidarityNode data "
            "package, for Shortest path. A package without the _tf_ columns has the same time "
            "both ways. QGIS has one speed per edge: where the two directions differ, the "
            "forward time is used (ADR 0024)."
        )

    def createInstance(self) -> PackageNetworkDirections:  # noqa: N802 (QGIS API)
        return PackageNetworkDirections()

    def initAlgorithm(self, config: Any = None) -> None:  # noqa: N802 (QGIS API)
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT, "network_edges of a data package", [QgsProcessing.TypeVectorLine]
            )
        )
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, "Edges for QGIS"))

    def processAlgorithm(self, parameters: Any, context: Any, feedback: Any) -> dict[str, Any]:  # noqa: N802
        source = self.parameterAsSource(parameters, self.INPUT, context)
        names = source.fields().names()
        fields = QgsFields(source.fields())
        for mode in MODES:
            fields.append(QgsField(f"direction_{mode}", QMetaType.Type.QString))
            fields.append(QgsField(f"speed_{mode}_kmh", QMetaType.Type.Double))
        sink, dest = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, source.wkbType(), source.sourceCrs()
        )
        total = source.featureCount() or 1
        for i, feature in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            length_km = feature.geometry().length() / 1000  # metres in the package CRS
            values = list(feature.attributes())
            for mode in MODES:
                there = feature[f"travel_time_{mode}_min"]
                back_name = f"travel_time_{mode}_tf_min"
                back = feature[back_name] if back_name in names else there
                direction, speed = direction_and_speed(
                    length_km, _number(there), _number(back)
                )
                values += [direction, speed]
            out = QgsFeature(fields)
            out.setGeometry(feature.geometry())
            out.setAttributes(values)
            sink.addFeature(out, QgsFeatureSink.FastInsert)
            feedback.setProgress(100 * (i + 1) / total)
        return {self.OUTPUT: dest}


def _number(value: Any) -> float | None:
    """A QGIS attribute as a number (NULL and empty give ``None``)."""
    if value is None or value == "" or str(value) == "NULL":
        return None
    return float(value)
