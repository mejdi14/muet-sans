(function () {
  "use strict";

  var DEMO_DURATION = 15.5;
  var PALETTE_STEPS = 12;

  var DEMO_BEATS = [
    { id: "act1-solid",     time: 0.35,  label: "Act 1 — Opening solid ink" },
    { id: "act1-faded",     time: 2.10,  label: "Act 1 — Exhale faded (petits liaison solid)" },
    { id: "mut1-before",    time: 3.25,  label: "Act 2.1 — Les hommes (liaison s solid)" },
    { id: "mut1-after",     time: 4.95,  label: "Act 2.1 — Les héros (liaison s faded)" },
    { id: "mut2-before",    time: 5.85,  label: "Act 2.2 — Le président (noun -en solid)" },
    { id: "mut2-after",     time: 7.20,  label: "Act 2.2 — Ils président (3pl -ent faded)" },
    { id: "mut3-before",    time: 8.20,  label: "Act 2.3 — Six chats (x faded)" },
    { id: "mut3-after",     time: 9.60,  label: "Act 2.3 — Six amis (x restored)" },
    { id: "act3-selection", time: 11.30, label: "Act 3 — Plain text selection sweep" },
    { id: "act3-dark",      time: 12.25, label: "Act 3 — Native dark CPAL palette" },
    { id: "act4-colophon",  time: 14.80, label: "Act 4 — Muet Sans colophon" }
  ];

  var ACT1_TEXT = "Les petits enfants dorment déjà.";
  var ACT3_TEXT = "En automne, sept sculpteurs comptent vingt doigts d\u2019or.";
  var ACT4_WORDMARK = "Muet Sans";

  // Query parameters (?record=1, ?aspect=16x9|9x16, optional preview ?t=)
  var params = new URLSearchParams(window.location.search);
  var isRecordMode = params.get("record") === "1" || params.get("record") === "true";
  var currentAspect = params.get("aspect") === "9x16" ? "9x16" : "16x9";

  var root = document.documentElement;
  root.dataset.record = isRecordMode ? "1" : "0";
  root.dataset.aspect = currentAspect;

  // DOM references
  var stageEl = document.getElementById("stage");
  var phaseIndexEl = document.getElementById("phase-index");
  var phaseLabelEl = document.getElementById("phase-label");
  var folioTagEl = document.getElementById("folio-tag");
  var timelineFillEl = document.getElementById("timeline-fill");

  var selectionLayerEl = document.getElementById("selection-layer");
  var selectionRectEls = Array.prototype.slice.call(
    selectionLayerEl.querySelectorAll(".selection-rect")
  );
  var caretEl = document.getElementById("caret");

  var act1El = document.getElementById("act-1");
  var act1TextEl = document.getElementById("act1-text");

  var act2El = document.getElementById("act-2");
  var act2AnchorEl = document.getElementById("act2-anchor");
  var act2TextEl = document.getElementById("act2-text");
  var act2CaptionEl = document.getElementById("act2-caption");
  var mutPipEls = [
    document.getElementById("mut-pip-0"),
    document.getElementById("mut-pip-1"),
    document.getElementById("mut-pip-2")
  ];

  var act3El = document.getElementById("act-3");
  var act3TextEl = document.getElementById("act3-text");
  var act3MarginaliaEl = document.getElementById("act3-marginalia");
  var act3CaptionEl = document.getElementById("act3-caption");

  var act4El = document.getElementById("act-4");
  var act4WordmarkEl = document.getElementById("act4-wordmark");
  var act4MetaEl = document.getElementById("act4-meta");

  // Preview HUD elements
  var hudPlayEl = document.getElementById("hud-play");
  var hudScrubberEl = document.getElementById("hud-scrubber");
  var hudTimeEl = document.getElementById("hud-time");
  var hudAspectEl = document.getElementById("hud-aspect");

  // --------------------------------------------------------------------------
  // Pure math & easing helpers
  // --------------------------------------------------------------------------
  function clamp(value, min, max) {
    return value < min ? min : value > max ? max : value;
  }

  function norm(t, start, end) {
    if (end <= start) {
      return t >= end ? 1 : 0;
    }
    return clamp((t - start) / (end - start), 0, 1);
  }

  function easeInOutCubic(p) {
    var x = clamp(p, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function easeOutCubic(p) {
    var x = clamp(p, 0, 1);
    return 1 - Math.pow(1 - x, 3);
  }

  function easeInCubic(p) {
    var x = clamp(p, 0, 1);
    return x * x * x;
  }

  function paletteName(theme, easedProgress) {
    var step = Math.round(clamp(easedProgress, 0, 1) * PALETTE_STEPS);
    if (theme === "dark") {
      return step >= PALETTE_STEPS ? "--dark-muet" : "--dark-" + step;
    }
    return "--ink-" + step;
  }

  // Deterministic caret opacity: solid while actively typing/moving, gentle
  // editorial blink during static holds.
  function caretOpacity(t, isActiveTyping, holdStart) {
    if (isActiveTyping) {
      return 1;
    }
    var elapsed = Math.max(0, t - holdStart);
    if (elapsed < 0.35) {
      return 1;
    }
    var cycle = ((elapsed - 0.35) % 0.9) / 0.9;
    return cycle < 0.52 ? 1 : 0.14;
  }

  // --------------------------------------------------------------------------
  // Stage scaling (exact 1:1 when viewport matches logical canvas)
  // --------------------------------------------------------------------------
  function getLogicalSize() {
    return currentAspect === "9x16"
      ? { w: 1080, h: 1920 }
      : { w: 1920, h: 1080 };
  }

  var lastScaledVw = -1;
  var lastScaledVh = -1;
  var lastScaledAspect = "";

  function updateStageScale() {
    var size = getLogicalSize();
    var vw = window.innerWidth || size.w;
    var vh = window.innerHeight || size.h;
    if (vw === lastScaledVw && vh === lastScaledVh && currentAspect === lastScaledAspect) {
      return;
    }
    lastScaledVw = vw;
    lastScaledVh = vh;
    lastScaledAspect = currentAspect;
    var scale = Math.min(vw / size.w, vh / size.h);
    if (Math.abs(scale - 1) < 0.0005 && vw === size.w && vh === size.h) {
      stageEl.style.transform = "";
    } else {
      stageEl.style.transform = "scale(" + scale.toFixed(6) + ")";
    }
  }

  // --------------------------------------------------------------------------
  // Single-Text-Node updater (NEVER splits French strings into spans)
  // --------------------------------------------------------------------------
  function setSingleText(el, str) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || el.childNodes.length !== 1) {
      el.textContent = str;
      return el.firstChild;
    }
    if (node.nodeValue !== str) {
      node.nodeValue = str;
    }
    return node;
  }

  // --------------------------------------------------------------------------
  // Range-based Caret & Multi-Line Selection Measurement (zero DOM splitting)
  // --------------------------------------------------------------------------
  function getStageTransformScale() {
    var size = getLogicalSize();
    var stageRect = stageEl.getBoundingClientRect();
    return {
      rect: stageRect,
      sx: stageRect.width > 0 ? stageRect.width / size.w : 1,
      sy: stageRect.height > 0 ? stageRect.height / size.h : 1
    };
  }

  function hideSelection() {
    for (var i = 0; i < selectionRectEls.length; i++) {
      selectionRectEls[i].style.display = "none";
    }
  }

  function hideCaret() {
    caretEl.style.display = "none";
  }

  function renderSelectionRange(el, startFloat, endFloat, opacity) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || opacity <= 0.001) {
      hideSelection();
      return;
    }
    var text = node.nodeValue || "";
    var len = text.length;
    var s = clamp(startFloat, 0, len);
    var e = clamp(endFloat, s, len);
    if (len === 0 || e - s <= 0.001) {
      hideSelection();
      return;
    }

    var metrics = getStageTransformScale();
    var stageRect = metrics.rect;
    var sx = metrics.sx;
    var sy = metrics.sy;

    var startIdx = Math.floor(s);
    var endIdx = Math.floor(e);
    var endFrac = e - endIdx;

    var rawBoxes = [];
    var range = document.createRange();

    if (endIdx > startIdx) {
      range.setStart(node, startIdx);
      range.setEnd(node, endIdx);
      var fullRects = range.getClientRects();
      for (var i = 0; i < fullRects.length; i++) {
        var fr = fullRects[i];
        if (fr.width > 0.25 && fr.height > 0.25) {
          rawBoxes.push({
            x: (fr.left - stageRect.left) / sx,
            y: (fr.top - stageRect.top) / sy,
            w: fr.width / sx,
            h: fr.height / sy
          });
        }
      }
    }

    if (endFrac > 0.001 && endIdx < len) {
      range.setStart(node, endIdx);
      range.setEnd(node, endIdx + 1);
      var partRects = range.getClientRects();
      if (partRects.length > 0) {
        var pr = partRects[partRects.length - 1];
        if (pr.width > 0.25 && pr.height > 0.25) {
          rawBoxes.push({
            x: (pr.left - stageRect.left) / sx,
            y: (pr.top - stageRect.top) / sy,
            w: (pr.width / sx) * endFrac,
            h: pr.height / sy
          });
        }
      }
    }

    // Merge contiguous rects on the same visual line to eliminate seams
    var merged = [];
    for (var j = 0; j < rawBoxes.length; j++) {
      var box = rawBoxes[j];
      var last = merged.length > 0 ? merged[merged.length - 1] : null;
      if (last && Math.abs(last.y - box.y) < 8) {
        var right = Math.max(last.x + last.w, box.x + box.w);
        var bottom = Math.max(last.y + last.h, box.y + box.h);
        last.x = Math.min(last.x, box.x);
        last.y = Math.min(last.y, box.y);
        last.w = right - last.x;
        last.h = bottom - last.y;
      } else {
        merged.push({ x: box.x, y: box.y, w: box.w, h: box.h });
      }
    }

    for (var k = 0; k < selectionRectEls.length; k++) {
      var rectEl = selectionRectEls[k];
      if (k < merged.length) {
        var b = merged[k];
        var padX = 4;
        var padY = 2;
        rectEl.style.display = "block";
        rectEl.style.left = (b.x - padX).toFixed(2) + "px";
        rectEl.style.top = (b.y - padY).toFixed(2) + "px";
        rectEl.style.width = (b.w + padX * 2).toFixed(2) + "px";
        rectEl.style.height = (b.h + padY * 2).toFixed(2) + "px";
        rectEl.style.opacity = opacity.toFixed(3);
      } else {
        rectEl.style.display = "none";
      }
    }
  }

  function renderCaretAtOffset(el, offset, opacity) {
    var node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE || opacity <= 0.001) {
      hideCaret();
      return;
    }
    var text = node.nodeValue || "";
    var len = text.length;
    var pos = clamp(Math.round(offset), 0, len);

    var metrics = getStageTransformScale();
    var stageRect = metrics.rect;
    var sx = metrics.sx;
    var sy = metrics.sy;

    var range = document.createRange();
    var targetRect = null;
    var atRightEdge = true;

    if (pos > 0) {
      range.setStart(node, pos - 1);
      range.setEnd(node, pos);
      var prevRects = range.getClientRects();
      if (prevRects.length > 0) {
        targetRect = prevRects[prevRects.length - 1];
        atRightEdge = true;
      }
    } else if (len > 0) {
      range.setStart(node, 0);
      range.setEnd(node, 1);
      var firstRects = range.getClientRects();
      if (firstRects.length > 0) {
        targetRect = firstRects[0];
        atRightEdge = false;
      }
    }

    if (!targetRect || targetRect.height <= 0.25) {
      targetRect = el.getBoundingClientRect();
      atRightEdge = pos > 0;
    }

    var x = ((atRightEdge ? targetRect.right : targetRect.left) - stageRect.left) / sx;
    var y = (targetRect.top - stageRect.top) / sy;
    var h = targetRect.height / sy;

    var trimTop = h * 0.10;
    var caretHeight = h * 0.80;

    caretEl.style.display = "block";
    caretEl.style.left = (x + 2).toFixed(2) + "px";
    caretEl.style.top = (y + trimTop).toFixed(2) + "px";
    caretEl.style.height = caretHeight.toFixed(2) + "px";
    caretEl.style.opacity = opacity.toFixed(3);
  }

  // --------------------------------------------------------------------------
  // Act visibility helper (uses visibility + opacity, never display:none)
  // --------------------------------------------------------------------------
  function setActLayer(el, opacity, offsetY) {
    if (opacity <= 0.001) {
      el.style.visibility = "hidden";
      el.style.opacity = "0";
      el.style.transform = "translate3d(0, 0, 0)";
    } else {
      el.style.visibility = "visible";
      el.style.opacity = opacity.toFixed(4);
      el.style.transform = "translate3d(0, " + offsetY.toFixed(2) + "px, 0)";
    }
  }

  // --------------------------------------------------------------------------
  // Act 2 State Evaluator (2.80s – 10.20s)
  // --------------------------------------------------------------------------
  function computeAct2State(t) {
    // Mutation 1 (2.80s – 5.40s): Les hommes -> Les héros (Liaison -> h aspiré)
    if (t < 5.4) {
      var enter1 = easeOutCubic(norm(t, 2.80, 3.00));
      var exit1 = easeInCubic(norm(t, 5.20, 5.40));
      var alpha1 = enter1 * (1 - exit1);
      var y1 = (1 - enter1) * 12 - exit1 * 10;

      var text1 = "Les hommes";
      var caretPos1 = 10;
      var typing1 = false;
      var holdStart1 = 2.80;

      if (t >= 3.55 && t < 3.63) {
        text1 = "Les homme"; caretPos1 = 9; typing1 = true;
      } else if (t >= 3.63 && t < 3.71) {
        text1 = "Les homm"; caretPos1 = 8; typing1 = true;
      } else if (t >= 3.71 && t < 3.79) {
        text1 = "Les hom"; caretPos1 = 7; typing1 = true;
      } else if (t >= 3.79 && t < 3.87) {
        text1 = "Les ho"; caretPos1 = 6; typing1 = true;
      } else if (t >= 3.87 && t < 3.95) {
        text1 = "Les h"; caretPos1 = 5; typing1 = true;
      } else if (t >= 3.95 && t < 4.13) {
        text1 = "Les "; caretPos1 = 4; typing1 = true;
      } else if (t >= 4.13 && t < 4.23) {
        text1 = "Les h"; caretPos1 = 5; typing1 = true;
      } else if (t >= 4.23 && t < 4.33) {
        text1 = "Les h\u00e9"; caretPos1 = 6; typing1 = true;
      } else if (t >= 4.33 && t < 4.43) {
        text1 = "Les h\u00e9r"; caretPos1 = 7; typing1 = true;
      } else if (t >= 4.43 && t < 4.67) {
        // Intentional 0.24s pause right before final 's' so viewer tracks 'Les'
        text1 = "Les h\u00e9ro"; caretPos1 = 8; typing1 = true;
      } else if (t >= 4.67) {
        text1 = "Les h\u00e9ros"; caretPos1 = 9; typing1 = false; holdStart1 = 4.67;
      }

      return {
        mutIndex: 0,
        caption: "Liaison \u2192 h aspir\u00e9",
        text: text1,
        opacity: alpha1,
        offsetY: y1,
        selStart: 0,
        selEnd: 0,
        selOpacity: 0,
        caretPos: caretPos1,
        caretAlpha: alpha1 * caretOpacity(t, typing1, holdStart1)
      };
    }

    // Mutation 2 (5.40s – 7.80s): Le président -> Ils président (Noun -> 3pl verb)
    if (t < 7.8) {
      var enter2 = easeOutCubic(norm(t, 5.40, 5.58));
      var exit2 = easeInCubic(norm(t, 7.60, 7.80));
      var alpha2 = enter2 * (1 - exit2);
      var y2 = (1 - enter2) * 12 - exit2 * 10;

      var text2 = "Le pr\u00e9sident";
      var selStart2 = 0;
      var selEnd2 = 0;
      var selAlpha2 = 0;
      var caretPos2 = 2;
      var showCaret2 = true;
      var typing2 = false;
      var holdStart2 = 5.40;

      if (t >= 6.08 && t < 6.42) {
        // Sweep selection wash across "Le" [0, 2]
        var sweep2 = easeOutCubic(norm(t, 6.08, 6.24));
        selStart2 = 0;
        selEnd2 = 2 * sweep2;
        selAlpha2 = alpha2;
        showCaret2 = false;
      } else if (t >= 6.42 && t < 6.55) {
        text2 = "I pr\u00e9sident";
        caretPos2 = 1;
        typing2 = true;
      } else if (t >= 6.55 && t < 6.79) {
        // Intentional 0.24s pause on "Il président" right before final 's'
        text2 = "Il pr\u00e9sident";
        caretPos2 = 2;
        typing2 = true;
      } else if (t >= 6.79) {
        text2 = "Ils pr\u00e9sident";
        caretPos2 = 3;
        typing2 = false;
        holdStart2 = 6.79;
      }

      return {
        mutIndex: 1,
        caption: "Noun \u2192 3pl verb",
        text: text2,
        opacity: alpha2,
        offsetY: y2,
        selStart: selStart2,
        selEnd: selEnd2,
        selOpacity: selAlpha2,
        caretPos: caretPos2,
        caretAlpha: showCaret2 ? alpha2 * caretOpacity(t, typing2, holdStart2) : 0
      };
    }

    // Mutation 3 (7.80s – 10.20s): Six chats -> Six amis (Consonant -> vowel liaison)
    var enter3 = easeOutCubic(norm(t, 7.80, 7.98));
    var exit3 = easeInCubic(norm(t, 9.98, 10.20));
    var alpha3 = enter3 * (1 - exit3);
    var y3 = (1 - enter3) * 12 - exit3 * 10;

    var text3 = "Six chats";
    var selStart3 = 0;
    var selEnd3 = 0;
    var selAlpha3 = 0;
    var caretPos3 = 9;
    var showCaret3 = true;
    var typing3 = false;
    var holdStart3 = 7.80;

    if (t >= 8.48 && t < 8.84) {
      // Sweep selection wash across "chats" [4, 9]
      var sweep3 = easeOutCubic(norm(t, 8.48, 8.66));
      selStart3 = 4;
      selEnd3 = 4 + 5 * sweep3;
      selAlpha3 = alpha3;
      showCaret3 = false;
    } else if (t >= 8.84 && t < 8.98) {
      // Typing 'a' wakes up 'x' in "Six" immediately!
      text3 = "Six a";
      caretPos3 = 5;
      typing3 = true;
    } else if (t >= 8.98 && t < 9.10) {
      text3 = "Six am";
      caretPos3 = 6;
      typing3 = true;
    } else if (t >= 9.10 && t < 9.22) {
      text3 = "Six ami";
      caretPos3 = 7;
      typing3 = true;
    } else if (t >= 9.22) {
      text3 = "Six amis";
      caretPos3 = 8;
      typing3 = false;
      holdStart3 = 9.22;
    }

    return {
      mutIndex: 2,
      caption: "Consonant \u2192 vowel liaison",
      text: text3,
      opacity: alpha3,
      offsetY: y3,
      selStart: selStart3,
      selEnd: selEnd3,
      selOpacity: selAlpha3,
      caretPos: caretPos3,
      caretAlpha: showCaret3 ? alpha3 * caretOpacity(t, typing3, holdStart3) : 0
    };
  }

  // --------------------------------------------------------------------------
  // Master Deterministic Frame Renderer: window.__recordFrame(t)
  // --------------------------------------------------------------------------
  function recordFrame(rawTime) {
    updateStageScale();
    var t = typeof rawTime === "number" && isFinite(rawTime)
      ? clamp(rawTime, 0, DEMO_DURATION)
      : 0;

    // 1. Timeline progress hairline
    var progress = DEMO_DURATION > 0 ? t / DEMO_DURATION : 0;
    timelineFillEl.style.transform = "scaleX(" + progress.toFixed(6) + ")";

    // 2. Theme state (Act 3b 11.60s–13.00s uses native dark CPAL palette)
    var isDark = t >= 11.60 && t < 13.00;
    root.dataset.theme = isDark ? "dark" : "light";

    // 3. Determine active act & update top editorial header
    var activeAct = 1;
    if (t < 2.80) {
      activeAct = 1;
      phaseIndexEl.textContent = "01 / 04";
      phaseLabelEl.textContent = "EXHALE";
      folioTagEl.style.opacity = "1";
    } else if (t < 10.20) {
      activeAct = 2;
      phaseIndexEl.textContent = "02 / 04";
      phaseLabelEl.textContent = "CONTEXT";
      folioTagEl.style.opacity = "1";
    } else if (t < 13.00) {
      activeAct = 3;
      phaseIndexEl.textContent = "03 / 04";
      phaseLabelEl.textContent = "PLAIN TEXT";
      folioTagEl.style.opacity = "1";
    } else {
      activeAct = 4;
      phaseIndexEl.textContent = "04 / 04";
      phaseLabelEl.textContent = "MUET SANS";
      folioTagEl.style.opacity = (1 - easeOutCubic(norm(t, 13.00, 13.30))).toFixed(3);
    }

    // Reset overlays before rendering active act
    hideSelection();
    hideCaret();

    // --- ACT 1 (0.00s – 2.80s): Exhale ---
    if (activeAct === 1) {
      setSingleText(act1TextEl, ACT1_TEXT);
      var exhaleP = easeInOutCubic(norm(t, 0.75, 1.65));
      act1TextEl.style.fontPalette = paletteName("light", exhaleP);

      var exit1 = easeInCubic(norm(t, 2.55, 2.80));
      setActLayer(act1El, 1 - exit1, -exit1 * 10);
      setActLayer(act2El, 0, 0);
      setActLayer(act3El, 0, 0);
      setActLayer(act4El, 0, 0);
      return;
    }

    // --- ACT 2 (2.80s – 10.20s): Living Context ---
    if (activeAct === 2) {
      var st = computeAct2State(t);
      act2AnchorEl.dataset.mut = String(st.mutIndex);
      setSingleText(act2TextEl, st.text);
      act2TextEl.style.fontPalette = "--ink-12";
      act2CaptionEl.textContent = st.caption;

      for (var p = 0; p < mutPipEls.length; p++) {
        mutPipEls[p].dataset.active = p === st.mutIndex ? "true" : "false";
      }

      setActLayer(act1El, 0, 0);
      setActLayer(act2El, st.opacity, st.offsetY);
      setActLayer(act3El, 0, 0);
      setActLayer(act4El, 0, 0);

      // Measure Range after act2El is visible and text/transform are committed
      if (st.selOpacity > 0.001 && st.selEnd > st.selStart) {
        renderSelectionRange(act2TextEl, st.selStart, st.selEnd, st.selOpacity);
      }
      if (st.caretAlpha > 0.001) {
        renderCaretAtOffset(act2TextEl, st.caretPos, st.caretAlpha);
      }
      return;
    }

    // --- ACT 3 (10.20s – 13.00s): Plain Text & Native Dark Palette ---
    if (activeAct === 3) {
      setSingleText(act3TextEl, ACT3_TEXT);
      act3TextEl.style.fontPalette = isDark ? "--dark-muet" : "--ink-12";

      var enter3 = easeOutCubic(norm(t, 10.20, 10.42));
      var exit3 = easeInCubic(norm(t, 12.78, 13.00));
      var alpha3 = enter3 * (1 - exit3);
      var y3 = (1 - enter3) * 10 - exit3 * 8;

      if (isDark) {
        act3CaptionEl.textContent = "Native light & dark CPAL palettes";
        var darkCapIn = easeOutCubic(norm(t, 11.60, 11.78));
        act3MarginaliaEl.style.opacity = darkCapIn.toFixed(3);
      } else {
        act3CaptionEl.textContent = "Plain selectable text \u00b7 Zero JavaScript spans";
        var lightCapIn = easeOutCubic(norm(t, 10.32, 10.55));
        act3MarginaliaEl.style.opacity = lightCapIn.toFixed(3);
      }

      setActLayer(act1El, 0, 0);
      setActLayer(act2El, 0, 0);
      setActLayer(act3El, alpha3, y3);
      setActLayer(act4El, 0, 0);

      // 10.55s–11.60s: smooth horizontal text-selection highlight sweep across unbroken text node
      if (!isDark && t >= 10.55 && t < 11.60) {
        var sweepP = easeInOutCubic(norm(t, 10.55, 11.28));
        var releaseFade = 1 - easeInCubic(norm(t, 11.48, 11.60));
        var selEnd = sweepP * ACT3_TEXT.length;
        renderSelectionRange(act3TextEl, 0, selEnd, alpha3 * releaseFade);
      }
      return;
    }

    // --- ACT 4 (13.00s – 15.50s): Editorial Colophon ---
    setSingleText(act4WordmarkEl, ACT4_WORDMARK);
    var enter4 = easeOutCubic(norm(t, 13.00, 13.26));
    var exhale4 = easeInOutCubic(norm(t, 13.45, 14.10));
    var metaIn4 = easeOutCubic(norm(t, 13.55, 13.98));

    act4WordmarkEl.style.fontPalette = paletteName("light", exhale4);
    act4MetaEl.style.opacity = metaIn4.toFixed(4);
    act4MetaEl.style.transform =
      "translate3d(0, " + ((1 - metaIn4) * 10).toFixed(2) + "px, 0)";

    setActLayer(act1El, 0, 0);
    setActLayer(act2El, 0, 0);
    setActLayer(act3El, 0, 0);
    setActLayer(act4El, enter4, (1 - enter4) * 10);
  }

  // --------------------------------------------------------------------------
  // Interactive Preview Loop (only active when ?record=1 is NOT set)
  // --------------------------------------------------------------------------
  var previewPlaying = true;
  var previewTime = 0;
  var lastPerfNow = null;

  function syncHud(t) {
    if (hudScrubberEl) {
      hudScrubberEl.value = t.toFixed(2);
    }
    if (hudTimeEl) {
      hudTimeEl.textContent = (t < 10 ? "0" : "") + t.toFixed(2) + "s";
    }
    if (hudPlayEl) {
      hudPlayEl.textContent = previewPlaying ? "Pause" : "Play";
      hudPlayEl.setAttribute(
        "aria-label",
        previewPlaying ? "Pause playback" : "Play playback"
      );
    }
    if (hudAspectEl) {
      hudAspectEl.textContent = currentAspect === "16x9" ? "9:16" : "16:9";
    }
  }

  function previewTick(now) {
    if (previewPlaying) {
      if (lastPerfNow !== null) {
        var dt = Math.min(0.1, Math.max(0, (now - lastPerfNow) / 1000));
        previewTime = (previewTime + dt) % DEMO_DURATION;
      }
      lastPerfNow = now;
      recordFrame(previewTime);
      syncHud(previewTime);
    } else {
      lastPerfNow = null;
    }
    window.requestAnimationFrame(previewTick);
  }

  function bindPreviewControls() {
    if (isRecordMode) {
      return;
    }
    var initialParamT = params.get("t");
    if (initialParamT !== null && isFinite(Number(initialParamT))) {
      previewTime = clamp(Number(initialParamT), 0, DEMO_DURATION);
      previewPlaying = false;
    }

    if (hudPlayEl) {
      hudPlayEl.addEventListener("click", function () {
        previewPlaying = !previewPlaying;
        lastPerfNow = null;
        syncHud(previewTime);
      });
    }

    if (hudScrubberEl) {
      hudScrubberEl.max = String(DEMO_DURATION);
      hudScrubberEl.addEventListener("input", function () {
        previewPlaying = false;
        previewTime = clamp(Number(hudScrubberEl.value), 0, DEMO_DURATION);
        recordFrame(previewTime);
        syncHud(previewTime);
      });
    }

    if (hudAspectEl) {
      hudAspectEl.addEventListener("click", function () {
        currentAspect = currentAspect === "16x9" ? "9x16" : "16x9";
        root.dataset.aspect = currentAspect;
        updateStageScale();
        recordFrame(previewTime);
        syncHud(previewTime);
      });
    }

    window.addEventListener("keydown", function (event) {
      if (event.code === "Space") {
        event.preventDefault();
        previewPlaying = !previewPlaying;
        lastPerfNow = null;
        syncHud(previewTime);
      }
    });

    syncHud(previewTime);
  }

  window.addEventListener("resize", function () {
    updateStageScale();
    if (!isRecordMode) {
      recordFrame(previewTime);
    }
  });

  // --------------------------------------------------------------------------
  // Expose D2 Capture Contract on window
  // --------------------------------------------------------------------------
  window.__DEMO_DURATION = DEMO_DURATION;
  window.__DEMO_BEATS = DEMO_BEATS;
  window.__ready = false;
  window.__recordFrame = recordFrame;

  // --------------------------------------------------------------------------
  // Initialization: wait for Muet Sans font load, paint frame 0, set __ready
  // --------------------------------------------------------------------------
  function init() {
    updateStageScale();
    bindPreviewControls();
    recordFrame(isRecordMode ? 0 : previewTime);

    var fontReadyPromise;
    if (document.fonts && typeof document.fonts.load === "function") {
      fontReadyPromise = Promise.all([
        document.fonts.load('400 72px "Muet Sans"', ACT1_TEXT + ACT3_TEXT + ACT4_WORDMARK),
        document.fonts.ready
      ]).catch(function () {
        return null;
      });
    } else if (document.fonts && document.fonts.ready) {
      fontReadyPromise = document.fonts.ready.catch(function () {
        return null;
      });
    } else {
      fontReadyPromise = Promise.resolve();
    }

    fontReadyPromise.then(function () {
      updateStageScale();
      recordFrame(isRecordMode ? 0 : previewTime);
      // Force layout commit so Range metrics and loaded glyphs are fully settled
      void stageEl.offsetHeight;
      window.__ready = true;
      if (!isRecordMode) {
        syncHud(previewTime);
        window.requestAnimationFrame(previewTick);
      }
    });
  }

  init();
})();
