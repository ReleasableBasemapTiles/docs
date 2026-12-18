// Buttons for the controls that are form inputs. The theme's switches (light
// and dark, the menu and its sections, search and "on this page" on a narrow
// screen, the tabs in a page) are each a hidden checkbox or radio button that
// its label switches, and the feature guide's version menu is a <select>. A
// web isolation service that opens a site read-only refuses form inputs: seen
// on a .mil network on 2026-12-18, where a script-made button still worked.
//
// So this file lays a button over each of those labels and sets the input
// from the script, sending the "change" event the theme listens for, and it
// puts a menu of buttons in the place of the <select>. The inputs stay: the
// theme's styles and script read them. Without scripting nothing here runs,
// and the theme's labels work as they always have.
//
// The theme's instant navigation swaps pages without a reload, so this runs on
// each page through document$.
(() => {
  const SWITCH = "input[type=checkbox], input[type=radio]";

  // The checkbox or radio button that a label switches, if it has one.
  function control(label) {
    const input = label?.htmlFor ? document.getElementById(label.htmlFor) : null;
    return input?.matches(SWITCH) ? input : null;
  }

  // Setting .checked works on an input that refuses clicks, and "change" is
  // what the theme's script waits for.
  function set(input, on) {
    if (input.checked === on) return;
    input.checked = on;
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function press(input) {
    if (input.type !== "radio") {
      set(input, !input.checked);
      return;
    }
    set(input, true);
    if (!input.closest(".tabbed-set")) return;
    // A tab. The address takes its id, as the theme's link in the label does.
    history.replaceState({}, "", `#${input.id}`);
    // The theme switches the same-named tabs elsewhere on the page by clicking
    // their inputs, marking each label first. Where the click was refused the
    // mark is still there; the theme's handler takes it off when that tab is set.
    for (const label of document.querySelectorAll("label[data-md-switching]")) {
      const other = control(label);
      if (other && !other.checked) set(other, true);
    }
  }

  // One listener for every switch, ahead of the theme's own. The label's own
  // switching is cancelled, so a click never switches twice.
  document.addEventListener("click", event => {
    const label = event.target.closest?.("label[for]");
    const input = control(label);
    if (!input) return;
    // A link or button of the label's own keeps its click: the logo in the
    // menu's title, and the theme's link in a tab, which clicks the label itself.
    const own = event.target.closest("a[href], button:not(.rbt-press)");
    if (own && label.contains(own)) return;
    event.preventDefault();
    press(input);
  }, true);

  // The state is also kept in the checked attribute, so that a change of
  // state is a change to the document and not only to the input.
  function reflect(input) {
    const group = input.type === "radio" && input.name ? document.getElementsByName(input.name) : [input];
    for (const each of group) each.toggleAttribute("checked", each.checked);
  }
  document.addEventListener("change", event => {
    if (event.target.matches?.(SWITCH)) reflect(event.target);
  }, true);

  // The theme closes the menu when the page or the heading changes, by
  // clicking its input.
  function closeMenu() {
    const drawer = document.querySelector("[data-md-toggle=drawer]");
    if (drawer) set(drawer, false);
  }
  addEventListener("hashchange", closeMenu);

  // --- The feature guide's version menu ------------------------------------

  // guide.js builds a <select> in the header and listens for its "change".
  // The <select> stays, hidden, as what guide.js reads and sets; the buttons
  // set its value and send that event.
  function shut(menu) {
    menu.querySelector(".rbt-version-list").hidden = true;
    menu.querySelector(".rbt-version-open").setAttribute("aria-expanded", "false");
  }
  document.addEventListener("click", event => {
    for (const menu of document.querySelectorAll(".rbt-version-buttons")) {
      if (!menu.contains(event.target)) shut(menu);
    }
  });

  function versionMenu(select) {
    const label = select.closest("label") ?? select;
    const menu = document.createElement("div");
    menu.className = "rbt-version-menu rbt-version-buttons";

    const open = document.createElement("button");
    open.type = "button";
    open.className = "rbt-version-open";
    open.title = label.title;
    open.setAttribute("aria-expanded", "false");
    open.setAttribute("aria-controls", "rbt-version-list");

    const list = document.createElement("div");
    list.className = "rbt-version-list";
    list.id = "rbt-version-list";
    list.hidden = true;
    list.setAttribute("role", "group");
    list.setAttribute("aria-label", select.getAttribute("aria-label") ?? "Version");

    for (const option of select.options) {
      const pick = document.createElement("button");
      pick.type = "button";
      pick.value = option.value;
      pick.textContent = option.text;
      pick.addEventListener("click", () => {
        shut(menu);
        open.focus();
        if (select.value === option.value) return;
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        show(menu, select);
      });
      list.append(pick);
    }
    open.addEventListener("click", () => {
      list.hidden = !list.hidden;
      open.setAttribute("aria-expanded", String(!list.hidden));
    });
    menu.addEventListener("keydown", event => {
      if (event.key !== "Escape" || list.hidden) return;
      shut(menu);
      open.focus();
    });

    menu.append(open, list);
    label.hidden = true;
    label.after(menu);
    return menu;
  }

  // The buttons say what the <select> holds. guide.js sets it on every page.
  function show(menu, select) {
    menu.querySelector(".rbt-version-open").textContent = select.selectedOptions[0]?.text ?? "";
    for (const pick of menu.querySelectorAll(".rbt-version-list button")) {
      pick.setAttribute("aria-pressed", String(pick.value === select.value));
    }
  }

  function page() {
    for (const label of document.querySelectorAll("label[for]")) {
      if (!control(label) || label.querySelector(".rbt-press")) continue;
      // Not a tab stop and not announced: the keyboard and a screen reader
      // have the theme's own control. This is for the pointer.
      const button = document.createElement("button");
      button.type = "button";
      button.className = "rbt-press";
      button.tabIndex = -1;
      button.setAttribute("aria-hidden", "true");
      label.classList.add("rbt-switch"); // rbt.css fits the button to a label of this class
      label.append(button);
    }
    // The theme sets a remembered tab on its way in, with no "change".
    document.querySelectorAll(SWITCH).forEach(reflect);
    closeMenu();

    const select = document.querySelector("select.rbt-version");
    if (select) show(document.querySelector(".rbt-version-buttons") ?? versionMenu(select), select);
  }

  if (typeof document$ !== "undefined") document$.subscribe(page);
  else document.addEventListener("DOMContentLoaded", page);
})();
