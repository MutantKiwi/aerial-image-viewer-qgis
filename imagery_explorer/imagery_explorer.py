# -*- coding: utf-8 -*-
"""
mutant.kiwi Aerial Imagery Explorer — Main plugin class.
Handles plugin lifecycle: load, unload, toolbar, dock widget, settings.
"""

import os
from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtCore import Qt
from qgis.core import QgsApplication

from .imagery_panel import ImageryPanel
from .map_tool import ImageryClickTool
from .settings_dialog import SettingsDialog


class ImageryExplorer:
    """QGIS Plugin — mutant.kiwi Aerial Imagery Explorer."""

    def __init__(self, iface):
        self.iface      = iface
        self.canvas     = iface.mapCanvas()
        self.panel      = None
        self.click_tool = None
        self._prev_tool = None
        self._actions   = []
        self.plugin_dir = os.path.dirname(__file__)

    # ── Plugin lifecycle ──────────────────────────────────────────────────────

    def initGui(self):
        """Create all UI elements."""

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
        act_toggle = QAction(icon, 'mutant.kiwi Aerial Imagery Explorer', self.iface.mainWindow())
        act_toggle.setCheckable(True)
        act_toggle.setShortcut('Ctrl+Shift+I')
        act_toggle.setToolTip(
            'mutant.kiwi Aerial Imagery Explorer (Ctrl+Shift+I)\n'
            'Click the map to find NZ aerial imagery at any location.'
        )
        act_toggle.toggled.connect(self._on_toggle)
        self.click_tool.setAction(act_toggle)
        self._add_action(act_toggle, toolbar=True, menu=True)

        # ── Settings action ───────────────────────────────────────────────────
        settings_icon = QgsApplication.getThemeIcon('mActionOptions.svg')
        act_settings = QAction(settings_icon, 'Settings…', self.iface.mainWindow())
        act_settings.setToolTip('Configure mutant.kiwi Aerial Imagery Explorer')
        act_settings.triggered.connect(self._open_settings)
        self._add_action(act_settings, toolbar=False, menu=True)

        # Keep toggle button in sync when panel is closed via its X button
        self.panel.visibilityChanged.connect(act_toggle.setChecked)

    def unload(self):
        """Remove all UI elements."""
        for action in self._actions:
            self.iface.removeToolBarIcon(action)
            self.iface.removePluginWebMenu('&mutant.kiwi Aerial Imagery Explorer', action)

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

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _add_action(self, action: QAction, toolbar: bool, menu: bool) -> None:
        if toolbar:
            self.iface.addToolBarIcon(action)
        if menu:
            self.iface.addPluginToWebMenu('&mutant.kiwi Aerial Imagery Explorer', action)
        self._actions.append(action)
