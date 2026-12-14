# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Dock panel widget.

Results grouped by region, sorted newest first.
Single-click: show tile footprint rubber band.
Right-click:  context menu → Load on Map / Download COG.
"""

import re
from collections import defaultdict
from typing import Optional

from qgis.PyQt.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QProgressBar,
    QToolButton, QAbstractItemView, QSizePolicy, QMenu, QAction,
    QApplication, QComboBox,
)
from qgis.PyQt.QtCore import Qt, pyqtSlot, QPoint, QUrl
from qgis.PyQt.QtGui import QColor, QFont, QBrush, QDesktopServices

from qgis.core import (
    QgsPointXY,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
    QgsGeometry,
    QgsWkbTypes,
    QgsMessageLog,
    Qgis,
    QgsApplication,
)
from qgis.gui import QgsRubberBand

from .query_thread import QueryThread
from .cog_loader import load_cog
from .fgb_query import DATASETS, DEFAULT_DATASET, natural_key
from .settings import Settings


_LOG_TAG = 'mutant.kiwi Topographic and Aerial Imagery Explorer'


class ImageryPanel(QDockWidget):
    """Dockable results panel for the mutant.kiwi Topographic and Aerial Imagery Explorer."""

    NZTM = QgsCoordinateReferenceSystem('EPSG:2193')

    def __init__(self, iface):
        super().__init__('mutant.kiwi Topographic and Aerial Imagery Explorer')
        self.iface   = iface
        self.canvas  = iface.mapCanvas()
        self._thread: Optional[QueryThread] = None
        self._rubber: Optional[QgsRubberBand] = None
        self._results = []
        self._settings = Settings()
        self._build_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        root.setObjectName('ImageryPanelRoot')
        layout = QVBoxLayout(root)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # ── Dataset selector ──────────────────────────────────────────────────
        # Each dataset is a separate FlatGeobuf index sharing one schema, so
        # the choice only changes which one a map click searches.
        ds_row = QHBoxLayout()
        ds_row.setContentsMargins(0, 0, 0, 0)
        ds_row.addWidget(QLabel('Dataset:'))
        self._cmb_dataset = QComboBox()
        for key, meta in DATASETS.items():
            self._cmb_dataset.addItem(meta['label'], key)
        current = self._settings.dataset
        idx = self._cmb_dataset.findData(current)
        self._cmb_dataset.setCurrentIndex(idx if idx >= 0 else 0)
        self._cmb_dataset.setToolTip(
            'Which archive a map click searches.\n'
            'Aerial Imagery — LINZ orthophotography and near-infrared.\n'
            'Topographic Maps — historic NZMS map sheets.'
        )
        self._cmb_dataset.currentIndexChanged.connect(self._on_dataset_changed)
        ds_row.addWidget(self._cmb_dataset, 1)
        layout.addLayout(ds_row)

        # ── Header row ────────────────────────────────────────────────────────
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)

        self._lbl_count = QLabel('Click the map to find imagery')
        self._lbl_count.setObjectName('countLabel')

        self._btn_clear = QToolButton()
        self._btn_clear.setText('Clear')
        self._btn_clear.setToolTip('Clear results and footprint highlight')
        self._btn_clear.setAutoRaise(True)
        self._btn_clear.clicked.connect(self._clear_results)

        hdr.addWidget(self._lbl_count)
        hdr.addStretch()
        hdr.addWidget(self._btn_clear)
        layout.addLayout(hdr)

        # ── Coordinate label ──────────────────────────────────────────────────
        self._lbl_coords = QLabel('')
        self._lbl_coords.setObjectName('coordsLabel')
        layout.addWidget(self._lbl_coords)

        # ── Progress bar (indeterminate while querying) ────────────────────────
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setFixedHeight(3)
        self._progress.setTextVisible(False)
        self._progress.hide()
        layout.addWidget(self._progress)

        # ── COG loading progress (determinate, shown when streaming) ──────────
        self._cog_progress = QProgressBar()
        self._cog_progress.setRange(0, 100)
        self._cog_progress.setFixedHeight(16)
        self._cog_progress.setTextVisible(True)
        self._cog_progress.setFormat('Loading COG… %p%')
        self._cog_progress.hide()
        layout.addWidget(self._cog_progress)

        # ── Results list ──────────────────────────────────────────────────────
        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.itemClicked.connect(self._on_single_click)
        self._list.customContextMenuRequested.connect(self._on_right_click)
        layout.addWidget(self._list)

        # ── Status label ──────────────────────────────────────────────────────
        self._lbl_status = QLabel('')
        self._lbl_status.setWordWrap(True)
        self._lbl_status.setObjectName('statusLabel')
        layout.addWidget(self._lbl_status)

        self.setWidget(root)
        self.setMinimumWidth(280)

    # ── Dataset ───────────────────────────────────────────────────────────────

    def _current_dataset(self) -> str:
        key = self._cmb_dataset.currentData()
        return key if key in DATASETS else DEFAULT_DATASET

    def _on_dataset_changed(self):
        """Remember the choice and clear results, which belong to the old one."""
        key = self._current_dataset()
        self._settings.dataset = key
        self._clear_results()
        self._lbl_count.setText(
            'Click the map to find ' + DATASETS[key]['noun']
        )

    # ── Map click entry point ─────────────────────────────────────────────────

    @pyqtSlot(QgsPointXY)
    def on_map_click(self, nztm_point: QgsPointXY):
        """Triggered by ImageryClickTool when the user clicks the canvas."""
        self._clear_rubber()

        coords_text = f'NZTM  E {int(nztm_point.x())}  N {int(nztm_point.y())}'
        self._lbl_coords.setText(coords_text)

        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()

        self._list.clear()
        self._lbl_count.setText('Querying…')
        self._lbl_status.setText('')
        self._cog_progress.hide()
        self._progress.show()

        settings = Settings()
        self._thread = QueryThread(
            nztm_point.x(), nztm_point.y(),
            max_results=settings.max_results,
            dataset=self._current_dataset(),
        )
        self._thread.finished.connect(self._on_results)
        self._thread.error.connect(self._on_error)
        self._thread.start()

    # ── Query callbacks ───────────────────────────────────────────────────────

    @pyqtSlot(list)
    def _on_results(self, features: list):
        self._progress.hide()
        self._results = features
        count = len(features)
        if count == 0:
            noun = DATASETS[self._current_dataset()]['noun']
            self._lbl_count.setText('No results')
            self._lbl_status.setText(f'No {noun} found at this location.')
            return
        self._lbl_count.setText(f'{count} sheet{"s" if count != 1 else ""} found')
        self._lbl_status.setText('Right-click a result to load or download.')
        self._populate_list(features)

    @pyqtSlot(str)
    def _on_error(self, message: str):
        self._progress.hide()
        self._lbl_count.setText('Query failed')
        self._lbl_status.setText(message)
        QgsMessageLog.logMessage(
            f'Query error: {message}', _LOG_TAG, Qgis.MessageLevel.Critical
        )

    # ── List population ───────────────────────────────────────────────────────

    def _populate_list(self, features: list):
        self._list.clear()

        groups = defaultdict(list)
        labels = {}
        for feat in features:
            region = (feat.get('region') or 'new-zealand').lower().strip()
            title  = (feat.get('title') or '').lower()
            is_sat = region == 'new-zealand' and 'satellite' in title
            key    = '__sat__' if is_sat else region
            groups[key].append(feat)
            if feat.get('series_title'):
                # A map series names itself, including its scale, which is
                # more use as a heading than the series index alone.
                labels[key] = str(feat['series_title']).upper()

        def _sort_key(k):
            # Satellite last; otherwise numerically, because the series are
            # numbered and plain text order puts NZMS 159 ahead of NZMS 18.
            return ([(2, 0, '')], ) if k == '__sat__' else (natural_key(k), )

        for key in sorted(groups, key=_sort_key):
            group_items = groups[key]
            label = (
                'NEW ZEALAND SATELLITE IMAGERY'
                if key == '__sat__'
                else labels.get(key, key.replace('-', ' ').upper() + ' AERIAL IMAGERY')
            )

            # Group header (not selectable, styled like a QGIS section header)
            hdr = QListWidgetItem(label)
            hdr.setFlags(Qt.ItemFlag.NoItemFlags)
            f = QFont()
            f.setBold(True)
            f.setPointSize(8)
            hdr.setFont(f)
            # Use palette role so it respects QGIS theme (light or dark)
            palette = self._list.palette()
            hdr.setForeground(palette.toolTipText())
            hdr.setBackground(palette.toolTipBase())
            self._list.addItem(hdr)

            for feat in group_items:
                title_str = feat.get('title') or feat.get('title_unicode') or 'Unknown'
                year      = feat.get('year') or ''
                asset_id  = feat.get('asset_id') or ''
                is_nir    = bool(re.search(r'near.?infrared', title_str, re.IGNORECASE))
                url       = feat.get('asset_url_image') or ''

                row = QListWidgetItem(title_str)
                lines = [f'Title:    {title_str}']
                if feat.get('series_title'):
                    lines.append(f'Series:   {feat.get("series_title")}')
                if feat.get('sheet'):
                    sheet_line = str(feat.get('sheet'))
                    if feat.get('sheet_name'):
                        sheet_line += f' {feat.get("sheet_name")}'
                    lines.append(f'Sheet:    {sheet_line}')
                if feat.get('scale'):
                    lines.append(f'Scale:    {feat.get("scale")}')
                lines += [
                    f'Year:     {year}',
                    f'Asset ID: {asset_id}',
                    f'URL:      {url}',
                    '',
                    'Single-click: highlight footprint',
                    'Right-click:  load on map or download',
                ]
                row.setToolTip('\n'.join(lines))
                row.setData(Qt.ItemDataRole.UserRole, feat)

                if is_nir:
                    # Subtle pink tint for NIR — works on light and dark themes
                    row.setForeground(QBrush(QColor('#c0185a')))

                self._list.addItem(row)

    # ── Interaction ───────────────────────────────────────────────────────────

    @pyqtSlot(QListWidgetItem)
    def _on_single_click(self, item: QListWidgetItem):
        """Show tile footprint rubber band on canvas."""
        feat = item.data(Qt.ItemDataRole.UserRole)
        if not feat or not self._settings.show_footprint:
            return
        wkt = feat.get('_wkt')
        if not wkt:
            return

        self._clear_rubber()
        geom = QgsGeometry.fromWkt(wkt)
        if geom.isNull():
            return

        canvas_crs = self.canvas.mapSettings().destinationCrs()
        if canvas_crs != self.NZTM:
            xform = QgsCoordinateTransform(self.NZTM, canvas_crs, QgsProject.instance())
            geom.transform(xform)

        self._rubber = QgsRubberBand(
            self.canvas, QgsWkbTypes.GeometryType.PolygonGeometry
        )
        self._rubber.setColor(QColor('#1a73e8'))
        self._rubber.setFillColor(QColor(26, 115, 232, 30))
        self._rubber.setWidth(2)
        self._rubber.setToGeometry(geom)

    @pyqtSlot(QPoint)
    def _on_right_click(self, pos: QPoint):
        """Show context menu on right-click with Load and Download actions."""
        item = self._list.itemAt(pos)
        if item is None:
            return
        feat = item.data(Qt.ItemDataRole.UserRole)
        if not feat:
            return  # Header row

        title = feat.get('title') or feat.get('title_unicode') or 'Unknown'
        url   = feat.get('asset_url_image') or ''

        menu = QMenu(self)

        # ── Load on Map ───────────────────────────────────────────────────────
        act_load = QAction(
            QgsApplication.getThemeIcon('mActionAddRasterLayer.svg'),
            'Load on Map',
            menu,
        )
        act_load.triggered.connect(lambda: self._load_cog(feat))
        menu.addAction(act_load)

        # ── Load clipped to the neatline ──────────────────────────────────────
        # Only for a sheet whose index entry carries one; aerial imagery has
        # no neatline and nothing to trim.
        if feat.get('neatline_wkt') and feat.get('series_title'):
            act_clip = QAction(
                QgsApplication.getThemeIcon('mActionAddRasterLayer.svg'),
                'Load on Map (margins clipped)',
                menu,
            )
            act_clip.setToolTip(
                'Crop the sheet to its printed neatline, so a run of sheets '
                'butts together with no margins between them.'
            )
            act_clip.triggered.connect(lambda: self._load_cog(feat, clip=True))
            menu.addAction(act_clip)

        # ── Download COG ──────────────────────────────────────────────────────
        if url:
            act_dl = QAction(
                QgsApplication.getThemeIcon('mActionFileSaveAs.svg'),
                'Download COG…',
                menu,
            )
            act_dl.triggered.connect(lambda: self._download_cog(url, title))
            menu.addAction(act_dl)

            menu.addSeparator()

            # ── Copy URL ──────────────────────────────────────────────────────
            act_copy = QAction(
                QgsApplication.getThemeIcon('mActionEditCopy.svg'),
                'Copy COG URL',
                menu,
            )
            act_copy.triggered.connect(lambda: QApplication.clipboard().setText(url))
            menu.addAction(act_copy)

        menu.exec(self._list.viewport().mapToGlobal(pos))

    def _load_cog(self, feat: dict, clip: bool = False):
        """Load COG onto the map with progress feedback."""
        title = feat.get('title', 'imagery')
        self._lbl_status.setText(
            f'Opening {title}…' + (' (clipping margins)' if clip else ''))
        self._cog_progress.setValue(0)
        self._cog_progress.setFormat('Connecting… %p%')
        self._cog_progress.show()
        QApplication.processEvents()

        # Simulate staged progress — GDAL opens header, then renders
        # Real tile streaming progress isn't exposed by QgsRasterLayer,
        # so we show deterministic steps that match the actual operations
        self._cog_progress.setValue(15)
        self._cog_progress.setFormat('Reading COG header… %p%')
        QApplication.processEvents()

        layer = load_cog(feat, self.iface, clip=clip)

        self._cog_progress.setValue(80)
        self._cog_progress.setFormat('Adding to map… %p%')
        QApplication.processEvents()

        if layer:
            # ── Zoom to extent ────────────────────────────────────────────────
            if self._settings.auto_zoom:
                extent = layer.extent()
                if not extent.isEmpty():
                    canvas_crs = self.canvas.mapSettings().destinationCrs()
                    layer_crs  = layer.crs()
                    if layer_crs != canvas_crs:
                        xform  = QgsCoordinateTransform(
                            layer_crs, canvas_crs, QgsProject.instance()
                        )
                        extent = xform.transformBoundingBox(extent)
                    self.canvas.setExtent(extent)
                    self.canvas.refresh()

            self._cog_progress.setValue(100)
            self._cog_progress.setFormat(f'✓ Loaded')
            self._lbl_status.setText(f'Loaded: {layer.name()}')

            # Hide progress bar after a short delay
            from qgis.PyQt.QtCore import QTimer
            QTimer.singleShot(2000, self._cog_progress.hide)
        else:
            self._cog_progress.hide()
            self._lbl_status.setText('Failed to load COG — see QGIS Log Messages.')

    def _download_cog(self, url: str, title: str):
        """Open the COG URL in the system browser / download manager."""
        QDesktopServices.openUrl(QUrl(url))
        self._lbl_status.setText(f'Download started: {title}')

    # ── Cleanup ───────────────────────────────────────────────────────────────

    def _clear_results(self):
        self._list.clear()
        self._results = []
        self._lbl_count.setText('Click the map to find imagery')
        self._lbl_status.setText('')
        self._lbl_coords.setText('')
        self._cog_progress.hide()
        self._clear_rubber()

    def _clear_rubber(self):
        if self._rubber is not None:
            self.canvas.scene().removeItem(self._rubber)
            self._rubber = None

    def closeEvent(self, event):
        self._clear_rubber()
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()
        super().closeEvent(event)
