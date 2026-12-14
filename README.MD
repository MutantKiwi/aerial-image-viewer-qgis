# mutant.kiwi Topographic and Aerial Imagery Explorer — QGIS Plugin

![QGIS](https://img.shields.io/badge/QGIS-3.16%2B-brightgreen)
![Version](https://img.shields.io/badge/version-1.4.0-blue)
![Licence](https://img.shields.io/badge/licence-MIT-orange)


> **[https://github.com/MutantKiwi/aerial-image-viewer-qgis](https://github.com/MutantKiwi/aerial-image-viewer-qgis)**

A QGIS plugin for exploring **627,577 New Zealand map sheets** — 5,849 historic NZMS topographic and cadastral sheets, and 621,728 aerial and near-infrared imagery sheets spanning 1940 to 2025. Click anywhere on the map to find everything covering that location, then load any sheet as a Cloud-Optimised GeoTIFF directly into QGIS — no downloads, no preprocessing.

Companion to the browser-based viewer at **[imagery.mutant.kiwi](https://imagery.mutant.kiwi/)**.

---

## Quick Start

1. **Install** — Plugins → Manage and Install Plugins → Install from ZIP → select `imagery_explorer.zip`
2. **Activate** — the **mutant.kiwi Topographic and Aerial Imagery Explorer** menu (after Help) or the toolbar button, or press `Ctrl+Shift+I`
3. **Pick a dataset** — Topographic Maps or Aerial Imagery
4. **Click the map** — the results panel shows every sheet at that location, grouped by series or region
5. **Double-click any result** to stream the COG directly into QGIS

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
- **NIR highlight** — near-infrared imagery items shown in pink to distinguish from standard aerial
- **Tooltips** — hover over any result to see full title, year, asset ID and URL

### COG Loading
- **Double-click** any result to stream the COG via GDAL `/vsicurl/` HTTP Range requests
- **Right-click menu** per result:
  - **Load on Map** — streams the COG directly into QGIS
  - **Download COG…** — opens the source URL in your browser
  - **Copy COG URL** — copies the S3 URL to clipboard
- **Progress bar** — shows COG load stages
- **Auto-zoom** — optionally zooms to loaded layer extent
- **Layer naming** — layers appear as `Series Title [ASSET_ID]`

### Near-Infrared Imagery
- **Auto-detected** — any series with "near-infrared" in the title is handled automatically
- **CIR false-colour** — rendered as Colour Infrared composite:
  - Red channel ← Band 4 (NIR) — healthy vegetation appears bright red
  - Green channel ← Band 1 (Red)
  - Blue channel ← Band 2 (Green)

### LINZ Basemaps
Access New Zealand basemaps directly from the **mutant.kiwi Imagery Explorer** menu:

| Basemap | Type |
|---|---|
| NZ Topographic | Vector tiles |
| NZ Topo Lite | Vector tiles |
| NZ Topo Raster | XYZ raster |
| NZ Topo Raster (Gridless) | XYZ raster |
| NZ Current Imagery | XYZ raster |
| Scanned Aerial Imagery (post 1989) | XYZ raster |
| Scanned Aerial Imagery (pre 1990) | XYZ raster |

---

## Installation

### From ZIP (recommended)

1. Download `imagery_explorer.zip` from [Releases](https://github.com/MutantKiwi/aerial-image-viewer-qgis/releases)
2. In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**
3. Select the zip and click **Install Plugin**
4. Enable the plugin in the **Installed** tab

### Manual

Extract the `imagery_explorer/` folder to your QGIS plugins directory:

| OS | Path |
|---|---|
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\` |
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/` |

---

## Requirements

| Requirement | Version |
|---|---|
| QGIS | 3.34 or later (QGIS 4.x supported) |
| GDAL | 3.1 or later (bundled with standard QGIS) |
| Internet | Access to `imagery.mutant.kiwi` and `nz-imagery.s3-ap-southeast-2.amazonaws.com` |

No additional Python packages required.

---

## Settings

**mutant.kiwi Imagery Explorer menu → Settings…**

| Setting | Default | Description |
|---|---|---|
| Max results per click | 50 | Cap on imagery sheets returned per query |
| Zoom to extent on load | On | Zoom canvas to COG extent after loading |
| Show tile footprint | On | Highlight sheet boundary on single-click |
| Group by series | On | Place loaded tiles into named layer groups |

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

- **Web viewer:** [imagery.mutant.kiwi](https://imagery.mutant.kiwi/) — browser-based version
- **Source data:** [LINZ nz-imagery on AWS](https://registry.opendata.aws/nz-imagery/)
- **LINZ Basemaps:** [basemaps.linz.govt.nz](https://basemaps.linz.govt.nz/)

---

## Changelog

1.0.7

Fixed: COG loading failed
Double-click a result to load it directly on the map
Removed deprecated layer attribution call (QGIS 3.40+ warning)

1.0.6 — Help update, Sentry bug reporting, Report a Bug menu item, lint pass

1.0.5 — Zoom to NZ on basemap add, attribution fix, View in Web Explorer

1.0.4 — Flake8 and link updates

1.0.3 — Added Help

1.0.2 — Performance improvements, LINZ Basemaps

1.0.1 — Removed cumulativeCut statistics fetch, zero-cost data-type range stretch

1.0.0 — Initial release

## Licence

MIT — see [LICENSE](LICENSE)

Data: © Toitū Te Whenua Land Information New Zealand — CC BY 4.0
