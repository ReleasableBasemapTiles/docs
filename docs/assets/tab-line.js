// The line under the chosen tab, measured again when a font arrives. The
// theme draws that line from --md-indicator-x and --md-indicator-width, which
// its script sets on each tab set from the chosen label's offsetLeft and
// offsetWidth. It measures when a tab is chosen and when the tab set changes
// size or comes into view, but not when a label does. The typefaces are
// served with font-display: swap, so a label measured in the fallback font
// narrows when IBM Plex Sans arrives, and the line stayed about 5px too wide
// until the reader pressed a tab.
//
// So this file sets the same two properties, the way the theme does, each
// time fonts finish loading. The theme's own measurements write over them as
// before.
//
// The theme's instant navigation swaps pages without a reload, so this runs on
// each page through document$.
(() => {
  if (!document.fonts) return;

  function measure() {
    for (const set of document.querySelectorAll(".tabbed-set")) {
      const label = set.querySelector(":scope > input:checked")?.labels[0];
      if (!label) continue;
      set.style.setProperty("--md-indicator-x", `${label.offsetLeft}px`);
      set.style.setProperty("--md-indicator-width", `${label.offsetWidth}px`);
    }
  }

  // A font that arrives while a page is open, and one already on its way
  // when a page opens.
  document.fonts.addEventListener("loadingdone", measure);
  const page = () => document.fonts.ready.then(measure);

  if (typeof document$ !== "undefined") document$.subscribe(page);
  else document.addEventListener("DOMContentLoaded", page);
})();
