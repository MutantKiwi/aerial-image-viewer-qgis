# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic & Aerial Imagery Explorer — LINZ Basemaps layers.

Adds LINZ Basemaps as WMTS raster layers to the open project, in NZTM2000Quad
so they share the sheets' projection and QGIS does no reprojection to draw
them.

They go into a group pinned to the BOTTOM of the layer tree. A basemap is
context under the map sheets, and a sheet loaded afterwards would otherwise
be drawn beneath whatever was added last.

The WMTS URI format follows the one already in service in the NZTopo50
Downloader plugin, which is known to work against this endpoint.
"""

from urllib.parse import quote

from qgis.core import (
    QgsProject, QgsRasterLayer, QgsMessageLog, Qgis,
)

_LOG_TAG = 'mutant.kiwi Topographic & Aerial Imagery Explorer'

GROUP_NAME = 'LINZ Basemaps'

CAPABILITIES = (
    'https://basemaps.linz.govt.nz/v1/tiles/{layer}/NZTM2000Quad/'
    'WMTSCapabilities.xml?api={key}'
)

# (menu label, LINZ Basemaps layer name, image format)
# Every layer name here is one imagery.mutant.kiwi serves tiles from, so they
# are known-good rather than guessed from the documentation.
BASEMAPS = [
    ('LINZ Topographic',    'topo-raster',    'image/png'),
    ('LINZ Aerial Imagery', 'aerial',         'image/png'),
    ('LINZ Hillshade',      'hillshade-igor', 'image/png'),
]


def wmts_uri(layer: str, key: str, fmt: str = 'image/png') -> str:
    """QGIS WMTS provider URI for a LINZ Basemaps layer in NZTM2000Quad."""
    url = CAPABILITIES.format(layer=layer, key=key)
    parts = [
        ('crs',            'EPSG:2193'),
        ('dpiMode',        '7'),
        ('featureCount',   '10'),
        ('format',         fmt),
        ('layers',         layer),
        ('styles',         'default'),
        ('tileMatrixSet',  'NZTM2000Quad'),
        ('tilePixelRatio', '0'),
        ('url',            url),
    ]
    return '&'.join(f'{k}={quote(v, safe="")}' for k, v in parts)


def _basemap_group(project: QgsProject):
    """The basemap group, created pinned to the bottom of the layer tree."""
    root = project.layerTreeRoot()
    group = root.findGroup(GROUP_NAME)
    if group is None:
        group = root.insertGroup(-1, GROUP_NAME)   # -1 == last == drawn under
    return group


def add_basemap(label: str, layer_name: str, api_key: str,
                fmt: str = 'image/png', iface=None) -> bool:
    """Add one LINZ Basemaps layer to the open project.

    Returns True if the layer was added or was already present. A WMTS layer
    that cannot be built is reported rather than added, because an invalid
    raster layer in the tree looks like a broken basemap rather than a
    configuration problem.
    """
    project = QgsProject.instance()

    # Already there? Make it visible again rather than stacking duplicates.
    for existing in project.mapLayers().values():
        if existing.name() == label:
            node = project.layerTreeRoot().findLayer(existing.id())
            if node is not None:
                node.setItemVisibilityChecked(True)
            QgsMessageLog.logMessage(
                f'{label} is already in the project', _LOG_TAG,
                Qgis.MessageLevel.Info)
            return True

    uri = wmts_uri(layer_name, api_key, fmt)
    layer = QgsRasterLayer(uri, label, 'wms')
    if not layer.isValid():
        msg = (f'Could not load {label}. Check the LINZ Basemaps API key in '
               f'Settings, and that this machine can reach '
               f'basemaps.linz.govt.nz.')
        QgsMessageLog.logMessage(
            msg + ' Provider error: ' + (layer.error().summary() or 'none'),
            _LOG_TAG, Qgis.MessageLevel.Warning)
        if iface is not None:
            iface.messageBar().pushWarning(_LOG_TAG, msg)
        return False

    # addMapLayer(layer, False) keeps it out of the tree root so it can be
    # placed in the group instead of being added twice.
    project.addMapLayer(layer, False)
    _basemap_group(project).addLayer(layer)
    QgsMessageLog.logMessage(f'Added basemap {label} ({layer_name})',
                             _LOG_TAG, Qgis.MessageLevel.Info)
    return True
