// The map on the home page. It starts as a still image of each style, switched
// by radio buttons with no script at all (see docs/index.md and rbt.css). This
// file puts buttons in the radio buttons' place, which work where form inputs
// are blocked, and adds "Explore the map": the first click loads MapLibre GL JS
// from assets/vendor/maplibre-gl/ and puts a live map of the chosen style over
// the image, at the same view. Nothing is fetched from the library or the tile
// server before that click. Before and after it, the file keeps the zoom line
// and the scale bars in the sheet's margin true to what is shown.
//
// The theme's instant navigation swaps pages without a reload, so this runs on
// each page through document$, and removes the map when its page is left.
(() => {
  const LIBRARY = new URL("vendor/maplibre-gl/", document.currentScript.src);
  const EARTH = 40075016.686; // metres round the equator
  const STYLE_TIMEOUT = 20000; // milliseconds to wait for the style
  const DRAW_TIMEOUT = 10000; // then for the first whole draw, before showing what has come
  const STILL_WIDTH = 480; // CSS pixels across each still image, as the tile server drew it
  const SCALE_ROOM = 0.36; // the most of the map's width a scale bar may take
  const MILE = 1609.344; // metres
  const FOOT = 0.3048; // metres
  // A CSS pixel on the reference screen, 96 to the inch. Screens differ from
  // it, so the 1:n scale is true to within that.
  const CSS_PIXEL = 0.0254 / 96; // metres

  let live = null; // { map, figure } while a live map exists
  const grouped = new Intl.NumberFormat("en-US");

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

  // The longest of 1, 2 or 5 times a power of ten that fits in `amount`.
  function roundLength(amount) {
    const power = 10 ** Math.floor(Math.log10(amount));
    return [5, 2, 1].map(n => n * power).find(n => n <= amount);
  }

  // Ground metres in one CSS pixel at this latitude and zoom (MapLibre's
  // tiles are 512 pixels across).
  function perPixel(lat, zoom) {
    return (EARTH * Math.cos((lat * Math.PI) / 180)) / (512 * 2 ** zoom);
  }

  // A scale bar's length as its label ("2 mi") and in words ("2 miles").
  function length(amount, unit, one, many) {
    const number = grouped.format(amount);
    return { label: `${number} ${unit}`, words: `${number} ${amount === 1 ? one : many}` };
  }

  // 112331 -> "1:112,000": three figures, as screens differ by more than the
  // rest would say.
  function scaleText(denominator) {
    const power = 10 ** Math.max(0, Math.floor(Math.log10(denominator)) - 2);
    return `1:${grouped.format(Math.round(denominator / power) * power)}`;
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
    // The styles, as the page offers them without scripting: a radio button,
    // whose value is the tile server's name for the style, its label in the
    // sheet's margin, and its still image.
    const styles = [...figure.querySelectorAll("input.rbt-sheet__pick")]
      .map(input => ({
        id: input.value,
        input,
        label: figure.querySelector(`label[for="${input.id}"]`),
        image: frame.querySelector(`.rbt-sheet__img--${input.id.replace("rbt-style-", "")}`),
      }))
      .filter(style => style.label);
    if (!styles.length) return;
    let current = styles.find(style => style.input.checked) ?? styles[0];
    const viewer = figure.querySelector("[data-rbt-viewer]");
    const scale = figure.querySelector(".rbt-sheet__scale");
    const zoomLine = figure.querySelector("[data-rbt-zoom]");
    const bars = figure.querySelector(".rbt-sheet__bars");
    const kmLabel = figure.querySelector("[data-rbt-km]");
    const miLabel = figure.querySelector("[data-rbt-mi]");
    const corners = Object.fromEntries(
      [...figure.querySelectorAll("[data-rbt-corner]")].map(el => [el.dataset.rbtCorner, el]),
    );
    const server = figure.dataset.server;
    const [lng, lat] = figure.dataset.center.split(",").map(Number);
    const start = { lng, lat, zoom: Number(figure.dataset.zoom) };
    let home = start; // the view the live map opens at
    let view = { ...start };

    const chosen = () => current.id;
    const styleUrl = () => `${server}/styles/${chosen()}/style.json`;

    // "Open this view in the RBT viewer" follows the chosen style, and the
    // view once the map is live.
    const link = () => {
      if (!viewer) return;
      const zoom = Math.round(view.zoom * 100) / 100;
      viewer.href = `${server}/styles/${chosen()}/?vector#${zoom}/${view.lat.toFixed(4)}/${view.lng.toFixed(4)}`;
    };

    // The chosen style's button is pressed and its image is the one shown
    // (see .rbt-sheet__img--on in rbt.css). Once the map is live there are no
    // images left, and the map takes the style.
    function choose(style) {
      current = style;
      styles.forEach(s => {
        s.button.setAttribute("aria-pressed", String(s === style));
        s.image?.classList.toggle("rbt-sheet__img--on", s === style);
      });
      link();
      if (live?.figure === figure) live.map.setStyle(styleUrl());
    }

    // A button for each style, in place of its label and radio button. Form
    // inputs cannot be relied on: a web isolation service that opens a site
    // read-only, as one .mil network did this one, lets a reader press
    // buttons but not change a radio button, and the styles did nothing.
    styles.forEach(style => {
      style.button = document.createElement("button");
      style.button.type = "button";
      style.button.textContent = style.label.textContent;
      style.button.addEventListener("click", () => { if (style !== current) choose(style); });
      style.label.replaceWith(style.button);
      style.input.remove();
    });
    figure.querySelectorAll(".rbt-sheet__set").forEach(set => {
      set.setAttribute("role", "group");
      const kind = set.previousElementSibling;
      if (kind?.matches(".rbt-sheet__kind")) set.setAttribute("aria-label", kind.textContent.trim());
    });
    choose(current);

    // The zoom line and the two scale bars, for a map `width` CSS pixels
    // across at `metres` of ground to the pixel. The kilometre bar falls back
    // to metres, and the mile bar to feet below a mile.
    function describe(zoom, metres, width) {
      if (!scale || !width) return;
      const ground = width * metres;
      const room = ground * SCALE_ROOM;
      const km = roundLength(room);
      const metric = km >= 1000
        ? length(km / 1000, "km", "kilometre", "kilometres")
        : length(km, "m", "metre", "metres");
      const miles = room / MILE;
      const [imperialMetres, imperial] = miles >= 1
        ? [roundLength(miles) * MILE, length(roundLength(miles), "mi", "mile", "miles")]
        : [roundLength(room / FOOT) * FOOT, length(roundLength(room / FOOT), "ft", "foot", "feet")];
      scale.style.setProperty("--rbt-km", (km / ground).toFixed(4));
      scale.style.setProperty("--rbt-mi", (imperialMetres / ground).toFixed(4));
      if (kmLabel) kmLabel.textContent = metric.label;
      if (miLabel) miLabel.textContent = imperial.label;
      bars?.setAttribute("aria-label", `Scale bars: ${metric.words} and ${imperial.words}`);
      if (zoomLine) zoomLine.textContent = `Zoom ${Math.round(zoom * 10) / 10} · ${scaleText(metres / CSS_PIXEL)}`;
    }

    // Until the map is live, the sheet shows a still image: STILL_WIDTH pixels
    // of map at the start view, scaled to the frame. Its scale follows the
    // frame's width; its zoom stays the one it was drawn at.
    const still = new ResizeObserver(() => {
      if (!document.contains(frame)) { still.disconnect(); return; }
      const width = frame.clientWidth;
      describe(start.zoom, (perPixel(start.lat, start.zoom) * STILL_WIDTH) / width, width);
    });
    still.observe(frame);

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

    // The sheet's margin: corner coordinates, the zoom line and the scale
    // bars, kept true to what the map shows.
    function margin(map) {
      const bounds = map.getBounds();
      const [north, south, west, east] = [bounds.getNorth(), bounds.getSouth(), bounds.getWest(), bounds.getEast()];
      const seconds = north - south < 0.05;
      const put = (key, la, lo) => { if (corners[key]) corners[key].textContent = corner(la, lo, seconds); };
      put("nw", north, west);
      put("ne", north, east);
      put("sw", south, west);
      put("se", south, east);

      const zoom = map.getZoom();
      describe(zoom, perPixel(map.getCenter().lat, zoom), map.getContainer().clientWidth);
    }

    function moved(map) {
      const centre = map.getCenter();
      view = { lng: centre.lng, lat: centre.lat, zoom: map.getZoom() };
      link();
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
      still.disconnect();
      figure.classList.add("rbt-sheet--live");
      frame.querySelectorAll("img").forEach(img => img.remove());
      explore.hidden = true;
      explore.textContent = "Explore the map";
      expand.hidden = false;
      map.on("move", () => margin(map));
      map.on("moveend", () => moved(map));
      margin(map);
      // The map opens at `home`, which a wide frame makes closer than the
      // start: the viewer link takes that view before the first move.
      moved(map);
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
