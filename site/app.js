(function () {
  "use strict";

  var THEME_STORAGE_KEY = "muet-sans-theme";
  var REVEAL_DELAY_MS = 250;

  var root = document.documentElement;
  var specimen = document.getElementById("specimen");
  var fadeToggle = document.getElementById("fade-toggle");
  var compareToggle = document.getElementById("compare-toggle");
  var comparePanel = document.getElementById("compare-panel");
  var comparePlain = document.getElementById("compare-plain");
  var compareMuet = document.getElementById("compare-muet");
  var sizeSlider = document.getElementById("size-slider");
  var sizeOutput = document.getElementById("size-output");
  var themeToggle = document.getElementById("theme-toggle");
  var copyButton = document.getElementById("copy-css");
  var cssSnippet = document.getElementById("css-snippet");
  var depthButtons = Array.prototype.slice.call(
    document.querySelectorAll(".seg-button[data-depth]")
  );
  var exampleButtons = Array.prototype.slice.call(
    document.querySelectorAll(".example-chip[data-example]")
  );

  var revealTimer = null;
  var copyResetTimer = null;

  function cancelOpeningReveal() {
    if (revealTimer !== null) {
      window.clearTimeout(revealTimer);
      revealTimer = null;
    }
    if (root.dataset.reveal) {
      delete root.dataset.reveal;
    }
  }

  function resizeSpecimen() {
    if (!specimen) {
      return;
    }
    specimen.style.height = "auto";
    specimen.style.height = specimen.scrollHeight + "px";
  }

  function setSpecimenSize(px) {
    var clamped = Math.max(24, Math.min(88, Math.round(px)));
    root.style.setProperty("--specimen-size", clamped + "px");
    if (sizeSlider) {
      sizeSlider.value = String(clamped);
    }
    if (sizeOutput) {
      sizeOutput.value = clamped + "px";
      sizeOutput.textContent = clamped + "px";
    }
    resizeSpecimen();
  }

  function syncCompare() {
    if (!specimen || !comparePlain || !compareMuet) {
      return;
    }
    var text = specimen.value;
    comparePlain.textContent = text;
    compareMuet.textContent = text;
  }

  function syncExampleSelection() {
    if (!specimen) {
      return;
    }
    var current = specimen.value;
    exampleButtons.forEach(function (button) {
      var isMatch = button.getAttribute("data-example") === current;
      button.setAttribute("aria-pressed", isMatch ? "true" : "false");
    });
  }

  function setTheme(theme) {
    var next = theme === "dark" ? "dark" : "light";
    root.dataset.theme = next;
    if (themeToggle) {
      var isDark = next === "dark";
      themeToggle.textContent = isDark ? "Light" : "Dark";
      themeToggle.setAttribute("aria-pressed", isDark ? "true" : "false");
      themeToggle.setAttribute(
        "aria-label",
        isDark ? "Switch to light theme" : "Switch to dark theme"
      );
    }
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch (err) {
      // Ignore storage errors in private or restricted contexts.
    }
  }

  function setFaded(enabled) {
    cancelOpeningReveal();
    root.dataset.faded = enabled ? "true" : "false";
    if (fadeToggle) {
      fadeToggle.checked = Boolean(enabled);
    }
  }

  function setDepth(depth) {
    var allowed = depth === "soft" || depth === "ghost" ? depth : "std";
    root.dataset.depth = allowed;
    depthButtons.forEach(function (button) {
      var active = button.getAttribute("data-depth") === allowed;
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (root.dataset.faded === "false") {
      setFaded(true);
    } else {
      cancelOpeningReveal();
    }
  }

  function toggleCompare() {
    if (!compareToggle || !comparePanel) {
      return;
    }
    var expanded = compareToggle.getAttribute("aria-expanded") === "true";
    var next = !expanded;
    compareToggle.setAttribute("aria-expanded", next ? "true" : "false");
    comparePanel.hidden = !next;
    if (next) {
      syncCompare();
    }
  }

  function copyWithFallback(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var helper = document.createElement("textarea");
      helper.value = text;
      helper.setAttribute("readonly", "");
      helper.style.position = "fixed";
      helper.style.left = "-9999px";
      document.body.appendChild(helper);
      helper.select();
      try {
        var ok = document.execCommand("copy");
        document.body.removeChild(helper);
        if (ok) {
          resolve();
        } else {
          reject(new Error("Copy command failed"));
        }
      } catch (err) {
        document.body.removeChild(helper);
        reject(err);
      }
    });
  }

  function handleCopyCss() {
    if (!copyButton || !cssSnippet) {
      return;
    }
    copyWithFallback(cssSnippet.textContent || "")
      .then(function () {
        if (copyResetTimer !== null) {
          window.clearTimeout(copyResetTimer);
        }
        copyButton.textContent = "Copied";
        copyButton.dataset.copied = "true";
        copyResetTimer = window.setTimeout(function () {
          copyButton.textContent = "Copy CSS";
          delete copyButton.dataset.copied;
          copyResetTimer = null;
        }, 2000);
      })
      .catch(function () {
        copyButton.textContent = "Select snippet";
      });
  }

  // Initialize theme control text from the current theme attribute
  setTheme(root.dataset.theme === "dark" ? "dark" : "light");

  // Match initial specimen font size to viewport width so mobile fits comfortably
  var initialSize = window.innerWidth < 640 ? 32 : 52;
  setSpecimenSize(initialSize);

  // Event bindings
  if (specimen) {
    specimen.addEventListener("input", function () {
      resizeSpecimen();
      syncExampleSelection();
      if (comparePanel && !comparePanel.hidden) {
        syncCompare();
      }
    });
  }

  if (fadeToggle) {
    fadeToggle.addEventListener("change", function () {
      setFaded(fadeToggle.checked);
    });
  }

  if (compareToggle) {
    compareToggle.addEventListener("click", toggleCompare);
  }

  if (sizeSlider) {
    sizeSlider.addEventListener("input", function () {
      setSpecimenSize(Number(sizeSlider.value));
    });
  }

  if (themeToggle) {
    themeToggle.addEventListener("click", function () {
      setTheme(root.dataset.theme === "dark" ? "light" : "dark");
    });
  }

  depthButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      setDepth(button.getAttribute("data-depth"));
    });
  });

  exampleButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      if (!specimen) {
        return;
      }
      var sentence = button.getAttribute("data-example") || "";
      specimen.value = sentence;
      resizeSpecimen();
      syncExampleSelection();
      syncCompare();
    });
  });

  if (copyButton) {
    copyButton.addEventListener("click", handleCopyCss);
  }

  window.addEventListener("resize", resizeSpecimen);

  syncCompare();

  // Opening reveal: hold full solid ink briefly after the web font loads,
  // then transition natively via font-palette to the faded standard palette.
  var prefersReducedMotion =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function scheduleOpeningReveal() {
    if (prefersReducedMotion || root.dataset.reveal !== "hold") {
      cancelOpeningReveal();
      return;
    }
    revealTimer = window.setTimeout(function () {
      window.requestAnimationFrame(function () {
        cancelOpeningReveal();
      });
    }, REVEAL_DELAY_MS);
  }

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(function () {
      resizeSpecimen();
      scheduleOpeningReveal();
    });
  } else {
    scheduleOpeningReveal();
  }
})();
