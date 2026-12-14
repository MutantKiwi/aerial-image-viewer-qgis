# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Settings dialog.
"""

from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout,
    QSpinBox, QCheckBox, QDialogButtonBox, QGroupBox, QLineEdit,
)

from .settings import Settings


class SettingsDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('mutant.kiwi Topographic and Aerial Imagery Explorer — Settings')
        self.setMinimumWidth(360)
        self._settings = Settings()
        self._build_ui()
        self._load()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # ── Query ─────────────────────────────────────────────────────────────
        grp_query = QGroupBox('Query')
        form = QFormLayout(grp_query)
        self._spin_max = QSpinBox()
        self._spin_max.setRange(1, 200)
        self._spin_max.setSuffix(' results')
        self._spin_max.setToolTip(
            'Maximum imagery sheets returned per map click.'
        )
        form.addRow('Max results per click:', self._spin_max)
        layout.addWidget(grp_query)

        # ── Display ───────────────────────────────────────────────────────────
        grp_display = QGroupBox('Display')
        vbox = QVBoxLayout(grp_display)

        self._chk_zoom = QCheckBox('Zoom to extent when COG is loaded')
        vbox.addWidget(self._chk_zoom)

        self._chk_footprint = QCheckBox('Show tile footprint on single-click')
        vbox.addWidget(self._chk_footprint)

        layout.addWidget(grp_display)

        # ── Layers ────────────────────────────────────────────────────────────
        grp_layers = QGroupBox('Layers')
        vbox2 = QVBoxLayout(grp_layers)

        self._chk_group = QCheckBox('Group loaded sheets by series in layer panel')
        self._chk_group.setToolTip(
            'When enabled, each imagery series gets its own group in the\n'
            'QGIS layer panel (e.g. "Auckland 0.3m Rural Aerial Photos (2023-2025)").\n'
            'Multiple tiles from the same series are added into that group.\n'
            'When disabled, layers are added to the root of the layer panel.'
        )
        vbox2.addWidget(self._chk_group)

        layout.addWidget(grp_layers)

        # ── Basemaps ──────────────────────────────────────────────────────────
        grp_base = QGroupBox('Basemaps')
        form_base = QFormLayout(grp_base)
        self._edit_key = QLineEdit()
        self._edit_key.setToolTip(
            'API key used by the Add Basemap menu.\n'
            'The default is the public key imagery.mutant.kiwi uses.\n'
            'Get your own at https://basemaps.linz.govt.nz'
        )
        form_base.addRow('LINZ Basemaps key:', self._edit_key)
        layout.addWidget(grp_base)

        # ── Buttons ───────────────────────────────────────────────────────────
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load(self):
        s = self._settings
        self._spin_max.setValue(s.max_results)
        self._chk_zoom.setChecked(s.auto_zoom)
        self._chk_footprint.setChecked(s.show_footprint)
        self._chk_group.setChecked(s.group_by_series)
        self._edit_key.setText(s.linz_api_key)

    def _save_and_accept(self):
        s = self._settings
        s.max_results     = self._spin_max.value()
        s.auto_zoom       = self._chk_zoom.isChecked()
        s.show_footprint  = self._chk_footprint.isChecked()
        s.group_by_series = self._chk_group.isChecked()
        s.linz_api_key    = self._edit_key.text()
        self.accept()
