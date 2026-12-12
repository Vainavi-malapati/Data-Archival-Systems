// Applies the saved or preferred colour theme before first paint (classic script, loaded in <head>).
// Kept tiny and dependency-free; the interactive toggle lives in js/components/theme.js.
(function () {
  "use strict";
  var theme = null;
  try {
    theme = window.localStorage.getItem("archivaliq.theme");
  } catch (e) {
    theme = null;
  }
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.setAttribute("data-theme", theme);
})();
