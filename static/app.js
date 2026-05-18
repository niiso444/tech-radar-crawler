/* ═══════════════════════════════════════════════════════════════
   GH Trending — Client-side interactivity
   ═══════════════════════════════════════════════════════════════ */

(function () {
  /* ── Dark Mode Toggle ──────────────────────────── */

  var darkToggle = document.getElementById("darkToggle");
  if (darkToggle) {
    var prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
    var stored = localStorage.getItem("gh-trending-theme");
    var isDark = stored === "dark" || (!stored && prefersDark.matches);

    function applyDark(on) {
      document.documentElement.classList.toggle("dark", on);
      darkToggle.textContent = on ? "☀" : "🌙";
    }

    applyDark(isDark);

    darkToggle.addEventListener("click", function () {
      isDark = !isDark;
      applyDark(isDark);
      localStorage.setItem("gh-trending-theme", isDark ? "dark" : "light");
    });

    prefersDark.addEventListener("change", function (e) {
      if (!localStorage.getItem("gh-trending-theme")) {
        isDark = e.matches;
        applyDark(isDark);
      }
    });
  }

  /* ── Client-side Search ────────────────────────── */

  var searchInput = document.getElementById("repoSearch");
  if (searchInput) {
    searchInput.addEventListener("input", function () {
      var query = this.value.toLowerCase().trim();
      var cards = document.querySelectorAll(".repo-card");
      var visible = 0;
      cards.forEach(function (card) {
        var text = (card.getAttribute("data-search-text") || "").toLowerCase();
        var match = !query || text.indexOf(query) !== -1;
        card.style.display = match ? "" : "none";
        if (match) visible++;
      });

      var emptyMsg = document.getElementById("searchEmpty");
      if (emptyMsg) {
        emptyMsg.style.display = visible === 0 ? "" : "none";
      }
    });
  }

  /* ── Language Tab Filter ───────────────────────── */

  var langTabs = document.querySelectorAll(".lang-tab[data-lang]");
  if (langTabs.length) {
    langTabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        var lang = this.getAttribute("data-lang");

        langTabs.forEach(function (t) { t.classList.remove("active"); });
        this.classList.add("active");

        var cards = document.querySelectorAll(".repo-card");
        cards.forEach(function (card) {
          if (!lang || card.getAttribute("data-language") === lang) {
            card.style.display = "";
          } else {
            card.style.display = "none";
          }
        });

        if (searchInput) searchInput.value = "";
        var emptyMsg = document.getElementById("searchEmpty");
        if (emptyMsg) emptyMsg.style.display = "none";
      });
    });
  }
})();
