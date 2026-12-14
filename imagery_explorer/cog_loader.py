# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — COG loader.

Loads a COG via GDAL /vsicurl/ as a QgsRasterLayer.
When group_by_series is enabled, layers are grouped in the layer panel
under a group named after the imagery series.

Performance notes:
- provider.cumulativeCut() is deliberately avoided — it triggers HTTP
  requests to read pixel statistics before the layer renders, causing
  noticeable delay especially for multi-band NIR tiles over ZSTD.
- Instead we use a no-cost data-type range stretch (0–255 for Uint8,
  sensible defaults for other types). Users can recompute statistics
  via Layer Properties → Symbology if finer control is needed.
"""

import re
import os
from typing import Optional

from qgis.core import (
    QgsRasterLayer,
    QgsProject,
    QgsContrastEnhancement,
    QgsRasterBandStats,
    QgsMultiBandColorRenderer,
    QgsSingleBandGrayRenderer,
    QgsMessageLog,
    QgsLayerTreeLayer,
    Qgis,
)

from .settings import Settings
from .neatline import clipped_vrt


_GDAL_ENV = {
    'GDAL_HTTP_USERAGENT':              'QGIS Topographic and Aerial Imagery Explorer/1.1',
    'CPL_VSIL_CURL_CACHE_SIZE':         '134217728',  # 128 MB vsicurl tile cache
    'GDAL_HTTP_MAX_RETRY':              '3',
    'GDAL_HTTP_RETRY_DELAY':            '1',
    'GDAL_DISABLE_READDIR_ON_OPEN':     'EMPTY_DIR',  # Skip .aux.xml probing
    'CPL_VSIL_CURL_ALLOWED_EXTENSIONS': '.tif,.tiff',
    'GDAL_INGESTED_BYTES_AT_OPEN':      '32768',      # Only read 32KB of header on open
}

_LOG_TAG = 'mutant.kiwi Topographic and Aerial Imagery Explorer'


def load_cog(props: dict, iface=None, clip: bool = False) -> Optional[QgsRasterLayer]:
    """
    Load a COG from props['asset_url_image'] into QGIS with minimal
    network overhead. Returns the QgsRasterLayer or None on failure.

    clip=True crops a map sheet to its printed neatline, dropping the
    margins so a run of sheets butts together. Ignored when the index has
    no neatline for the sheet, which is the case for aerial imagery.
    """
    for k, v in _GDAL_ENV.items():
        os.environ.setdefault(k, v)

    url      = (props.get('asset_url_image') or '').strip()
    title    = (props.get('title') or props.get('title_unicode') or 'Imagery').strip()
    asset_id = (props.get('asset_id') or props.get('assest_id') or '').strip()

    if not url:
        _warn('No asset_url_image in feature properties.', iface)
        return None

    legend_name  = f'{title} [{asset_id}]' if asset_id else title
    vsicurl_path = '/vsicurl/' + url

    # Clip to the neatline if asked for and the index knows where it is.
    # A VRT points at the same /vsicurl/ COG, so this still streams; it just
    # starts a few hundred pixels in. Falls back to the whole sheet rather
    # than failing, so a sheet is never silently missing.
    if clip and props.get('neatline_wkt'):
        vrt = clipped_vrt(url, props.get('neatline_wkt'), asset_id)
        if vrt:
            vsicurl_path = vrt
            legend_name += ' ✂'

    layer = QgsRasterLayer(vsicurl_path, legend_name, 'gdal')

    if not layer.isValid():
        _warn(
            f'Could not load COG — GDAL could not open:\n{url}\n'
            'Check Log Messages → General for GDAL errors.',
            iface,
        )
        return None

    n_bands = layer.bandCount()
    is_nir  = bool(re.search(r'near.?infrared', title, re.IGNORECASE))

    if is_nir and n_bands >= 4:
        _apply_cir_renderer(layer)
        QgsMessageLog.logMessage(
            f'NIR COG (CIR): {legend_name} — {n_bands} bands',
            _LOG_TAG, Qgis.MessageLevel.Info,
        )
    elif n_bands >= 3:
        _apply_rgb_renderer(layer)
        QgsMessageLog.logMessage(
            f'COG (RGB): {legend_name} — {n_bands} bands',
            _LOG_TAG, Qgis.MessageLevel.Info,
        )
    else:
        _apply_grayscale_renderer(layer)
        QgsMessageLog.logMessage(
            f'COG (grayscale): {legend_name} — {n_bands} band(s)',
            _LOG_TAG, Qgis.MessageLevel.Info,
        )

    settings = Settings()
    if settings.group_by_series:
        # For aerial imagery the title IS the survey, so it names the group.
        # A map sheet's title is the sheet ("N10 Kaitaia (1977)"), which would
        # put every sheet in a group of its own — the series is the grouping
        # the layer panel wants there.
        group_name = (props.get('series_title') or '').strip() or title
        _add_to_series_group(layer, group_name)
    else:
        QgsProject.instance().addMapLayer(layer)

    return layer


# ── Layer tree grouping ───────────────────────────────────────────────────────

def _add_to_series_group(layer: QgsRasterLayer, series_title: str) -> None:
    """Place layer into a named group, creating it if needed."""
    root  = QgsProject.instance().layerTreeRoot()
    group = root.findGroup(series_title)

    if group is None:
        group = root.insertGroup(0, series_title)
        QgsMessageLog.logMessage(
            f'Created layer group: {series_title}', _LOG_TAG, Qgis.MessageLevel.Info
        )

    # addMapLayer(layer, False) registers with project but skips auto tree insertion
    QgsProject.instance().addMapLayer(layer, False)
    group.insertChildNode(0, QgsLayerTreeLayer(layer))


# ── Renderer helpers ──────────────────────────────────────────────────────────

def _apply_cir_renderer(layer: QgsRasterLayer) -> None:
    """
    CIR false-colour: NIR(4)→Red, Red(1)→Green, Green(2)→Blue.
    Uses zero-cost data-type range stretch — no network reads.
    """
    provider = layer.dataProvider()
    renderer = QgsMultiBandColorRenderer(provider, 4, 1, 2)
    renderer.setRedContrastEnhancement(_make_ce(provider, 4))
    renderer.setGreenContrastEnhancement(_make_ce(provider, 1))
    renderer.setBlueContrastEnhancement(_make_ce(provider, 2))
    layer.setRenderer(renderer)


def _apply_rgb_renderer(layer: QgsRasterLayer) -> None:
    """Standard RGB, zero-cost data-type range stretch."""
    provider = layer.dataProvider()
    renderer = QgsMultiBandColorRenderer(provider, 1, 2, 3)
    renderer.setRedContrastEnhancement(_make_ce(provider, 1))
    renderer.setGreenContrastEnhancement(_make_ce(provider, 2))
    renderer.setBlueContrastEnhancement(_make_ce(provider, 3))
    layer.setRenderer(renderer)


def _apply_grayscale_renderer(layer: QgsRasterLayer) -> None:
    layer.setRenderer(QgsSingleBandGrayRenderer(layer.dataProvider(), 1))


def _make_ce(provider, band: int) -> QgsContrastEnhancement:
    """
    Build a contrast enhancement using the data type's full range.

    This requires zero network requests — the data type is known from
    the COG header which is already fetched during QgsRasterLayer init.

    NZ imagery is uniformly Uint8 (0–255). For any other type we use
    sensible hardcoded ranges. Users can apply statistics-based stretch
    later via Layer Properties → Symbology → Min/Max.
    """
    dtype = provider.dataType(band)
    ce    = QgsContrastEnhancement(dtype)
    ce.setContrastEnhancementAlgorithm(
        QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum
    )

    # Data type ranges — no HTTP reads required
    _RANGES = {
        # Qgis.DataType values
        1:  (0, 255),       # Byte / Uint8
        2:  (0, 255),       # UInt8 (alias)
        3:  (0, 65535),     # UInt16
        4:  (-32768, 32767),# Int16
        5:  (0, 4294967295),# UInt32
        6:  (-2147483648, 2147483647), # Int32
        7:  (0.0, 1.0),     # Float32 — normalised
        8:  (0.0, 1.0),     # Float64
    }
    mn, mx = _RANGES.get(int(dtype), (0, 255))
    ce.setMinimumValue(mn)
    ce.setMaximumValue(mx)
    return ce


# ── Logging ───────────────────────────────────────────────────────────────────

def _warn(msg: str, iface=None) -> None:
    QgsMessageLog.logMessage(msg, _LOG_TAG, Qgis.MessageLevel.Warning)
    if iface:
        iface.messageBar().pushWarning('mutant.kiwi Topographic and Aerial Imagery Explorer', msg)
