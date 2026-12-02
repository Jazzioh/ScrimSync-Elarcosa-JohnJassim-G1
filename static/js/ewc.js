document.addEventListener("DOMContentLoaded", () => {
  // 1. Highlight ONLY the single best-matching navigation link
  const currentPath = window.location.pathname;
  let bestLink = null;
  let bestLen = -1;

  document.querySelectorAll(".ewc-nav-link").forEach((link) => {
    const href = link.getAttribute("href");
    if (!href) return;
    const isExact = currentPath === href;
    const isSubPath = href !== "/" && href !== "/scrims/" && currentPath.startsWith(href);
    if ((isExact || isSubPath) && href.length > bestLen) {
      bestLink = link;
      bestLen = href.length;
    }
  });
  if (bestLink) bestLink.classList.add("active");

  // 2. Dismissible broadcast alerts + auto-fade after 6s
  document.querySelectorAll(".ewc-alert").forEach((alertEl) => {
    const closeBtn = alertEl.querySelector(".ewc-alert-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => alertEl.remove());
    }
    setTimeout(() => {
      alertEl.style.transition = "opacity 0.4s ease";
      alertEl.style.opacity = "0";
      setTimeout(() => alertEl.remove(), 420);
    }, 6000);
  });

  // 3. Instant live search filter on cards with [data-ewc-filter-item]
  const liveSearch = document.querySelector("[data-ewc-live-search]");
  if (liveSearch) {
    liveSearch.addEventListener("input", (e) => {
      const term = e.target.value.trim().toLowerCase();
      document.querySelectorAll("[data-ewc-filter-item]").forEach((card) => {
        const text = card.textContent.toLowerCase();
        card.style.display = text.includes(term) ? "" : "none";
      });
    });
  }

  // 4. Live kickoff countdown badges ([data-countdown])
  const updateCountdowns = () => {
    const now = Date.now();
    document.querySelectorAll("[data-countdown]").forEach((el) => {
      const target = Date.parse(el.getAttribute("data-countdown"));
      if (Number.isNaN(target)) return;
      const diff = target - now;
      if (diff <= 0) {
        el.textContent = "LIVE / STARTED";
        return;
      }
      const hrs = Math.floor(diff / 3600000);
      const mins = Math.floor((diff % 3600000) / 60000);
      el.textContent = hrs > 24 ? `T-${Math.floor(hrs / 24)}D ${hrs % 24}H` : `T-${hrs}H ${mins}M`;
    });
  };
  updateCountdowns();
  setInterval(updateCountdowns, 30000);
});
