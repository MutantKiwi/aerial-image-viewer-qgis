# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — FlatGeobuf spatial query.

Queries all_imagery.fgb via GDAL /vsicurl/ HTTP Range requests.
The FGB uses a Hilbert R-tree spatial index so only tiles intersecting
the bounding box are fetched over the network.

Coordinate system: EPSG:2193 (NZTM2000) throughout.
Python 3.9+ compatible.

IMPORTANT: The OGR dataset (ds) must be kept alive for the entire duration
of layer iteration. Setting ds = None releases the underlying C++ object
and invalidates the layer reference — a common GDAL Python SWIG pitfall.
"""

import os
import re
from typing import List, Dict

from qgis.core import QgsMessageLog, Qgis


# ── Datasets ─────────────────────────────────────────────────────────────────
# Each is a FlatGeobuf index in EPSG:2193 sharing one schema, so the same
# query serves all of them; only the URL differs.
#
#   imagery    LINZ aerial and near-infrared orthophotography
#   topo       5,849 historic NZMS topographic and cadastral map sheets
#              across 58 series, scanned and served as COGs from Source.coop
DATASETS = {
    'imagery': {
        'label': 'Aerial Imagery',
        'url':   'https://imagery.mutant.kiwi/all_imagery.fgb',
        'noun':  'imagery',
    },
    'topo': {
        'label': 'Topographic Maps',
        'url':   'https://imagery.mutant.kiwi/all_topographic.fgb',
        'noun':  'topographic maps',
    },
}
DEFAULT_DATASET = 'imagery'

# Retained for callers that predate the dataset selector.
MASTER_FGB_URL = DATASETS[DEFAULT_DATASET]['url']
VSICURL_URL    = '/vsicurl/' + MASTER_FGB_URL
CLICK_PAD_M    = 100   # Bounding box padding in NZTM metres
_LOG_TAG       = 'mutant.kiwi Topographic and Aerial Imagery Explorer'


def dataset_url(dataset: str) -> str:
    """FGB URL for a dataset key, falling back to the default."""
    return DATASETS.get(dataset, DATASETS[DEFAULT_DATASET])['url']


def query_imagery(
    nztm_x: float,
    nztm_y: float,
    max_results: int = 50,
    dataset: str = DEFAULT_DATASET,
) -> List[Dict]:
    """
    Spatial query: find all imagery sheets containing (nztm_x, nztm_y).

    1. Opens the FGB via GDAL /vsicurl/ (HTTP Range requests)
    2. Applies a bounding box spatial filter using the Hilbert R-tree index
    3. Tests each bbox hit for point-in-polygon containment
    4. Returns feature property dicts sorted newest-first by year

    Args:
        nztm_x:      Easting (NZTM2000 metres)
        nztm_y:      Northing (NZTM2000 metres)
        max_results: Maximum results to return

    Raises:
        RuntimeError: if GDAL cannot open the FGB
    """
    try:
        from osgeo import ogr
    except ImportError:
        raise RuntimeError(
            'GDAL/OGR Python bindings not available. '
            'GDAL is bundled with standard QGIS — check OSGeo4W/QGIS GDAL is on PATH.'
        )

    _configure_gdal_http()

    fgb_url  = dataset_url(dataset)
    vsicurl  = '/vsicurl/' + fgb_url

    QgsMessageLog.logMessage(
        f'Opening FGB: {vsicurl}', _LOG_TAG, Qgis.MessageLevel.Info
    )

    # ── Open dataset — keep ds alive for the entire function ─────────────────
    # Do NOT set ds = None until all feature reading is complete.
    # The layer object is a borrowed reference into ds; releasing ds
    # invalidates it immediately (GDAL SWIG object lifetime rule).
    ds = ogr.Open(vsicurl)
    if ds is None:
        raise RuntimeError(
            f'Could not open FGB at {fgb_url}\n'
            'Check your internet connection and that imagery.mutant.kiwi is reachable.\n'
            'Also check QGIS Log Messages → General for GDAL network errors.'
        )

    layer = ds.GetLayer(0)
    if layer is None:
        ds = None
        raise RuntimeError('FGB has no layers.')

    QgsMessageLog.logMessage(
        f'FGB opened OK — applying spatial filter at '
        f'E {int(nztm_x)} N {int(nztm_y)} (±{CLICK_PAD_M}m)',
        _LOG_TAG, Qgis.MessageLevel.Info,
    )

    # ── Spatial bbox filter — GDAL uses R-tree for efficient HTTP fetching ────
    pad = CLICK_PAD_M
    layer.SetSpatialFilterRect(
        nztm_x - pad, nztm_y - pad,
        nztm_x + pad, nztm_y + pad,
    )

    # ── Build OGR point geometry for point-in-polygon test ────────────────────
    click_pt = ogr.Geometry(ogr.wkbPoint)
    click_pt.AddPoint_2D(nztm_x, nztm_y)

    # ── Iterate features — ds must remain alive throughout ────────────────────
    features = []
    bbox_hits = 0

    for feature in layer:
        bbox_hits += 1
        geom = feature.GetGeometryRef()
        if geom is None:
            continue
        if not geom.Contains(click_pt):
            continue

        props = _feature_to_dict(feature)
        # For a map sheet the index geometry IS the neatline — the printed
        # border the map proper ends at, not the extent of the scan. Carried
        # through so a sheet can be loaded with its margins clipped off
        # without going back to the index for it.
        try:
            props['neatline_wkt'] = geom.ExportToWkt()
        except Exception:
            pass
        features.append(props)

        if len(features) >= max_results:
            QgsMessageLog.logMessage(
                f'Result cap reached ({max_results})',
                _LOG_TAG, Qgis.MessageLevel.Warning,
            )
            break

    # ── Safe to release dataset now that iteration is complete ────────────────
    ds = None

    QgsMessageLog.logMessage(
        f'Query complete: {bbox_hits} bbox hits, '
        f'{len(features)} matched at E {int(nztm_x)} N {int(nztm_y)}',
        _LOG_TAG, Qgis.MessageLevel.Info,
    )

    return sort_features(features)


def sort_features(features: List[Dict]) -> List[Dict]:
    """Order results for display.

    Map sheets go by series, then sheet, then newest printing first. Both the
    series index and the sheet index are numbered, so they sort on their
    digits — plain text order files NZMS 159 ahead of NZMS 18, and sheet N10
    ahead of N2. Aerial imagery has neither, and stays newest-first.
    """
    if any(f.get('series_title') for f in features):
        features.sort(key=lambda f: (
            natural_key(f.get('region') or ''),
            natural_key(f.get('sheet') or ''),
            -int(_year_sort_key(f.get('year', ''))),
        ))
    else:
        features.sort(key=lambda f: _year_sort_key(f.get('year', '')), reverse=True)
    return features


def natural_key(value: str):
    """Sort key where digit runs compare as numbers.

    NZMS 2 before NZMS 18, sheet N2 before N10, and a suffixed series after
    its bare number (159 then 159A). Returns a list of (is_number, number,
    text) tuples so the comparison never mixes int and str.
    """
    parts = re.findall(r'\d+|\D+', str(value or '').lower())
    key = []
    for p in parts:
        if p.isdigit():
            key.append((1, int(p), ''))
        else:
            key.append((0, 0, p))
    return key


# ── Helpers ───────────────────────────────────────────────────────────────────

def _configure_gdal_http() -> None:
    """Set GDAL HTTP env vars for caching and retry. Uses setdefault so
    existing user-set env vars are not overridden."""
    defaults = {
        'GDAL_HTTP_USERAGENT':          'QGIS Topographic and Aerial Imagery Explorer/1.1',
        'CPL_VSIL_CURL_CACHE_SIZE':     '67108864',  # 64 MB vsicurl cache
        'GDAL_HTTP_MAX_RETRY':          '3',
        'GDAL_HTTP_RETRY_DELAY':        '1',
        'GDAL_DISABLE_READDIR_ON_OPEN': 'EMPTY_DIR',
        'CPL_VSIL_CURL_ALLOWED_EXTENSIONS': '.fgb,.tif,.tiff',
    }
    for k, v in defaults.items():
        os.environ.setdefault(k, v)


def _feature_to_dict(feature) -> Dict:
    """Convert an OGR feature to a plain Python dict.
    Clones all field values before the feature object is invalidated
    by the next iteration step."""
    props: Dict = {}
    defn = feature.GetDefnRef()
    for i in range(defn.GetFieldCount()):
        name       = defn.GetFieldDefn(i).GetName()
        props[name] = feature.GetField(i)

    # Normalise source-data typo ('assest_id' → 'asset_id')
    if 'assest_id' in props and 'asset_id' not in props:
        props['asset_id'] = props.pop('assest_id')

    # Store WKT for footprint rubber band — must be cloned before iteration
    geom = feature.GetGeometryRef()
    if geom is not None:
        props['_wkt'] = geom.ExportToWkt()

    return props


def _year_sort_key(year_str: str) -> str:
    """Extract leading 4-digit year for sort. Returns '0000' if none found."""
    m = re.search(r'\d{4}', str(year_str or ''))
    return m.group(0) if m else '0000'
