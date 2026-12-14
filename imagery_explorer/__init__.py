# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — QGIS Plugin
Initialisation entry point required by QGIS plugin loader.
"""


def classFactory(iface):
    """Load ImageryExplorer class from imagery_explorer.py."""
    from .imagery_explorer import ImageryExplorer
    return ImageryExplorer(iface)
