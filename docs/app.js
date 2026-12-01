(() => {
  const HISTORY_URL = "./data/history.json";

  const state = {
    history: null,
    cruises: [],
    companyFilter: "all", // "all" | "costa" | "msc"
    monthFilter: "all", // "all" | "2027-07" | "2027-09"
    selectedId: null,
    rangeDays: "all", // "all" | "90" | "30" | "7"
    visibleSeries: {
      interior: true,
      exterior: true,
      balcony: true,
      suite: false,
    },
    chart: null,
  };

  const els = {
    lastUpdated: document.getElementById("last-updated"),
    errorBanner: document.getElementById("error-banner"),
    infoBanner: document.getElementById("info-banner"),
    companyFilter: document.getElementById("company-filter"),
    monthFilter: document.getElementById("month-filter"),
    cruiseSelect: document.getElementById("cruise-select"),
    cabinToggles: document.getElementById("cabin-toggles"),
    chartTitle: document.getElementById("chart-title"),
    chartSubtitle: document.getElementById("chart-subtitle"),
    historyTitle: document.getElementById("history-title"),
    summaryBody: document.querySelector("#summary-table tbody"),
    historyBody: document.querySelector("#history-table tbody"),
    kpiCurrent: document.getElementById("kpi-current"),
    kpiCurrentSub: document.getElementById("kpi-current-sub"),
    kpiMinMax: document.getElementById("kpi-minmax"),
    kpiAvg: document.getElementById("kpi-avg"),
    kpiDays: document.getElementById("kpi-days"),
    kpiDaysSub: document.getElementById("kpi-days-sub"),
  };

  function fmtEur(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return new Intl.NumberFormat("it-IT", {
      style: "currency",
      currency: "EUR",
      maximumFractionDigits: 0,
    }).format(Number(val));
  }

  function fmtDate(isoDate) {
    if (!isoDate) return "—";
    const parts = String(isoDate).split("-");
    if (parts.length !== 3) return isoDate;
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function filterByRange(snapshots) {
    if (state.rangeDays === "all") return snapshots;
    const days = Number(state.rangeDays);
    if (!days || !snapshots.length) return snapshots;
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - days);
    const cutoffStr = cutoff.toISOString().slice(0, 10);
    return snapshots.filter((s) => s.date >= cutoffStr);
  }

  function computeStats(cruise) {
    const valid = (cruise.snapshots || []).filter(
      (s) => s.status === "ok" && s.price_eur !== null && s.price_eur !== undefined
    );
    if (!valid.length) {
      return {
        latest: (cruise.snapshots || [])[cruise.snapshots.length - 1] || null,
        count: (cruise.snapshots || []).length,
        validCount: 0,
        current: null,
        min: null,
        max: null,
        avg: null,
        deltaEur: null,
        deltaPct: null,
      };
    }
    const prices = valid.map((s) => Number(s.price_eur));
    const first = prices[0];
    const current = prices[prices.length - 1];
    const min = Math.min(...prices);
    const max = Math.max(...prices);
    const avg = prices.reduce((a, b) => a + b, 0) / prices.length;
    const deltaEur = current - first;
    const deltaPct = first > 0 ? (deltaEur / first) * 100 : 0;
    return {
      latest: valid[valid.length - 1],
      count: cruise.snapshots.length,
      validCount: valid.length,
      current,
      min,
      max,
      avg,
      deltaEur,
      deltaPct,
    };
  }

  function getFilteredCruises() {
    return state.cruises.filter((c) => {
      if (state.companyFilter !== "all") {
        const comp = (c.company || "").toLowerCase();
        if (!comp.includes(state.companyFilter)) return false;
      }
      if (state.monthFilter !== "all") {
        const dep = String(c.departure_date || "");
        if (!dep.startsWith(state.monthFilter)) return false;
      }
      return true;
    });
  }

  function getSelectedCruise() {
    const filtered = getFilteredCruises();
    return (
      filtered.find((c) => c.id === state.selectedId) ||
      filtered[0] ||
      state.cruises.find((c) => c.id === state.selectedId) ||
      state.cruises[0] ||
      null
    );
  }

  function renderSelect() {
    const filtered = getFilteredCruises();
    if (filtered.length && !filtered.some((c) => c.id === state.selectedId)) {
      state.selectedId = filtered[0].id;
    }

    els.cruiseSelect.innerHTML = filtered
      .map(
        (c) =>
          `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)} (${escapeHtml(c.company)})</option>`
      )
      .join("");
    if (state.selectedId) {
      els.cruiseSelect.value = state.selectedId;
    }
  }

  function renderKPIs() {
    const cruise = getSelectedCruise();
    if (!cruise) return;
    const st = computeStats(cruise);

    els.kpiCurrent.textContent = fmtEur(st.current);
    const metaParts = [
      cruise.departure_date ? `Partenza ${fmtDate(cruise.departure_date)}` : null,
      cruise.departure_port || null,
      cruise.duration_nights ? `${cruise.duration_nights} notti` : null,
    ].filter(Boolean);
    els.kpiCurrentSub.textContent = metaParts.join(" • ") || cruise.company;

    els.kpiMinMax.textContent =
      st.min !== null ? `${fmtEur(st.min)} / ${fmtEur(st.max)}` : "—";
    els.kpiAvg.textContent =
      st.avg !== null ? `Media storica: ${fmtEur(Math.round(st.avg))}` : "Nessun dato valido";

    els.kpiDays.textContent = `${st.count} ${st.count === 1 ? "giorno" : "giorni"}`;
    let hostLabel = "";
    try {
      hostLabel = new URL(cruise.url).hostname.replace(/^www\./, "");
    } catch {
      hostLabel = "";
    }
    els.kpiDaysSub.textContent = hostLabel
      ? `Fonte prezzi: ${hostLabel}`
      : `${st.validCount} rilevamenti validi`;

    if (st.count <= 1) {
      els.infoBanner.classList.remove("hidden");
      els.infoBanner.textContent =
        "Raccolta appena avviata (1 giorno disponibile): da oggi in poi il workflow giornaliero aggiungerà un nuovo punto ogni giorno per costruire la curva dei prezzi estivi.";
    } else {
      els.infoBanner.classList.add("hidden");
    }
  }

  function renderChart() {
    const ctx = document.getElementById("price-chart");
    if (!ctx) return;

    const cruise = getSelectedCruise();
    if (!cruise) return;

    const gridColor = "rgba(148, 163, 184, 0.14)";
    const textColor = "#cbd5e1";

    els.chartTitle.textContent = `Andamento Prezzi — ${cruise.name}`;
    els.chartSubtitle.textContent = [
      cruise.company,
      cruise.ship,
      cruise.departure_date ? `Partenza ${fmtDate(cruise.departure_date)}` : null,
    ]
      .filter(Boolean)
      .join(" • ");

    const snaps = filterByRange(cruise.snapshots || []).filter((s) => s.status === "ok");
    const datasets = [];

    const seriesDefs = [
      {
        key: "interior",
        label: "Interna",
        color: "#059669",
        extract: (s) => s.cabin_prices?.interior,
        width: 2.5,
      },
      {
        key: "exterior",
        label: "Esterna",
        color: "#d97706",
        extract: (s) => s.cabin_prices?.exterior,
        width: 2,
      },
      {
        key: "balcony",
        label: "Balcone",
        color: "#7c3aed",
        extract: (s) => s.cabin_prices?.balcony,
        width: 2,
      },
      {
        key: "suite",
        label: "Suite",
        color: "#e11d48",
        extract: (s) => s.cabin_prices?.suite,
        width: 2,
      },
    ];

    for (const def of seriesDefs) {
      if (!state.visibleSeries[def.key]) continue;
      const pts = snaps
        .map((s) => ({ x: s.date, y: def.extract(s) }))
        .filter((p) => p.y !== null && p.y !== undefined);
      if (!pts.length) continue;
      datasets.push({
        label: def.label,
        data: pts,
        borderColor: def.color,
        backgroundColor: def.color,
        borderWidth: def.width,
        pointRadius: pts.length <= 3 ? 5 : 3,
        pointHoverRadius: 6,
        tension: 0.2,
        spanGaps: true,
      });
    }

    // Fallback se una crociera ha solo price_eur senza dettaglio cabine
    if (!datasets.length) {
      const fallbackPts = snaps
        .map((s) => ({ x: s.date, y: s.price_eur }))
        .filter((p) => p.y !== null && p.y !== undefined);
      if (fallbackPts.length) {
        datasets.push({
          label: "Prezzo (Solo Crociera)",
          data: fallbackPts,
          borderColor: "#38bdf8",
          backgroundColor: "#38bdf8",
          borderWidth: 2.5,
          pointRadius: fallbackPts.length <= 3 ? 5 : 3,
          pointHoverRadius: 6,
          tension: 0.2,
        });
      }
    }

    if (state.chart) {
      state.chart.destroy();
    }

    state.chart = new Chart(ctx, {
      type: "line",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            labels: { color: textColor, usePointStyle: true },
          },
          tooltip: {
            callbacks: {
              label: (context) => `${context.dataset.label}: ${fmtEur(context.parsed.y)}`,
            },
          },
        },
        scales: {
          x: {
            type: "time",
            time: {
              unit: "day",
              tooltipFormat: "dd/MM/yyyy",
              displayFormats: { day: "dd/MM" },
            },
            grid: { color: gridColor },
            ticks: { color: textColor },
          },
          y: {
            title: { display: true, text: "Prezzo (€ / persona)", color: textColor },
            grid: { color: gridColor },
            ticks: {
              color: textColor,
              callback: (val) => `${val} €`,
            },
          },
        },
      },
    });
  }

  function renderSummaryTable() {
    const filtered = getFilteredCruises();
    els.summaryBody.innerHTML = filtered
      .map((c) => {
        const st = computeStats(c);
        const isMsc = c.company.toLowerCase().includes("msc");
        const badgeClass = isMsc ? "badge-msc" : "badge-costa";
        const selectedClass = c.id === state.selectedId ? "selected-row" : "";

        let deltaBadge = '<span class="badge badge-muted">0%</span>';
        if (st.deltaEur !== null && st.validCount > 1) {
          const sign = st.deltaEur > 0 ? "+" : "";
          const cls = st.deltaEur < 0 ? "badge-down" : st.deltaEur > 0 ? "badge-up" : "badge-muted";
          deltaBadge = `<span class="badge ${cls}">${sign}${st.deltaPct.toFixed(1)}%</span>`;
        }

        const lastStatus = st.latest?.status || "pending";
        const statusBadge =
          lastStatus === "ok"
            ? '<span class="badge badge-ok">OK</span>'
            : `<span class="badge badge-warn">${escapeHtml(lastStatus)}</span>`;

        let sourceHost = "";
        try {
          sourceHost = new URL(c.url).hostname.replace(/^www\./, "");
        } catch {
          sourceHost = "";
        }
        const offerHref = c.offer_url || c.url;

        return `
          <tr class="${selectedClass}" data-cruise-id="${escapeHtml(c.id)}">
            <td><span class="badge ${badgeClass}">${escapeHtml(c.company)}</span><br><span class="muted">${escapeHtml(sourceHost)}</span></td>
            <td><strong>${escapeHtml(c.name)}</strong><br><span class="muted">${escapeHtml(c.ship || "")}</span></td>
            <td>${fmtDate(c.departure_date)}<br><span class="muted">${escapeHtml(c.departure_port || "")}</span></td>
            <td><strong>${fmtEur(st.current)}</strong></td>
            <td>${st.min !== null ? `${fmtEur(st.min)} / ${fmtEur(st.max)}` : "—"}</td>
            <td>${deltaBadge}</td>
            <td>${statusBadge}</td>
            <td class="actions-cell">
              <a class="btn btn-sm" href="${escapeHtml(offerHref)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">Offerta ↗</a>
            </td>
          </tr>
        `;
      })
      .join("");

    els.summaryBody.querySelectorAll("tr[data-cruise-id]").forEach((row) => {
      row.addEventListener("click", () => {
        state.selectedId = row.getAttribute("data-cruise-id");
        els.cruiseSelect.value = state.selectedId;
        renderAll();
      });
    });
  }

  function renderHistoryTable() {
    const cruise = getSelectedCruise();
    if (!cruise) return;
    els.historyTitle.textContent = `Storico giornaliero — ${cruise.name}`;

    const rows = [...(cruise.snapshots || [])].reverse();
    els.historyBody.innerHTML = rows
      .map((s) => {
        const cp = s.cabin_prices || {};
        const statusCls = s.status === "ok" ? "badge-ok" : "badge-warn";
        return `
          <tr>
            <td><strong>${fmtDate(s.date)}</strong></td>
            <td>${fmtEur(cp.interior)}</td>
            <td>${fmtEur(cp.exterior)}</td>
            <td>${fmtEur(cp.balcony)}</td>
            <td>${fmtEur(cp.suite)}</td>
            <td>${fmtEur(s.package_price_eur)}</td>
            <td>${escapeHtml(s.fare_type || "—")}</td>
            <td>${s.filling_rate !== null && s.filling_rate !== undefined ? `${s.filling_rate}%` : "—"}</td>
            <td><span class="badge ${statusCls}" title="${escapeHtml(s.error || "")}">${escapeHtml(s.status)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  function renderAll() {
    renderKPIs();
    renderChart();
    renderSummaryTable();
    renderHistoryTable();
  }

  function bindEvents() {
    els.companyFilter.addEventListener("change", (e) => {
      state.companyFilter = e.target.value;
      renderSelect();
      renderAll();
    });

    els.monthFilter.addEventListener("change", (e) => {
      state.monthFilter = e.target.value;
      renderSelect();
      renderAll();
    });

    els.cruiseSelect.addEventListener("change", (e) => {
      state.selectedId = e.target.value;
      renderAll();
    });

    document.querySelectorAll(".range-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".range-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.rangeDays = btn.getAttribute("data-range");
        renderChart();
      });
    });

    els.cabinToggles.querySelectorAll("input[data-series]").forEach((cb) => {
      cb.addEventListener("change", (e) => {
        const key = e.target.getAttribute("data-series");
        state.visibleSeries[key] = e.target.checked;
        renderChart();
      });
    });
  }

  async function init() {
    bindEvents();
    try {
      const resp = await fetch(HISTORY_URL, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.history = data;
      state.cruises = Object.values(data.cruises || {});
      if (!state.cruises.length) {
        els.infoBanner.classList.remove("hidden");
        els.infoBanner.textContent =
          "Nessuna crociera presente in history.json. Esegui 'python -m tracker run' per raccogliere i primi dati.";
        els.lastUpdated.textContent = "Nessun dato";
        return;
      }
      state.selectedId = state.cruises[0].id;

      if (data.updated_at) {
        const dt = new Date(data.updated_at);
        els.lastUpdated.textContent = `Aggiornato: ${dt.toLocaleString("it-IT")}`;
      } else {
        els.lastUpdated.textContent = "Aggiornato";
      }

      renderSelect();
      renderAll();
    } catch (err) {
      els.errorBanner.classList.remove("hidden");
      els.errorBanner.textContent =
        `Impossibile caricare i dati (${err.message}). Se stai aprendo index.html da file://, avvia un server locale (es. 'python -m http.server -d docs 8000') oppure apri la pagina su GitHub Pages.`;
      els.lastUpdated.textContent = "Errore caricamento";
    }
  }

  init();
})();
