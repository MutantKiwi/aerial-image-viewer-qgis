# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Map click tool.
Captures map canvas clicks and emits the point in NZTM2000 (EPSG:2193).
"""

from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtGui import QCursor, QPixmap, QColor
from qgis.PyQt.QtCore import Qt
from qgis.gui import QgsMapTool, QgsVertexMarker
from qgis.core import (
    QgsPointXY,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
)


class ImageryClickTool(QgsMapTool):
    """
    Map tool that:
    - Shows a crosshair cursor
    - On click, reprojects the canvas point to EPSG:2193 (NZTM2000)
    - Emits `clicked(QgsPointXY)` in NZTM2000
    - Places a temporary vertex marker at the click location
    """

    # Emits the clicked point in NZTM2000 coordinates
    clicked = pyqtSignal(QgsPointXY)

    NZTM = QgsCoordinateReferenceSystem('EPSG:2193')

    def __init__(self, canvas):
        super().__init__(canvas)
        self._marker = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def canvasReleaseEvent(self, event):
        """Handle mouse release — reproject and emit click point."""
        canvas_point = self.toMapCoordinates(event.pos())

        # Reproject from canvas CRS to NZTM2000
        canvas_crs = self.canvas().mapSettings().destinationCrs()
        if canvas_crs != self.NZTM:
            transform = QgsCoordinateTransform(canvas_crs, self.NZTM, QgsProject.instance())
            try:
                nztm_point = transform.transform(canvas_point)
            except Exception:
                # Outside valid NZTM extent (e.g. user clicked ocean far from NZ)
                nztm_point = canvas_point
        else:
            nztm_point = canvas_point

        # Place / move a vertex marker at the click location (in canvas CRS)
        self._update_marker(canvas_point)

        self.clicked.emit(nztm_point)

    def deactivate(self):
        """Remove marker when tool is deactivated."""
        self._remove_marker()
        super().deactivate()

    # ── Marker helpers ────────────────────────────────────────────────────────

    def _update_marker(self, point):
        self._remove_marker()
        self._marker = QgsVertexMarker(self.canvas())
        self._marker.setCenter(point)
        self._marker.setColor(QColor('#e8ff47'))
        self._marker.setFillColor(QColor('#e8ff47'))
        self._marker.setIconType(QgsVertexMarker.IconType.ICON_CROSS)
        self._marker.setIconSize(16)
        self._marker.setPenWidth(2)

    def _remove_marker(self):
        if self._marker:
            self.canvas().scene().removeItem(self._marker)
            self._marker = None
