# mutant.kiwi Topographic and Aerial Imagery Explorer — QGIS Plugin

> **[https://github.com/MutantKiwi/aerial-image-viewer](https://github.com/MutantKiwi/aerial-image-viewer)**

A QGIS plugin for exploring **627,577 New Zealand map sheets** — 5,849 historic NZMS topographic and cadastral sheets, and 621,728 aerial and near-infrared imagery sheets spanning 1940 to 2025. Click anywhere on the map to find everything covering that location, then load any sheet as a Cloud-Optimised GeoTIFF directly into QGIS — no downloads, no preprocessing.

Companion to the browser-based viewer at **[imagery.mutant.kiwi](https://imagery.mutant.kiwi/)**.

---

## Quick Start

1. **Install** — Plugins → Manage and Install Plugins → Install from ZIP → select `imagery_explorer.zip`
2. **Activate** — the **mutant.kiwi Topographic and Aerial Imagery Explorer** menu (after Help) or the toolbar button, or press `Ctrl+Shift+I`
3. **Pick a dataset** — Topographic Maps or Aerial Imagery
4. **Click the map** — the results panel shows every sheet at that location, grouped by series or region
5. **Right-click any result** → **Load on Map** to stream the COG into QGIS

---

## Features

### Datasets

A selector at the top of the panel chooses which archive a map click searches. The choice is remembered between sessions.

| Dataset | What it covers |
| --- | --- |
| **Aerial Imagery** | LINZ aerial, near-infrared and satellite imagery, 1940 to 2025 |
| **Topographic Maps** | 5,849 historic NZMS topographic and cadastral map sheets across 58 series, hosted on Source.coop |

Map sheets are held in the grid they were drawn on — NZ Map Grid, or the North and South Island yard grids — rather than NZTM. GDAL reads each COG's own projection, so QGIS reprojects them on the fly and no extra configuration is needed.

With **Topographic Maps** selected, results are grouped by map series and ordered numerically, by series and then by sheet, with each sheet's printings newest first. Loaded sheets are grouped under their series in the layer panel.

### Basemaps

**Add Basemap** on the plugin menu adds a web service to the current project — the same list the web viewer offers.

| Section | Entry | Service |
| --- | --- | --- |
| Current | NZ Topo Gridless | LINZ Basemaps WMTS `topo-raster` |
| Current | NZ Topo Lite | LINZ vector tiles `topographic-v2` with the LINZ topolite style |
| Current | NZ Aerial Imagery | LINZ Basemaps WMTS `aerial` |
| Current | LINZ Hillshade | LINZ Basemaps WMTS `hillshade-igor` |
| Historic | NZMS 260 (1999) · NZMS 260 / NZMS 1 (1989) · NZMS 1 (1979, 1969, 1959) | XYZ tiles from [mapspast.org.nz](https://mapspast.org.nz) |

The LINZ raster layers are requested in **NZTM2000Quad**, so they share the map sheets' projection and QGIS does no reprojection to draw them — the web viewer cannot use that tile matrix at all, since MapLibre reads Web Mercator only.

All of them go into a `Basemaps` group pinned to the bottom of the layer tree, so sheets loaded afterwards still draw on top. Adding one twice re-shows the existing layer rather than stacking a duplicate.

The API key defaults to the public key imagery.mutant.kiwi uses; set your own under **Settings → Basemaps** if you have one from [basemaps.linz.govt.nz](https://basemaps.linz.govt.nz).

### Clipping margins

A scanned sheet is the whole sheet — legend, title block, adjoining-sheet diagram — so butting two together leaves the margins between the two map faces.

Right-click a map sheet in the results and choose **Load on Map (margins clipped)**. The sheet is cropped to its printed neatline and the layer is marked with a ✂ in the layer panel.

No new data is needed: for a map series the index geometry *is* the neatline rather than the extent of the scan. And because a neatline follows grid lines, in the sheet's own grid it is an axis-aligned rectangle — so clipping is a rectangular pixel window rather than a polygon operation. The plugin writes a small `.vrt` pointing at the same `/vsicurl/` COG with that window set, so QGIS streams it exactly as before: nothing is downloaded, warped or written to disk beyond a few hundred bytes of XML.

If a sheet has no neatline in the index, or its COG declares a CRS that does not match, it loads whole rather than failing.

### Map Interaction
- **Point query** — click anywhere on the map to find intersecting imagery sheets
- **Tile footprint** — single-click a result to highlight the sheet boundary on the canvas
- **NZTM coordinates** — displays live click position as `NZTM  E xxxxxxx  N xxxxxxx`
- **Crosshair cursor** — activates when the imagery tool is selected

### Results Panel
- **627,577 sheets** — full national coverage: map series from the 1930s, imagery from 1940 to 2025
- **Grouped by region** — results organised as `REGION AERIAL IMAGERY` sections, satellite imagery last
- **Sorted newest first** — most recent surveys appear at the top of each group
- **NIR highlight** — near-infrared items shown in pink to distinguish from standard aerial
- **Tooltips** — hover over any result to see full title, year, asset ID and URL

### COG Loading
- **Right-click menu** per result:
  - **Load on Map** — streams the COG via GDAL `/vsicurl/` HTTP Range requests
  - **Download COG…** — opens the source URL in your system browser/download manager
  - **Copy COG URL** — copies the S3 URL to clipboard
- **Progress bar** — shows COG open stages: Connecting → Reading header → Adding to map
- **Auto-zoom** — optionally zooms to loaded layer extent after opening
- **Layer naming** — legend shows `Series Title [ASSET_ID]` for easy tile identification

### Layer Organisation
- **Group by Series** *(default on)* — loaded tiles are placed into a named layer group matching their imagery series. Multiple tiles from the same survey are collected into the same group automatically, newest tile on top
- **Root mode** — disable grouping to add layers directly to the QGIS layer tree root

### Near-Infrared Imagery
- **Auto-detected** — any series with "near-infrared" in the title is handled automatically
- **CIR false-colour** — rendered as Colour Infrared composite:
  - Red channel ← Band 4 (NIR) — healthy vegetation appears bright red
  - Green channel ← Band 1 (Red)
  - Blue channel ← Band 2 (Green)
- **5-band support** — full R, G, B, NIR, Alpha decode via GDAL

### Compression Support

All NZ imagery compression is handled by GDAL — no additional libraries required:

| Format | Used by |
|---|---|
| WEBP | Standard aerial surveys |
| ZSTD + PREDICTOR=2 | Near-infrared surveys |
| LERC | Some older survey tiles |

---

## Architecture

```
Plugin (9 Python files, ~1200 lines)
│
├── imagery_explorer.py   # Plugin lifecycle, toolbar, Ctrl+Shift+I shortcut
├── map_tool.py           # QgsMapTool — crosshair, click → NZTM reproject → signal
├── imagery_panel.py      # QDockWidget — results list, right-click menu, progress
├── fgb_query.py          # GDAL /vsicurl/ FlatGeobuf spatial query (background thread)
├── query_thread.py       # QThread wrapper — keeps UI responsive during HTTP fetch
├── cog_loader.py         # QgsRasterLayer from /vsicurl/, renderer, layer tree group
├── settings.py           # QgsSettings-backed preferences
└── settings_dialog.py    # Settings dialog (Query / Display / Layers)
```

### Query Flow

```
Map click (canvas CRS)
  → reproject to NZTM2000 (EPSG:2193)
  → QThread: GDAL opens all_imagery.fgb via /vsicurl/ HTTP Range
  → Hilbert R-tree bbox filter → point-in-polygon containment test
  → results grouped by region, sorted newest-first
  → displayed in QDockWidget results panel
```

### COG Loading

```
Right-click → Load on Map
  → GDAL opens COG via /vsicurl/ (reads IFD header — no full file download)
  → band count checked → RGB / CIR NIR / grayscale renderer applied
  → contrast stretch: cumulative cut 2%–98% per band
  → layer added to named series group in QGIS layer tree
  → optional: zoom to extent
```

### Data Sources

```
imagery.mutant.kiwi (CloudFront)
  └── all_imagery.fgb   ← 621,728 features, Hilbert R-tree index, EPSG:2193
        └── HTTP Range  ← fetches only tiles intersecting the click bounding box

nz-imagery.s3-ap-southeast-2.amazonaws.com
  └── region/series/rgb/2193/SHEET.tiff  ← COG, read tile-by-tile on demand
```

---

## Installation

### From ZIP (recommended)

1. Download `imagery_explorer.zip` from [Releases](https://github.com/MutantKiwi/aerial-image-viewer/releases)
2. In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**
3. Select the zip and click **Install Plugin**
4. Enable the plugin in the **Installed** tab if not already ticked

### Manual

Extract the `imagery_explorer/` folder to your QGIS plugins directory:

| OS | Path |
|---|---|
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\` |
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins\` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/` |

Restart QGIS and enable the plugin from the Plugins menu.

---

## Requirements

| Requirement | Version |
|---|---|
| QGIS | 3.34+ (QGIS 4.x supported) |
| GDAL | 3.1+ (bundled with standard QGIS) |
| Python | 3.9+ |
| Internet | Access to `imagery.mutant.kiwi` and `nz-imagery.s3-ap-southeast-2.amazonaws.com` |

No additional Python packages required.

---

## Settings

**Web → Aerial Imagery Explorer → Settings…**

| Setting | Default | Description |
|---|---|---|
| Max results per click | 50 | Cap on imagery sheets returned per query |
| Zoom to extent on load | On | Zoom canvas to COG extent after loading |
| Show tile footprint | On | Highlight sheet boundary on single-click |
| Group by series | On | Place loaded tiles into named layer tree groups |

---

## Troubleshooting

**No results after clicking**
Open **View → Panels → Log Messages → Aerial Imagery Explorer** tab. You should see `Opening FGB:` then `Query complete: N bbox hits, M matched`. If the FGB fails to open, check your internet connection.

**COG fails to load**
Check **Log Messages → General** for GDAL network errors. The full COG URL is visible in the result item tooltip for manual testing.

**Slow first query**
The first click fetches the FGB spatial index header (~300 KB over HTTP). GDAL caches this for subsequent clicks. Increase `CPL_VSIL_CURL_CACHE_SIZE` in your environment for a larger cache (default 64 MB).

**Wrong coordinates / no results in correct area**
Ensure your QGIS canvas CRS is set. The plugin reprojects click coordinates from the canvas CRS to NZTM2000 (EPSG:2193) — if the canvas CRS is undefined or unusual this may fail silently.

---

## Data

| Dataset | Coverage | Resolution |
|---|---|---|
| Historical aerial photography | Nationwide, 1940s–1990s | 0.4m–1m |
| Modern rural aerial surveys | Nationwide, 2000s–2025 | 0.075m–0.5m |
| Near-infrared aerial surveys | Selected regions | 0.3m–0.5m |
| NZ satellite imagery | Nationwide, 2020–2025 | 10m |

Source: [Land Information New Zealand (LINZ)](https://www.linz.govt.nz/) via the [nz-imagery AWS open data registry](https://registry.opendata.aws/nz-imagery/)
Licensed under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)

---

## Related

- **Web viewer:** [imagery.mutant.kiwi](https://imagery.mutant.kiwi/) — browser-based version (MapLibre GL + GeoTIFF.js, no install required)
- **Source data:** [LINZ nz-imagery on AWS](https://registry.opendata.aws/nz-imagery/)
- **LINZ Basemaps:** [basemaps.linz.govt.nz](https://basemaps.linz.govt.nz/)

---

## Licence

MIT — see [LICENSE](LICENSE)

Data: © Toitū Te Whenua Land Information New Zealand — CC BY 4.0
