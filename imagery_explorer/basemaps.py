# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — web services.

The same basemaps the web viewer offers, added to the open QGIS project.

Three kinds, because the services differ:

  wmts    LINZ Basemaps raster, requested in NZTM2000Quad so the basemap
          shares the map sheets' projection and QGIS does no reprojection
          to draw it. The web viewer cannot use this tile matrix at all —
          MapLibre reads Web Mercator only — so QGIS gets the better one.
  vector  LINZ topographic vector tiles with the published topolite style.
  xyz     mapspast.org.nz historic raster tiles, EPSG:3857.

Every URL here was read from the live service rather than taken from
documentation: the LINZ tile templates come from the style JSON the viewer
loads, and the mapspast base is the one it serves tiles from.

Layers go into a group pinned to the BOTTOM of the layer tree. A basemap is
context under the sheets, and a sheet loaded afterwards would otherwise be
drawn beneath whatever was added last.
"""

from urllib.parse import quote

from qgis.core import (
    QgsProject, QgsRasterLayer, QgsMessageLog, Qgis,
)

try:                                    # QGIS 3.14+
    from qgis.core import QgsVectorTileLayer
except ImportError:                     # pragma: no cover
    QgsVectorTileLayer = None

_LOG_TAG = 'mutant.kiwi Topographic and Aerial Imagery Explorer'

GROUP_NAME = 'Basemaps'

LINZ_WMTS_CAPABILITIES = (
    'https://basemaps.linz.govt.nz/v1/tiles/{layer}/NZTM2000Quad/'
    'WMTSCapabilities.xml?api={key}'
)
LINZ_VECTOR_TILES = (
    'https://basemaps.linz.govt.nz/v1/tiles/topographic-v2/WebMercatorQuad/'
    '{{z}}/{{x}}/{{y}}.pbf?api={key}'
)
LINZ_TOPOLITE_STYLE = (
    'https://basemaps.linz.govt.nz/v1/styles/topolite-v2.json?api={key}'
)
MAPSPAST_BASE = (
    'https://object-storage.nz-por-1.catalystcloud.io/v1/'
    'AUTH_b1d1ad52024f4f1b909bfea0e41fbff8/mapspast/3857'
)

# (section, label, kind, layer/key, image format or None)
# Order and labels follow the web viewer's basemap list.
BASEMAPS = [
    ('Current',  'NZ Topo Gridless',          'wmts',   'topo-raster', 'image/webp'),
    ('Current',  'NZ Topo Lite',              'vector', 'topographic-v2', None),
    ('Current',  'NZ Aerial Imagery',         'wmts',   'aerial',      'image/webp'),
    ('Current',  'LINZ Hillshade',            'wmts',   'hillshade-igor', 'image/png'),
    ('Historic — mapspast.org.nz', 'NZMS 260 (1999)',          'xyz', 'nzms260-1999', None),
    ('Historic — mapspast.org.nz', 'NZMS 260 / NZMS 1 (1989)', 'xyz', 'nzms260-1989', None),
    ('Historic — mapspast.org.nz', 'NZMS 1 (1979)',            'xyz', 'nzms1-1979',   None),
    ('Historic — mapspast.org.nz', 'NZMS 1 (1969)',            'xyz', 'nzms1-1969',   None),
    ('Historic — mapspast.org.nz', 'NZMS 1 (1959)',            'xyz', 'nzms1-1959',   None),
]


def sections():
    """Basemaps grouped in menu order, as [(section, [entry, ...]), ...]."""
    out = []
    for entry in BASEMAPS:
        if not out or out[-1][0] != entry[0]:
            out.append((entry[0], []))
        out[-1][1].append(entry)
    return out


def wmts_uri(layer: str, key: str, fmt: str = 'image/webp') -> str:
    """QGIS WMTS provider URI for a LINZ Basemaps layer in NZTM2000Quad."""
    url = LINZ_WMTS_CAPABILITIES.format(layer=layer, key=key)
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


def xyz_uri(tile_url: str, zmin: int = 1, zmax: int = 15) -> str:
    """QGIS XYZ raster provider URI. The {z}/{x}/{y} braces survive quoting."""
    return (
        f'type=xyz&url={quote(tile_url, safe="")}'
        f'&zmin={zmin}&zmax={zmax}'
    )


def vector_tile_uri(key: str, zmin: int = 0, zmax: int = 15) -> str:
    """QGIS vector-tile provider URI, with the published style."""
    tiles = LINZ_VECTOR_TILES.format(key=key)
    style = LINZ_TOPOLITE_STYLE.format(key=key)
    return (
        f'type=xyz&url={quote(tiles, safe="")}'
        f'&zmin={zmin}&zmax={zmax}'
        f'&styleUrl={quote(style, safe="")}'
    )


def _basemap_group(project: QgsProject):
    """The basemap group, created pinned to the bottom of the layer tree."""
    root = project.layerTreeRoot()
    group = root.findGroup(GROUP_NAME)
    if group is None:
        group = root.insertGroup(-1, GROUP_NAME)   # -1 == last == drawn under
    return group


def _build_layer(label: str, kind: str, name: str, fmt, key: str):
    if kind == 'wmts':
        return QgsRasterLayer(wmts_uri(name, key, fmt), label, 'wms')
    if kind == 'xyz':
        return QgsRasterLayer(
            xyz_uri(f'{MAPSPAST_BASE}/{name}/{{z}}/{{x}}/{{y}}.png'),
            label, 'wms')
    if kind == 'vector':
        if QgsVectorTileLayer is None:
            return None
        return QgsVectorTileLayer(vector_tile_uri(key), label)
    return None


def add_basemap(label: str, kind: str, name: str, fmt, api_key: str,
                iface=None) -> bool:
    """Add one basemap to the open project.

    Returns True if it was added or was already present. A layer that cannot
    be built is reported rather than added, because an invalid layer in the
    tree looks like a broken basemap rather than a configuration problem.
    """
    project = QgsProject.instance()

    # Already there? Make it visible again rather than stacking duplicates.
    for existing in project.mapLayers().values():
        if existing.name() == label:
            node = project.layerTreeRoot().findLayer(existing.id())
            if node is not None:
                node.setItemVisibilityChecked(True)
            QgsMessageLog.logMessage(f'{label} is already in the project',
                                     _LOG_TAG, Qgis.MessageLevel.Info)
            return True

    layer = _build_layer(label, kind, name, fmt, api_key)
    if layer is None or not layer.isValid():
        if kind == 'vector' and QgsVectorTileLayer is None:
            msg = f'{label} needs QGIS 3.14 or newer (vector tiles).'
        elif kind == 'wmts':
            msg = (f'Could not load {label}. Check the LINZ Basemaps API key '
                   f'in Settings and that basemaps.linz.govt.nz is reachable.')
        else:
            msg = f'Could not load {label}. Check this machine is online.'
        detail = ''
        try:
            detail = ' Provider error: ' + (layer.error().summary() or 'none')
        except Exception:
            pass
        QgsMessageLog.logMessage(msg + detail, _LOG_TAG,
                                 Qgis.MessageLevel.Warning)
        if iface is not None:
            iface.messageBar().pushWarning(_LOG_TAG, msg)
        return False

    # addMapLayer(layer, False) keeps it out of the tree root so it can be
    # placed in the group instead of appearing twice.
    project.addMapLayer(layer, False)
    _basemap_group(project).addLayer(layer)
    QgsMessageLog.logMessage(f'Added basemap {label} ({kind}:{name})',
                             _LOG_TAG, Qgis.MessageLevel.Info)
    return True
