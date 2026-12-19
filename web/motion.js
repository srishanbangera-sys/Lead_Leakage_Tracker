/* Relay · Progressive Motion & Theme Controller (offline, zero dependencies) */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("js-motion");

  var prefersReduced = false;
  try {
    prefersReduced = !!(
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  } catch (e) {}

  // Theme initialization & toggle
  var THEME_KEY = "relay-theme";
  function applyTheme(mode) {
    if (mode === "dark" || mode === "light") {
      root.setAttribute("data-theme", mode);
    } else {
      root.removeAttribute("data-theme");
    }
    var btn = document.getElementById("themeToggle");
    if (btn) {
      var effective =
        mode ||
        (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light");
      btn.setAttribute("aria-pressed", effective === "dark" ? "true" : "false");
      btn.setAttribute(
        "aria-label",
        effective === "dark" ? "Switch to light theme" : "Switch to dark theme"
      );
      btn.dataset.mode = effective;
    }
  }

  try {
    var saved = localStorage.getItem(THEME_KEY);
    if (saved === "dark" || saved === "light") {
      applyTheme(saved);
    } else {
      applyTheme(null);
    }
  } catch (e) {
    applyTheme(null);
  }

  var toggleBtn = document.getElementById("themeToggle");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      var current =
        root.getAttribute("data-theme") ||
        (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light");
      var next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (e) {}
    });
  }

  function updateScrollEffects() {
    var scrollTop = window.scrollY || document.documentElement.scrollTop || 0;
    var maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
    var progress = maxScroll > 0 ? Math.min(1, Math.max(0, scrollTop / maxScroll)) : 0;
    root.style.setProperty("--scroll-progress", progress.toFixed(4));

    if (!prefersReduced) {
      var parallax = Math.min(18, Math.max(0, Math.round(scrollTop * 0.08)));
      root.style.setProperty("--parallax-y", parallax + "px");
    } else {
      root.style.setProperty("--parallax-y", "0px");
    }

    var headers = document.querySelectorAll("header");
    for (var i = 0; i < headers.length; i++) {
      if (scrollTop > 10) {
        headers[i].setAttribute("data-scrolled", "1");
      } else {
        headers[i].removeAttribute("data-scrolled");
      }
    }
  }

  var ticking = false;
  window.addEventListener(
    "scroll",
    function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () {
        ticking = false;
        updateScrollEffects();
      });
    },
    { passive: true }
  );
  updateScrollEffects();

  var supportsViewTimeline = false;
  try {
    supportsViewTimeline = !!(
      window.CSS && window.CSS.supports && window.CSS.supports("animation-timeline", "view()")
    );
  } catch (e) {
    supportsViewTimeline = false;
  }

  function observeReveals() {
    var nodes = document.querySelectorAll(".reveal:not(.is-settled)");
    if (!nodes.length) return;

    if (prefersReduced || typeof window.IntersectionObserver !== "function") {
      for (var i = 0; i < nodes.length; i++) {
        nodes[i].classList.add("is-revealed", "is-settled");
      }
      return;
    }

    if (supportsViewTimeline) {
      // Let native CSS animation-timeline: view() animate on entry, then lock once well past threshold
      var settleObserver = new window.IntersectionObserver(
        function (entries, observer) {
          for (var i = 0; i < entries.length; i++) {
            var entry = entries[i];
            if (
              entry.isIntersecting &&
              (entry.intersectionRatio >= 0.45 || entry.boundingClientRect.top < window.innerHeight * 0.65)
            ) {
              entry.target.classList.add("is-settled");
              observer.unobserve(entry.target);
            }
          }
        },
        { threshold: [0.25, 0.5] }
      );
      for (var j = 0; j < nodes.length; j++) {
        if (!nodes[j].dataset.observed) {
          nodes[j].dataset.observed = "1";
          settleObserver.observe(nodes[j]);
        }
      }
      return;
    }

    var batchIdx = 0;
    var io = new window.IntersectionObserver(
      function (entries, observer) {
        for (var i = 0; i < entries.length; i++) {
          var entry = entries[i];
          if (entry.isIntersecting || entry.boundingClientRect.top < window.innerHeight) {
            var el = entry.target;
            var delay = Math.min(batchIdx * 70, 280);
            batchIdx += 1;
            el.style.setProperty("--reveal-delay", delay + "ms");
            el.classList.add("is-revealed", "is-settled");
            observer.unobserve(el);
          }
        }
      },
      { threshold: 0.08 }
    );
    for (var k = 0; k < nodes.length; k++) {
      if (!nodes[k].dataset.observed) {
        nodes[k].dataset.observed = "1";
        io.observe(nodes[k]);
      }
    }
  }

  observeReveals();

  function animateCount(el, from, to, duration) {
    if (!el) return;
    if (prefersReduced || from === to || !isFinite(from) || !isFinite(to)) {
      el.textContent = String(to);
      return;
    }
    var ms = Math.min(duration || 620, 900);
    var start = null;
    el.textContent = String(from);
    function step(ts) {
      if (start === null) start = ts;
      var t = Math.min(1, (ts - start) / ms);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = String(Math.round(from + (to - from) * eased));
      if (t < 1) {
        window.requestAnimationFrame(step);
      } else {
        el.textContent = String(to);
      }
    }
    window.requestAnimationFrame(step);
  }

  window.RelayMotion = {
    prefersReduced: prefersReduced,
    observeReveals: observeReveals,
    animateCount: animateCount,
  };
})();

