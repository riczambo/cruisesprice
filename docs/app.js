(() => {
  const HISTORY_URL = "./data/history.json";

  const PALETTE = [
    "#0284c7",
    "#d97706",
    "#059669",
    "#7c3aed",
    "#e11d48",
    "#0d9488",
    "#2563eb",
    "#ca8a04",
  ];

  const state = {
    history: null,
    cruises: [],
    companyFilter: "all", // "all" | "costa" | "msc"
    monthFilter: "all", // "all" | "2027-07" | "2027-09"
    selectedId: null,
    mode: "single", // "single" | "compare"
    compareMetric: "eur", // "eur" | "pct"
    rangeDays: "all", // "all" | "90" | "30" | "7"
    visibleSeries: {
      interior: true,
      exterior: true,
      balcony: true,
      suite: false,
    },
    compareIds: new Set(),
    chart: null,
  };

  const els = {
    lastUpdated: document.getElementById("last-updated"),
    errorBanner: document.getElementById("error-banner"),
    infoBanner: document.getElementById("info-banner"),
    companyFilter: document.getElementById("company-filter"),
    monthFilter: document.getElementById("month-filter"),
    cruiseSelect: document.getElementById("cruise-select"),
    compareMetricGroup: document.getElementById("compare-metric-group"),
    cabinToggles: document.getElementById("cabin-toggles"),
    compareToggles: document.getElementById("compare-toggles"),
    chartTitle: document.getElementById("chart-title"),
    chartSubtitle: document.getElementById("chart-subtitle"),
    historyTitle: document.getElementById("history-title"),
    summaryBody: document.querySelector("#summary-table tbody"),
    historyBody: document.querySelector("#history-table tbody"),
    kpiCurrent: document.getElementById("kpi-current"),
    kpiCurrentSub: document.getElementById("kpi-current-sub"),
    kpiMinMax: document.getElementById("kpi-minmax"),
    kpiAvg: document.getElementById("kpi-avg"),
    kpiDelta: document.getElementById("kpi-delta"),
    kpiDeltaSub: document.getElementById("kpi-delta-sub"),
    kpiDays: document.getElementById("kpi-days"),
    kpiDaysSub: document.getElementById("kpi-days-sub"),
    btnExportSelected: document.getElementById("btn-export-selected"),
    btnExportAll: document.getElementById("btn-export-all"),
    btnTheme: document.getElementById("btn-theme"),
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

  function renderTheme() {
    const saved = localStorage.getItem("cruise-theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
    els.btnTheme.textContent = saved === "dark" ? "☀️" : "🌙";
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    localStorage.setItem("cruise-theme", next);
    renderTheme();
    renderChart();
  }

  function renderSelectAndToggles() {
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

    els.compareToggles.innerHTML = filtered
      .map((c, idx) => {
        const checked = state.compareIds.has(c.id) ? "checked" : "";
        const color = PALETTE[idx % PALETTE.length];
        return `<label class="chip-toggle"><input type="checkbox" data-compare-id="${escapeHtml(c.id)}" ${checked} /><span style="width:10px;height:10px;border-radius:50%;background:${color};display:inline-block;"></span>${escapeHtml(c.name)}</label>`;
      })
      .join("");

    els.compareToggles.querySelectorAll("input[data-compare-id]").forEach((cb) => {
      cb.addEventListener("change", (e) => {
        const id = e.target.getAttribute("data-compare-id");
        if (e.target.checked) state.compareIds.add(id);
        else state.compareIds.delete(id);
        renderChart();
      });
    });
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

    if (st.deltaEur !== null && st.validCount > 1) {
      const sign = st.deltaEur > 0 ? "+" : "";
      els.kpiDelta.textContent = `${sign}${fmtEur(st.deltaEur)} (${sign}${st.deltaPct.toFixed(1)}%)`;
      els.kpiDelta.style.color =
        st.deltaEur < 0 ? "var(--success)" : st.deltaEur > 0 ? "var(--danger)" : "var(--text)";
      els.kpiDeltaSub.textContent = `Dal ${fmtDate(cruise.snapshots[0].date)}`;
    } else {
      els.kpiDelta.textContent = "0 € (0.0%)";
      els.kpiDelta.style.color = "var(--text)";
      els.kpiDeltaSub.textContent =
        st.validCount <= 1
          ? "In attesa del 2° giorno di rilevamento"
          : "Prezzo invariato";
    }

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

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)";
    const textColor = isDark ? "#cbd5e1" : "#475569";

    const datasets = [];
    let yLabel = "Prezzo (€ / persona)";

    if (state.mode === "single") {
      const cruise = getSelectedCruise();
      if (!cruise) return;
      els.chartTitle.textContent = `Andamento Prezzi — ${cruise.name}`;
      els.chartSubtitle.textContent = [
        cruise.company,
        cruise.ship,
        cruise.departure_date ? `Partenza ${fmtDate(cruise.departure_date)}` : null,
      ]
        .filter(Boolean)
        .join(" • ");

      const snaps = filterByRange(cruise.snapshots || []).filter((s) => s.status === "ok");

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
            borderColor: "#0284c7",
            backgroundColor: "#0284c7",
            borderWidth: 2.5,
            pointRadius: fallbackPts.length <= 3 ? 5 : 3,
            pointHoverRadius: 6,
            tension: 0.2,
          });
        }
      }
    } else {
      els.chartTitle.textContent = "Confronto Multi-Crociera";
      yLabel =
        state.compareMetric === "pct"
          ? "Variazione % dal 1° rilevamento"
          : "Prezzo (€ / persona)";
      els.chartSubtitle.textContent =
        state.compareMetric === "pct"
          ? "Andamento percentuale relativo rispetto al primo giorno di monitoraggio"
          : "Confronto diretto prezzi in EUR";

      getFilteredCruises().forEach((c, idx) => {
        if (!state.compareIds.has(c.id)) return;
        const snaps = filterByRange(c.snapshots || []).filter(
          (s) => s.status === "ok" && s.price_eur !== null
        );
        if (!snaps.length) return;
        const base = Number(snaps[0].price_eur);
        const pts = snaps.map((s) => ({
          x: s.date,
          y:
            state.compareMetric === "pct" && base > 0
              ? Number((((Number(s.price_eur) - base) / base) * 100).toFixed(2))
              : Number(s.price_eur),
        }));
        const color = PALETTE[idx % PALETTE.length];
        datasets.push({
          label: c.name,
          data: pts,
          borderColor: color,
          backgroundColor: color,
          borderWidth: 2.5,
          pointRadius: pts.length <= 3 ? 5 : 3,
          tension: 0.2,
        });
      });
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
              label: (context) => {
                const v = context.parsed.y;
                if (state.mode === "compare" && state.compareMetric === "pct") {
                  return `${context.dataset.label}: ${v > 0 ? "+" : ""}${v}%`;
                }
                return `${context.dataset.label}: ${fmtEur(v)}`;
              },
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
            title: { display: true, text: yLabel, color: textColor },
            grid: { color: gridColor },
            ticks: {
              color: textColor,
              callback: (val) =>
                state.mode === "compare" && state.compareMetric === "pct"
                  ? `${val}%`
                  : `${val} €`,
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
              <button class="btn btn-sm" type="button" data-csv-id="${escapeHtml(c.id)}" onclick="event.stopPropagation()">CSV</button>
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

    els.summaryBody.querySelectorAll("button[data-csv-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-csv-id");
        const c = state.cruises.find((x) => x.id === id);
        if (c) downloadCsv([c], `prezzi-${c.id}.csv`);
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

  function csvCell(val) {
    const s = val === null || val === undefined ? "" : String(val);
    if (s.includes(",") || s.includes('"') || s.includes("\n")) {
      return `"${s.replaceAll('"', '""')}"`;
    }
    return s;
  }

  function downloadCsv(cruisesList, filename) {
    const headers = [
      "date",
      "cruise_id",
      "cruise_name",
      "company",
      "ship",
      "departure_date",
      "departure_port",
      "duration_nights",
      "price_eur",
      "price_interior_eur",
      "price_exterior_eur",
      "price_balcony_eur",
      "price_suite_eur",
      "package_price_eur",
      "fare_type",
      "filling_rate",
      "available",
      "status",
      "source_url",
      "error",
    ];
    const lines = [headers.join(",")];
    for (const c of cruisesList) {
      for (const s of c.snapshots || []) {
        const cp = s.cabin_prices || {};
        lines.push(
          [
            s.date,
            c.id,
            c.name,
            c.company,
            c.ship,
            c.departure_date,
            c.departure_port,
            c.duration_nights,
            s.price_eur,
            cp.interior,
            cp.exterior,
            cp.balcony,
            cp.suite,
            s.package_price_eur,
            s.fare_type,
            s.filling_rate,
            s.available,
            s.status,
            c.url,
            s.error || "",
          ]
            .map(csvCell)
            .join(",")
        );
      }
    }
    const blob = new Blob(["\uFEFF" + lines.join("\n")], {
      type: "text/csv;charset=utf-8;",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function renderAll() {
    renderKPIs();
    renderChart();
    renderSummaryTable();
    renderHistoryTable();
  }

  function bindEvents() {
    els.btnTheme.addEventListener("click", toggleTheme);

    els.companyFilter.addEventListener("change", (e) => {
      state.companyFilter = e.target.value;
      renderSelectAndToggles();
      renderAll();
    });

    els.monthFilter.addEventListener("change", (e) => {
      state.monthFilter = e.target.value;
      renderSelectAndToggles();
      renderAll();
    });

    els.cruiseSelect.addEventListener("change", (e) => {
      state.selectedId = e.target.value;
      renderAll();
    });

    document.querySelectorAll(".seg-btn[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".seg-btn[data-mode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.mode = btn.getAttribute("data-mode");
        const isCompare = state.mode === "compare";
        els.compareMetricGroup.style.display = isCompare ? "flex" : "none";
        els.cabinToggles.classList.toggle("hidden", isCompare);
        els.compareToggles.classList.toggle("hidden", !isCompare);
        renderChart();
      });
    });

    document.querySelectorAll(".seg-btn[data-metric]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".seg-btn[data-metric]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.compareMetric = btn.getAttribute("data-metric");
        renderChart();
      });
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

    els.btnExportSelected.addEventListener("click", () => {
      const c = getSelectedCruise();
      if (c) downloadCsv([c], `prezzi-${c.id}.csv`);
    });

    els.btnExportAll.addEventListener("click", () => {
      downloadCsv(state.cruises, "prezzi-tutte-crociere.csv");
    });
  }

  async function init() {
    renderTheme();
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
      state.cruises.slice(0, 6).forEach((c) => state.compareIds.add(c.id));

      if (data.updated_at) {
        const dt = new Date(data.updated_at);
        els.lastUpdated.textContent = `Aggiornato: ${dt.toLocaleString("it-IT")}`;
      } else {
        els.lastUpdated.textContent = "Aggiornato";
      }

      renderSelectAndToggles();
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
