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

[Run RBT on your machine](rbt-local/index.md){ .md-button .md-button--primary }
[See what the map shows](feature-guide/features/index.md){ .md-button }

</div>
<figure class="rbt-sheet">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-topo" checked>
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-dark">
<input class="rbt-sheet__pick" type="radio" name="rbt-style" id="rbt-style-overlay">
<div class="rbt-sheet__corners" aria-hidden="true"><span>39°00′N 77°32′W</span><span>39°00′N 77°22′W</span></div>
<div class="rbt-sheet__frame">
<div class="rbt-sheet__map">
<img class="rbt-sheet__img--topo off-glb" src="assets/hero/topo.webp" width="960" height="600" alt="Washington Dulles International Airport in the Topographic style: the aerodrome in blue with its four runways, roads in dark red over pale built-up areas, and woodland in green.">
<img class="rbt-sheet__img--dark off-glb" src="assets/hero/dark.webp" width="960" height="600" alt="The same area in the Dark style: light roads and labels on a slate background." loading="lazy">
<img class="rbt-sheet__img--overlay off-glb" src="assets/hero/overlay.webp" width="960" height="600" alt="The same area in the Overlay style: roads, boundaries and labels only, on white, made to sit over imagery." loading="lazy">
</div>
</div>
<div class="rbt-sheet__corners" aria-hidden="true"><span>38°55′N 77°32′W</span><span>38°55′N 77°22′W</span></div>
<div class="rbt-sheet__margin">
<div class="rbt-sheet__styles">
<label for="rbt-style-topo">Topographic</label>
<label for="rbt-style-dark">Dark</label>
<label for="rbt-style-overlay">Overlay</label>
</div>
<div class="rbt-sheet__scale" role="img" aria-label="Scale bar: 5 kilometres">
<span class="rbt-sheet__bar"></span>
<span class="rbt-sheet__ticks" aria-hidden="true"><span>0</span><span>5 km</span></span>
</div>
</div>
<figcaption>Washington Dulles International Airport at zoom level 11, from one set of tiles. <a href="feature-guide/features/land-aerodrome-runway/">How aerodromes are drawn</a>, or <a href="https://tileserver.releasablebasemaptiles.io/styles/RBT-TOPO/?vector#11/38.9531/-77.4565">open this view in the RBT viewer</a>.</figcaption>
</figure>
</div>

<div class="rbt-paths" markdown>
<div class="rbt-path" markdown>

## [See what the map shows](feature-guide/index.md)

How each feature is drawn in the Topographic, Dark and Overlay styles, the zoom levels it appears at, and the NGA product specification it follows.

- [Browse all features](feature-guide/features/index.md)
- [Changes by version](feature-guide/changes.md)

</div>
<div class="rbt-path" markdown>

## [Run RBT on your machine](rbt-local/index.md)

Serve the tiles, the style previews and WMTS with Docker Compose on macOS, Windows 11 or Linux.

- [Quickstart](rbt-local/index.md#quickstart)
- [Connect QGIS or ArcGIS](rbt-local/gis-clients.md)
- [Troubleshooting](rbt-local/troubleshooting.md)

</div>
<div class="rbt-path" markdown>

## [Build the tiles](abt/index.md)

Turn OpenStreetMap and the other open sources into the vector tileset with the `abt-tools` pipeline.

- [Norway walkthrough](abt/walkthroughs/norway.md)
- [Ubuntu setup](abt/install/ubuntu.md)
- [How the pipeline works](abt/overview/pipeline.md)

</div>
<div class="rbt-path" markdown>

## [Look something up](abt/schema/index.md)

The tile schema, every layer with its zoom range and attributes, and the command-line reference.

- [Layer registry](abt/schema/layers.md)
- [Database schema](abt/schema/database.md)
- [`abt-tools` commands](abt/reference/cli.md)

</div>
<div class="rbt-path rbt-path--wide" markdown>

## Use the hosted maps

Nothing to install: open the [RBT viewer](https://tileserver.releasablebasemaptiles.io), or add the WMTS service to a GIS client with its capabilities address. The [RBT basic training video](https://www.dvidshub.net/video/864780/releasable-basemap-tiles-prototype-map-viewer) walks through the viewer.

```text
https://mapproxy.releasablebasemaptiles.io/wmts/1.0.0/WMTSCapabilities.xml
```

</div>
</div>

--8<-- ".build/build-info.md"
