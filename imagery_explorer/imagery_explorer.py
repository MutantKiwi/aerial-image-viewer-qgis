# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Main plugin class.
Handles plugin lifecycle: load, unload, toolbar, dock widget, settings.
"""

import os
from qgis.PyQt.QtWidgets import QAction, QMenu
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtCore import Qt
from qgis.core import QgsApplication

from .imagery_panel import ImageryPanel
from .map_tool import ImageryClickTool
from .settings_dialog import SettingsDialog
from .basemaps import sections as basemap_sections, add_basemap
from .settings import Settings

PLUGIN_NAME = 'mutant.kiwi Topographic and Aerial Imagery Explorer'


def _basemap_tip(kind: str, label: str) -> str:
    if kind == 'wmts':
        return (f'Add {label} as a WMTS layer in NZTM2000Quad, the same '
                f'projection as the map sheets')
    if kind == 'vector':
        return f'Add {label} as a vector tile layer with the LINZ style'
    return f'Add {label} from mapspast.org.nz as an XYZ tile layer'
# The leading ampersand is the menu mnemonic QGIS expects, and the string
# must match exactly between adding and removing or the submenu is orphaned
# on unload. One constant so the two cannot drift apart.
MENU_NAME = '&' + PLUGIN_NAME


class ImageryExplorer:
    """QGIS Plugin — mutant.kiwi Topographic and Aerial Imagery Explorer."""

    def __init__(self, iface):
        self.iface      = iface
        self.canvas     = iface.mapCanvas()
        self.panel      = None
        self.click_tool = None
        self._prev_tool = None
        self._actions   = []
        self._menu      = None
        self.plugin_dir = os.path.dirname(__file__)

    # ── Plugin lifecycle ──────────────────────────────────────────────────────

    def initGui(self):
        """Create all UI elements."""

        # ── Top-level menu ────────────────────────────────────────────────────
        # Its own entry on the menu bar rather than a submenu of Plugins.
        # addMenu appends, and Help is the last menu QGIS installs, so this
        # lands to the right of it.
        menubar = self.iface.mainWindow().menuBar()
        self._menu = QMenu(PLUGIN_NAME, menubar)
        menubar.addMenu(self._menu)

        icon_path = os.path.join(self.plugin_dir, 'icons', 'icon.png')
        icon = (
            QIcon(icon_path) if os.path.exists(icon_path)
            else QgsApplication.getThemeIcon('mActionAddRasterLayer.svg')
        )

        # ── Dock panel ────────────────────────────────────────────────────────
        self.panel = ImageryPanel(self.iface)
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panel)
        self.panel.hide()

        # ── Map click tool ────────────────────────────────────────────────────
        self.click_tool = ImageryClickTool(self.canvas)
        self.click_tool.clicked.connect(self.panel.on_map_click)

        # ── Toggle panel + tool action ────────────────────────────────────────
        act_toggle = QAction(icon, PLUGIN_NAME, self.iface.mainWindow())
        act_toggle.setCheckable(True)
        act_toggle.setShortcut('Ctrl+Shift+I')
        act_toggle.setToolTip(
            PLUGIN_NAME + ' (Ctrl+Shift+I)\n'
            'Click the map to find NZ map sheets and aerial imagery '
            'at any location.'
        )
        act_toggle.toggled.connect(self._on_toggle)
        self.click_tool.setAction(act_toggle)
        self._add_action(act_toggle, toolbar=True, menu=True)

        # ── Add Basemap submenu ───────────────────────────────────────────────
        # Carried over from the NZTopo50 Downloader: LINZ Basemaps as WMTS in
        # NZTM2000Quad, so a basemap shares the sheets' projection.
        self._menu.addSeparator()
        basemap_icon = QgsApplication.getThemeIcon('mActionAddWmsLayer.svg')
        sub = self._menu.addMenu(basemap_icon, 'Add Basemap')
        first_section = True
        for section, entries in basemap_sections():
            if not first_section:
                sub.addSeparator()
            first_section = False
            header = QAction(section, self.iface.mainWindow())
            header.setEnabled(False)          # a label, not a command
            sub.addAction(header)
            for sect, label, kind, name, fmt in entries:
                act = QAction('    ' + label, self.iface.mainWindow())
                act.setToolTip(_basemap_tip(kind, label))
                # Bind the loop variables now; a bare lambda would capture
                # the last iteration for every entry.
                act.triggered.connect(
                    lambda _checked=False, l=label, k=kind, n=name, f=fmt:
                    self._add_basemap(l, k, n, f))
                sub.addAction(act)
                self._actions.append(act)

        # ── Settings action ───────────────────────────────────────────────────
        self._menu.addSeparator()
        settings_icon = QgsApplication.getThemeIcon('mActionOptions.svg')
        act_settings = QAction(settings_icon, 'Settings…', self.iface.mainWindow())
        act_settings.setToolTip('Configure ' + PLUGIN_NAME)
        act_settings.triggered.connect(self._open_settings)
        self._add_action(act_settings, toolbar=False, menu=True)

        # Keep toggle button in sync when panel is closed via its X button
        self.panel.visibilityChanged.connect(act_toggle.setChecked)

    def unload(self):
        """Remove all UI elements."""
        for action in self._actions:
            self.iface.removeToolBarIcon(action)

        # The menu owns its actions, so dropping it from the bar takes the
        # whole entry — including the Add Basemap submenu — with it.
        if self._menu is not None:
            menubar = self.iface.mainWindow().menuBar()
            menubar.removeAction(self._menu.menuAction())
            self._menu.deleteLater()
            self._menu = None

        if self.panel:
            self.iface.removeDockWidget(self.panel)
            self.panel.deleteLater()
            self.panel = None

        if self.canvas.mapTool() is self.click_tool and self._prev_tool:
            self.canvas.setMapTool(self._prev_tool)

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_toggle(self, checked: bool) -> None:
        if checked:
            self.panel.show()
            self.panel.raise_()
            self._prev_tool = self.canvas.mapTool()
            self.canvas.setMapTool(self.click_tool)
        else:
            self.panel.hide()
            if self.canvas.mapTool() is self.click_tool and self._prev_tool:
                self.canvas.setMapTool(self._prev_tool)

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.iface.mainWindow())
        dlg.exec()

    def _add_basemap(self, label: str, kind: str, name: str, fmt) -> None:
        add_basemap(label, kind, name, fmt, Settings().linz_api_key,
                    iface=self.iface)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _add_action(self, action: QAction, toolbar: bool, menu: bool) -> None:
        if toolbar:
            self.iface.addToolBarIcon(action)
        if menu and self._menu is not None:
            # The plugin's own top-level menu, not Plugins ▸ and not Web ▸.
            # Registering under Web was why no menu entry appeared at all
            # while the toolbar button worked.
            self._menu.addAction(action)
        self._actions.append(action)
