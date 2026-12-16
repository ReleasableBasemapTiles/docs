// The map on the home page. It starts as a still image of each style, switched
// by radio buttons with no script at all (see docs/index.md and rbt.css). This
// file adds "Explore the map": the first click loads MapLibre GL JS from
// assets/vendor/maplibre-gl/ and puts a live map of the chosen style over the
// image, at the same view. Nothing is fetched from the library or the tile
// server before that click.
//
// The theme's instant navigation swaps pages without a reload, so this runs on
// each page through document$, and removes the map when its page is left.
(() => {
  const LIBRARY = new URL("vendor/maplibre-gl/", document.currentScript.src);
  const EARTH = 40075016.686; // metres round the equator
  const STYLE_TIMEOUT = 20000; // milliseconds to wait for the style
  const DRAW_TIMEOUT = 10000; // then for the first whole draw, before showing what has come
  const STILL_WIDTH = 480; // CSS pixels across each still image, as the tile server drew it

  let live = null; // { map, figure } while a live map exists

  const make = (tag, className, text = "") => {
    const el = document.createElement(tag);
    el.className = className;
    el.textContent = text;
    return el;
  };

  // 38.9531 -> 38°57′N, or 38°57′11″N once the view is too small for minutes
  // to tell its corners apart.
  function angle(value, positive, negative, seconds) {
    const per = seconds ? 3600 : 60;
    const total = Math.round(Math.abs(value) * per);
    const two = n => String(n).padStart(2, "0");
    const degrees = Math.floor(total / per);
    const rest = total - degrees * per;
    const minutes = seconds ? `${two(Math.floor(rest / 60))}′${two(rest % 60)}″` : `${two(rest)}′`;
    return `${degrees}°${minutes}${value < 0 ? negative : positive}`;
  }

  function corner(lat, lng, seconds) {
    const wrapped = ((((lng + 180) % 360) + 360) % 360) - 180;
    return `${angle(lat, "N", "S", seconds)} ${angle(wrapped, "E", "W", seconds)}`;
  }

  // The longest of 1, 2 or 5 times a power of ten that fits in `metres`.
  function roundLength(metres) {
    const power = 10 ** Math.floor(Math.log10(metres));
    return [5, 2, 1].map(n => n * power).find(n => n <= metres);
  }

  // MapLibre draws with WebGL 2 and nothing else. A browser can have the
  // interface and still refuse a context (switched off by policy, or a graphics
  // driver it does not trust), so the only test is to ask for one.
  function canDraw() {
    try {
      const gl = document.createElement("canvas").getContext("webgl2");
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
      return Boolean(gl);
    } catch {
      return false;
    }
  }

  function stylesheet() {
    const id = "rbt-maplibre-css";
    if (document.getElementById(id)) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const link = document.createElement("link");
      link.id = id;
      link.rel = "stylesheet";
      link.href = new URL("maplibre-gl.css", LIBRARY).href;
      link.onload = resolve;
      link.onerror = () => { link.remove(); reject(new Error("stylesheet")); };
      document.head.append(link);
    });
  }

  function setup(figure) {
    const hero = figure.closest(".rbt-hero");
    const frame = figure.querySelector(".rbt-sheet__map");
    const picks = [...figure.querySelectorAll("input.rbt-sheet__pick")];
    const viewer = figure.querySelector("[data-rbt-viewer]");
    const place = figure.querySelector("[data-rbt-place]");
    const scale = figure.querySelector(".rbt-sheet__scale");
    const scaleLabel = figure.querySelector("[data-rbt-scale]");
    const corners = Object.fromEntries(
      [...figure.querySelectorAll("[data-rbt-corner]")].map(el => [el.dataset.rbtCorner, el]),
    );
    const server = figure.dataset.server;
    const [lng, lat] = figure.dataset.center.split(",").map(Number);
    const start = { lng, lat, zoom: Number(figure.dataset.zoom) };
    const startPlace = place?.textContent;
    let home = start; // the view the live map opens at
    let view = { ...start };

    const chosen = () => (picks.find(p => p.checked) ?? picks[0]).value;
    const styleUrl = () => `${server}/styles/${chosen()}/style.json`;

    // "Open this view in the RBT viewer" follows the chosen style, and the
    // view once the map is live.
    const link = () => {
      if (!viewer) return;
      const zoom = Math.round(view.zoom * 100) / 100;
      viewer.href = `${server}/styles/${chosen()}/?vector#${zoom}/${view.lat.toFixed(4)}/${view.lng.toFixed(4)}`;
    };
    picks.forEach(p => p.addEventListener("change", () => {
      link();
      if (live?.figure === figure) live.map.setStyle(styleUrl());
    }));
    link();

    if (!("WebGL2RenderingContext" in window)) return;

    const explore = make("button", "rbt-sheet__explore", "Explore the map");
    explore.type = "button";
    const expand = make("button", "rbt-sheet__expand", "Expand map");
    expand.type = "button";
    expand.hidden = true;
    // Empty until there is something to say. It stays in the page, because a
    // status that is hidden and then shown is often not read out.
    const note = make("p", "rbt-sheet__note");
    note.setAttribute("role", "status");
    frame.append(explore, expand);
    figure.querySelector(".rbt-sheet__margin").after(note);

    // The sheet's margin: corner coordinates and the scale bar, kept true to
    // what the map shows.
    function margin(map) {
      const bounds = map.getBounds();
      const [north, south, west, east] = [bounds.getNorth(), bounds.getSouth(), bounds.getWest(), bounds.getEast()];
      const seconds = north - south < 0.05;
      const put = (key, la, lo) => { if (corners[key]) corners[key].textContent = corner(la, lo, seconds); };
      put("nw", north, west);
      put("ne", north, east);
      put("sw", south, west);
      put("se", south, east);

      const width = map.getContainer().clientWidth;
      const centre = map.getCenter();
      const perPixel = (EARTH * Math.cos((centre.lat * Math.PI) / 180)) / (512 * 2 ** map.getZoom());
      if (!scale || !width) return;
      const length = roundLength(width * perPixel * 0.36);
      const [amount, unit, word] = length >= 1000 ? [length / 1000, "km", "kilometres"] : [length, "m", "metres"];
      scale.style.setProperty("--rbt-scale", (length / (width * perPixel)).toFixed(4));
      scale.setAttribute("aria-label", `Scale bar: ${amount} ${word}`);
      if (scaleLabel) scaleLabel.textContent = `${amount} ${unit}`;
    }

    function moved(map) {
      const centre = map.getCenter();
      view = { lng: centre.lng, lat: centre.lat, zoom: map.getZoom() };
      link();
      if (!place) return;
      const still = Math.abs(view.zoom - home.zoom) < 0.01
        && Math.abs(view.lat - home.lat) < 0.0005 && Math.abs(view.lng - home.lng) < 0.0005;
      place.textContent = still
        ? startPlace
        : `Zoom level ${Math.round(view.zoom * 10) / 10}, from one set of tiles.`;
    }

    function setExpanded(on) {
      hero?.classList.toggle("rbt-hero--expanded", on);
      expand.textContent = on ? "Shrink map" : "Expand map";
      // To the top of the sheet, which rbt.css keeps clear of the header.
      if (on) figure.scrollIntoView({ block: "start" });
    }
    expand.addEventListener("click", () => setExpanded(!hero?.classList.contains("rbt-hero--expanded")));
    figure.addEventListener("keydown", e => {
      if (e.key !== "Escape" || document.fullscreenElement) return;
      if (!hero?.classList.contains("rbt-hero--expanded")) return;
      setExpanded(false);
      expand.focus();
    });

    explore.addEventListener("click", async () => {
      explore.disabled = true;
      explore.textContent = "Loading the map…";
      note.textContent = "";
      if (!canDraw()) {
        explore.remove();
        note.textContent = "This browser cannot draw the live map, so the still image is shown. The map needs WebGL 2, which is switched off or missing here.";
        return;
      }
      const asked = chosen();
      // The still image is STILL_WIDTH pixels of map scaled to the frame, so
      // in a wider frame this is the zoom that keeps the same ground in it. A
      // narrower frame opens at the image's own zoom and shows less ground:
      // zooming out would drop what the style only draws from that zoom, the
      // aerodrome among it.
      const fit = Math.max(0, Math.log2(frame.clientWidth / STILL_WIDTH));
      home = { ...start, zoom: start.zoom + fit };
      let map = null;
      let box = null;
      try {
        const [gl] = await Promise.all([import(new URL("maplibre-gl.mjs", LIBRARY).href), stylesheet()]);
        box = make("div", "rbt-sheet__live");
        frame.append(box);
        map = new gl.Map({
          container: box,
          style: styleUrl(),
          center: [home.lng, home.lat],
          zoom: home.zoom,
          // Ctrl+scroll, or two fingers, zooms: plain scrolling moves the page.
          cooperativeGestures: true,
          // North stays up and the view flat, so the four corners are a
          // rectangle the margin can label.
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          maxPitch: 0,
          // The credits are in the figure's caption and the page's footer.
          // MapLibre's own credit box is a <details>, which the theme draws
          // as a large callout over the map.
          attributionControl: false,
        });
        map.touchZoomRotate.disableRotation();
        map.keyboard.disableRotation();
        map.addControl(new gl.NavigationControl({ showCompass: false }), "top-right");
        map.addControl(new gl.FullscreenControl({ container: figure }), "top-right");

        // A style that cannot be fetched is the end of it. Once the style is
        // in, a tile that fails or a slow first draw is not: the map is shown
        // with what has come. (A tab in the background draws nothing, so the
        // first draw can take as long as the reader is away.)
        await new Promise((resolve, reject) => {
          let styled = false;
          let slow = null;
          const fail = setTimeout(() => reject(new Error("timeout")), STYLE_TIMEOUT);
          const ready = () => { clearTimeout(slow); resolve(); };
          map.once("styledata", () => {
            styled = true;
            clearTimeout(fail);
            slow = setTimeout(ready, DRAW_TIMEOUT);
          });
          map.once("load", ready);
          map.on("error", e => {
            if (styled) return;
            clearTimeout(fail);
            reject(e.error ?? new Error("style"));
          });
        });
        if (!document.contains(figure)) { map.remove(); return; } // the reader left meanwhile
      } catch (error) {
        map?.remove();
        box?.remove();
        explore.disabled = false;
        explore.textContent = "Explore the map";
        note.textContent = "The live map could not be loaded, so the still image is shown. Check your connection and try again.";
        return;
      }

      live = { map, figure };
      // A style chosen while the map was loading.
      if (chosen() !== asked) map.setStyle(styleUrl());
      // The map takes the keyboard only from a reader who has not moved on.
      const waiting = [explore, document.body, null].includes(document.activeElement);
      figure.classList.add("rbt-sheet--live");
      frame.querySelectorAll("img").forEach(img => img.remove());
      explore.hidden = true;
      explore.textContent = "Explore the map";
      expand.hidden = false;
      map.on("move", () => margin(map));
      map.on("moveend", () => moved(map));
      margin(map);
      if (waiting) map.getCanvas().focus({ preventScroll: true });
    });
  }

  function page() {
    if (live && !document.contains(live.figure)) {
      live.map.remove();
      live = null;
    }
    const figure = document.querySelector("figure.rbt-sheet[data-rbt-map]");
    if (!figure || figure.dataset.ready) return;
    figure.dataset.ready = "1";
    setup(figure);
  }

  if (typeof document$ !== "undefined") document$.subscribe(page);
  else document.addEventListener("DOMContentLoaded", page);
})();
