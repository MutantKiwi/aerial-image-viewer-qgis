# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — clip a sheet to its
neatline.

A scanned map sheet is the whole sheet: legend, title block, adjoining-sheet
diagram and all. Butt two together and the margins sit between the two map
faces.

The neatline is already in the index — for a map series the STAC geometry IS
the neatline rather than the extent of the scan — so clipping needs no new
data and no new service.

The useful property is that a neatline follows grid lines, so in the sheet's
OWN grid it is an axis-aligned rectangle. Clipping is therefore not a polygon
operation but a rectangular pixel window, which GDAL expresses as a VRT: a
few hundred bytes of XML pointing at the same /vsicurl/ COG with a source
window set. QGIS streams it exactly as before — no download, no warp, no
processing algorithm — and the sheet simply has no margins.

The window maths is kept out of the GDAL call so it can be tested on its own.
"""

import os
import tempfile

from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject,
    QgsGeometry, QgsMessageLog, Qgis,
)

_LOG_TAG = 'mutant.kiwi Topographic and Aerial Imagery Explorer'

# Pad the window by a pixel so rounding never shaves the printed neatline
# itself off the edge of the map face.
EDGE_PAD_PX = 1


def pixel_window(gt, raster_w, raster_h, bounds):
    """Pixel window covering `bounds` in the raster's own coordinates.

    gt     — GDAL geotransform (origin_x, px_w, row_rot, origin_y, col_rot, px_h)
    bounds — (min_x, min_y, max_x, max_y) in the raster's CRS
    Returns (xoff, yoff, xsize, ysize) clamped inside the raster, or None if
    the two do not overlap.

    Only north-up rasters are handled; a rotated geotransform would need a
    warp rather than a window, and these scans are all north-up in their own
    grid. px_h is negative for a north-up raster, which is why the y terms
    look inverted.
    """
    origin_x, px_w, row_rot, origin_y, col_rot, px_h = gt
    if row_rot or col_rot:
        return None
    if not px_w or not px_h:
        return None

    min_x, min_y, max_x, max_y = bounds
    xs = sorted(((min_x - origin_x) / px_w, (max_x - origin_x) / px_w))
    ys = sorted(((min_y - origin_y) / px_h, (max_y - origin_y) / px_h))

    x0 = int(round(xs[0])) - EDGE_PAD_PX
    y0 = int(round(ys[0])) - EDGE_PAD_PX
    x1 = int(round(xs[1])) + EDGE_PAD_PX
    y1 = int(round(ys[1])) + EDGE_PAD_PX

    x0 = max(0, min(x0, raster_w))
    y0 = max(0, min(y0, raster_h))
    x1 = max(0, min(x1, raster_w))
    y1 = max(0, min(y1, raster_h))

    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


def _bounds_in_raster_crs(wkt, raster_crs):
    """Neatline bounds, converted from the index's NZTM into the COG's grid.

    Every vertex is converted and then bounded, not the other way round: the
    old grids sit slightly rotated against NZTM, so the NZTM envelope of a
    neatline is larger than the neatline, and clipping to it would leave a
    sliver of margin on every side.
    """
    geom = QgsGeometry.fromWkt(wkt)
    if geom is None or geom.isEmpty():
        return None
    src = QgsCoordinateReferenceSystem('EPSG:2193')      # the index's CRS
    if raster_crs.isValid() and raster_crs != src:
        tr = QgsCoordinateTransform(src, raster_crs, QgsProject.instance())
        if geom.transform(tr) != 0:
            return None
    box = geom.boundingBox()
    return (box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum())


def clipped_vrt(cog_url: str, neatline_wkt: str, asset_id: str = '') -> str:
    """Write a VRT of `cog_url` cropped to its neatline; return its path.

    Returns '' when the sheet cannot be clipped — no neatline, a rotated
    raster, or no overlap — so the caller can fall back to loading it whole
    rather than showing nothing.
    """
    if not neatline_wkt:
        return ''
    try:
        from osgeo import gdal
    except ImportError:                                   # pragma: no cover
        QgsMessageLog.logMessage('GDAL Python bindings unavailable; loading '
                                 'the full sheet', _LOG_TAG,
                                 Qgis.MessageLevel.Warning)
        return ''

    vsi = cog_url if cog_url.startswith('/vsicurl/') else '/vsicurl/' + cog_url
    gdal.UseExceptions()
    try:
        ds = gdal.Open(vsi)
    except Exception as e:
        QgsMessageLog.logMessage(f'Could not open {vsi} to clip it: {e}',
                                 _LOG_TAG, Qgis.MessageLevel.Warning)
        return ''
    if ds is None:
        return ''

    try:
        raster_crs = QgsCoordinateReferenceSystem.fromWkt(ds.GetProjection())
        bounds = _bounds_in_raster_crs(neatline_wkt, raster_crs)
        if bounds is None:
            return ''
        win = pixel_window(ds.GetGeoTransform(), ds.RasterXSize,
                           ds.RasterYSize, bounds)
        if win is None:
            QgsMessageLog.logMessage(
                'Neatline does not overlap the scan; loading the full sheet. '
                'On a sheet whose COG declares the wrong CRS this is expected.',
                _LOG_TAG, Qgis.MessageLevel.Warning)
            return ''

        name = (asset_id or os.path.basename(cog_url).rsplit('.', 1)[0] or
                'sheet')
        path = os.path.join(tempfile.gettempdir(),
                            f'imagery_explorer_{name}_neatline.vrt')
        # A VRT is a pointer, not a copy: translating to it reads the header
        # and writes XML, and never fetches a pixel.
        gdal.Translate(path, ds, format='VRT', srcWin=list(win))
        QgsMessageLog.logMessage(
            f'Clipped {name} to its neatline: {win[2]}x{win[3]} px '
            f'of {ds.RasterXSize}x{ds.RasterYSize}', _LOG_TAG,
            Qgis.MessageLevel.Info)
        return path
    except Exception as e:
        QgsMessageLog.logMessage(f'Could not clip to neatline: {e}',
                                 _LOG_TAG, Qgis.MessageLevel.Warning)
        return ''
    finally:
        ds = None
