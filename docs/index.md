---
title: Home
description: Documentation for Releasable Basemap Tiles (RBT), a vector basemap for military and coalition partners built from open data.
hide:
  - navigation
  - toc
  - path
---

<div class="rbt-hero" markdown>
<div class="rbt-hero__text" markdown>

# Releasable Basemap Tiles

RBT is a vector basemap of the world for military and coalition partners, built from OpenStreetMap and other open data so the maps can be shared internationally. One set of tiles is drawn in several styles, and you can run all of it on your own machine.
{ .rbt-hero__lede }

[Run RBT locally](rbt-local/index.md){ .md-button .md-button--primary }
[Browse the feature guide](feature-guide/features/index.md){ .md-button }

</div>
<figure class="rbt-sheet" data-rbt-map data-server="https://tileserver.releasablebasemaptiles.io" data-center="-77.4565,38.9531" data-zoom="11">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-topo" value="RBT-TOPO" aria-label="Map style: Topographic" checked>
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-dark" value="RBT-DARK" aria-label="Map style: Dark">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-overlay" value="RBT-OVERLAY" aria-label="Map style: Overlay">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-brown" value="RBT-BROWN" aria-label="Canvas style: Brown">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-gray" value="RBT-GRAY" aria-label="Canvas style: Gray">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-light" value="RBT-LIGHT" aria-label="Canvas style: Light">
<div class="rbt-sheet__corners" aria-hidden="true"><span data-rbt-corner="nw">39°00′N 77°32′W</span><span data-rbt-corner="ne">39°00′N 77°22′W</span></div>
<div class="rbt-sheet__frame">
<div class="rbt-sheet__map">
<img class="rbt-sheet__img--topo off-glb" src="assets/hero/topo.webp" width="960" height="600" alt="Washington Dulles International Airport in the Topographic style: the aerodrome in blue with its four runways, roads in dark red over pale built-up areas, and woodland in green.">
<img class="rbt-sheet__img--dark off-glb" src="assets/hero/dark.webp" width="960" height="600" alt="The same area in the Dark style: light roads and labels on a slate background." loading="lazy">
<img class="rbt-sheet__img--overlay off-glb" src="assets/hero/overlay.webp" width="960" height="600" alt="The same area in the Overlay style: roads, boundaries and labels only, on white, made to sit over imagery." loading="lazy">
<img class="rbt-sheet__img--brown off-glb" src="assets/hero/brown.webp" width="960" height="600" alt="The same area in the Brown canvas style: tan roads on white with pale grey built-up areas and few labels, a quiet background for other data." loading="lazy">
<img class="rbt-sheet__img--gray off-glb" src="assets/hero/gray.webp" width="960" height="600" alt="The same area in the Gray canvas style: white roads on a light grey ground, with few labels." loading="lazy">
<img class="rbt-sheet__img--light off-glb" src="assets/hero/light.webp" width="960" height="600" alt="The same area in the Light canvas style: grey roads on white with faint green vegetation, and few labels." loading="lazy">
</div>
</div>
<div class="rbt-sheet__corners" aria-hidden="true"><span data-rbt-corner="sw">38°55′N 77°32′W</span><span data-rbt-corner="se">38°55′N 77°22′W</span></div>
<div class="rbt-sheet__margin">
<div class="rbt-sheet__styles">
<span class="rbt-sheet__kind">Map styles</span>
<div class="rbt-sheet__set">
<label for="rbt-style-topo">Topographic</label>
<label for="rbt-style-dark">Dark</label>
<label for="rbt-style-overlay">Overlay</label>
</div>
<span class="rbt-sheet__kind">Canvas styles</span>
<div class="rbt-sheet__set">
<label for="rbt-style-brown">Brown</label>
<label for="rbt-style-gray">Gray</label>
<label for="rbt-style-light">Light</label>
</div>
</div>
<div class="rbt-sheet__scale">
<span class="rbt-sheet__zoom" data-rbt-zoom>Zoom 11 · 1:112,000</span>
<div class="rbt-sheet__bars" role="img" aria-label="Scale bars: 5 kilometres and 2 miles">
<span class="rbt-sheet__ticks rbt-sheet__ticks--km" aria-hidden="true"><span>0</span><span data-rbt-km>5 km</span></span>
<span class="rbt-sheet__bar rbt-sheet__bar--km"></span>
<span class="rbt-sheet__bar rbt-sheet__bar--mi"></span>
<span class="rbt-sheet__ticks rbt-sheet__ticks--mi" aria-hidden="true"><span>0</span><span data-rbt-mi>2 mi</span></span>
</div>
</div>
</div>
<figcaption>Explore <a href="feature-guide/">how features are drawn</a> or <a data-rbt-viewer href="https://tileserver.releasablebasemaptiles.io/styles/RBT-TOPO/?vector#11/38.9531/-77.4565">open this view in the RBT viewer</a>. Map data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> and the other sources credited at the foot of this page.</figcaption>
</figure>
</div>

<div class="rbt-paths" markdown>
<div class="rbt-path" markdown>

## [Online maps](https://tileserver.releasablebasemaptiles.io/)

Nothing to install. Open the [RBT viewer](https://tileserver.releasablebasemaptiles.io) to see every style in a web browser. For GIS software, MapProxy serves the same maps as ready-drawn image tiles over WMTS, a standard that almost all GIS software reads. Give the software this capabilities address:

```text
https://mapproxy.releasablebasemaptiles.io/wmts/1.0.0/WMTSCapabilities.xml
```

- [Connect QGIS or ArcGIS](rbt-local/gis-clients.md), using this address in place of the local one

</div>
<div class="rbt-path" markdown>

## [Guidance](btis/index.md)

The NSG Basemap Tile Interoperability Standard, and how each feature is drawn in the Topographic, Dark and Overlay styles, the zoom levels it appears at, and the NGA product specification it follows.

- [Basemap Tile Interoperability Standard (BTIS)](btis/index.md), in five volumes
- [Feature guide](feature-guide/index.md)
- [Browse all features](feature-guide/features/index.md)
- [Changes by version](feature-guide/changes.md)
- [RBT basic training video](https://www.dvidshub.net/video/864780/releasable-basemap-tiles-prototype-map-viewer)

</div>
<div class="rbt-path" markdown>

## [Run RBT locally](rbt-local/index.md)

Serve the tiles, the style previews and WMTS with Docker Compose on macOS, Windows 11 or Linux.

- [Quickstart](rbt-local/index.md#quickstart)
- [Get access to the map data](rbt-local/map-data-access.md), which needs an AWS account
- [Linux install](rbt-local/install/linux.md)
- [Windows install](rbt-local/install/windows.md)
- [macOS install](rbt-local/install/macos.md)
- [Connect QGIS or ArcGIS](rbt-local/gis-clients.md)
- [Troubleshooting](rbt-local/troubleshooting.md)
- [Current styles](https://github.com/ReleasableBasemapTiles/RBT-Public)

</div>
<div class="rbt-path" markdown>

## [Produce the data](abt/index.md)

Turn OpenStreetMap and the other open sources into the vector tileset with the `abt-tools` pipeline, and look up the tile schema, every layer with its zoom range and attributes, and the command-line reference.

- [Norway walkthrough](abt/walkthroughs/norway.md)
- [Ubuntu setup](abt/install/ubuntu.md)
- [How the pipeline works](abt/overview/pipeline.md)
- [Tile schema](abt/schema/index.md)
- [Layer registry](abt/schema/layers.md)
- [Database schema](abt/schema/database.md)
- [`abt-tools` commands](abt/reference/cli.md)

</div>
</div>

--8<-- ".build/build-info.md"
