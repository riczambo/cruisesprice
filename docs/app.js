(() => {
  const HISTORY_URL = "./data/history.json";

  const SOURCE_LABELS = {
    crocierissime: "Crocierissime",
    ticketcrociere: "Ticketcrociere",
    costa: "Costa Crociere (Ufficiale)",
  };

  const state = {
    history: null,
    cruises: [],
    companyFilter: "all", // "all" | "costa" | "msc"
    monthFilter: "all", // "all" | "2027-07" | "2027-09"
    selectedId: null,
    activeSource: "crocierissime", // "crocierissime" | "ticketcrociere"
    showCostaPlus: true,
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
    sourceSelector: document.getElementById("source-selector"),
    cabinToggles: document.getElementById("cabin-toggles"),
    costaPlusLabel: document.getElementById("costa-plus-label"),
    costaPlusCb: document.getElementById("costa-plus-cb"),
    thCostaInterna: document.getElementById("th-costa-interna"),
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

  function getSnapshotSource(snap, cruise, sourceKey) {
    if (!snap) return null;
    if (snap.sources && typeof snap.sources === "object") {
      return snap.sources[sourceKey] || null;
    }
    // Backwards compatibility for snapshots captured before multi-source format
    const cp = snap.cabin_prices || {};
    const hasMultiCabins =
      cp.exterior !== null && cp.exterior !== undefined ||
      cp.balcony !== null && cp.balcony !== undefined ||
      cp.suite !== null && cp.suite !== undefined;
    const isCostaOfficialUrl = String(cruise?.url || "").includes("costacrociere.it");

    if (sourceKey === "costa") {
      if (isCostaOfficialUrl && !hasMultiCabins) {
        return {
          price_eur: snap.price_eur,
          cabin_prices: snap.cabin_prices,
          fare_type: snap.fare_type,
          filling_rate: snap.filling_rate,
          status: snap.status,
          error: snap.error,
        };
      }
      return null;
    }
    if (sourceKey === "crocierissime") {
      if (!isCostaOfficialUrl || hasMultiCabins) {
        return {
          price_eur: snap.price_eur,
          cabin_prices: snap.cabin_prices,
          fare_type: snap.fare_type,
          filling_rate: snap.filling_rate,
          status: snap.status,
          error: snap.error,
        };
      }
      return null;
    }
    return null;
  }

  function hasCostaSource(cruise) {
    if (!cruise) return false;
    if (cruise.sources && cruise.sources.costa) return true;
    return (cruise.snapshots || []).some((s) => getSnapshotSource(s, cruise, "costa") !== null);
  }

  function hasSourceData(cruise, sourceKey) {
    if (!cruise) return false;
    if (cruise.sources && cruise.sources[sourceKey]) return true;
    return (cruise.snapshots || []).some((s) => {
      const d = getSnapshotSource(s, cruise, sourceKey);
      return d && d.status === "ok" && d.price_eur !== null;
    });
  }

  function resolveSnapshotEntry(snap, cruise, preferredSource) {
    const direct = getSnapshotSource(snap, cruise, preferredSource);
    if (direct && direct.status === "ok" && direct.price_eur !== null) {
      return direct;
    }
    const other = preferredSource === "crocierissime" ? "ticketcrociere" : "crocierissime";
    const alt = getSnapshotSource(snap, cruise, other);
    if (alt && alt.status === "ok" && alt.price_eur !== null) {
      return alt;
    }
    const costa = getSnapshotSource(snap, cruise, "costa");
    if (costa && costa.status === "ok" && costa.price_eur !== null) {
      return costa;
    }
    return direct || snap;
  }

  function computeStats(cruise, sourceKey = state.activeSource) {
    const snaps = cruise.snapshots || [];
    const validEntries = snaps
      .map((s) => ({
        date: s.date,
        data: getSnapshotSource(s, cruise, sourceKey),
      }))
      .filter((x) => x.data && x.data.status === "ok" && x.data.price_eur !== null && x.data.price_eur !== undefined);

    // Fallback to any available source if requested source has no observations yet
    const entries = validEntries.length
      ? validEntries
      : snaps
          .map((s) => ({ date: s.date, data: resolveSnapshotEntry(s, cruise, sourceKey) }))
          .filter((x) => x.data && x.data.status === "ok" && x.data.price_eur !== null && x.data.price_eur !== undefined);

    if (!entries.length) {
      const last = snaps[snaps.length - 1] || null;
      return {
        latest: last,
        count: snaps.length,
        validCount: 0,
        current: null,
        min: null,
        max: null,
        avg: null,
      };
    }

    const prices = entries.map((x) => Number(x.data.price_eur));
    return {
      latest: entries[entries.length - 1].data,
      count: snaps.length,
      validCount: entries.length,
      current: prices[prices.length - 1],
      min: Math.min(...prices),
      max: Math.max(...prices),
      avg: prices.reduce((a, b) => a + b, 0) / prices.length,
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

  function updateSourceControls() {
    const cruise = getSelectedCruise();
    const hasCroci = hasSourceData(cruise, "crocierissime");
    const hasTicke = hasSourceData(cruise, "ticketcrociere");
    const hasCosta = hasCostaSource(cruise);

    if (state.activeSource === "ticketcrociere" && !hasTicke && hasCroci) {
      state.activeSource = "crocierissime";
    } else if (state.activeSource === "crocierissime" && !hasCroci && hasTicke) {
      state.activeSource = "ticketcrociere";
    }

    els.sourceSelector.querySelectorAll("button[data-source]").forEach((btn) => {
      const src = btn.getAttribute("data-source");
      const avail = src === "crocierissime" ? hasCroci : hasTicke;
      btn.disabled = !avail;
      btn.classList.toggle("active", src === state.activeSource);
    });

    const isTicket = state.activeSource === "ticketcrociere";
    els.cabinToggles.querySelectorAll("input[data-series]").forEach((cb) => {
      const key = cb.getAttribute("data-series");
      const label = cb.closest("label");
      if (isTicket && key !== "interior") {
        label.classList.add("hidden");
      } else {
        label.classList.remove("hidden");
      }
    });

    els.costaPlusLabel.classList.toggle("hidden", !hasCosta);
    els.costaPlusCb.checked = state.showCostaPlus;
  }

  function renderKPIs() {
    const cruise = getSelectedCruise();
    if (!cruise) return;
    const st = computeStats(cruise, state.activeSource);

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
    const activeSources = ["crocierissime", "ticketcrociere", "costa"]
      .filter((k) => hasSourceData(cruise, k))
      .map((k) => SOURCE_LABELS[k].split(" ")[0]);
    els.kpiDaysSub.textContent = activeSources.length
      ? `Fonti attive: ${activeSources.join(" · ")}`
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
      SOURCE_LABELS[state.activeSource] || state.activeSource,
      cruise.ship,
      cruise.departure_date ? `Partenza ${fmtDate(cruise.departure_date)}` : null,
    ]
      .filter(Boolean)
      .join(" • ");

    const snaps = filterByRange(cruise.snapshots || []);
    const datasets = [];

    if (state.activeSource === "ticketcrociere") {
      if (state.visibleSeries.interior) {
        const pts = snaps
          .map((s) => {
            const d = getSnapshotSource(s, cruise, "ticketcrociere");
            return d && d.status === "ok" && d.price_eur !== null
              ? { x: s.date, y: d.price_eur }
              : null;
          })
          .filter(Boolean);
        if (pts.length) {
          datasets.push({
            label: "Ticketcrociere (da)",
            data: pts,
            borderColor: "#38bdf8",
            backgroundColor: "#38bdf8",
            borderWidth: 2.5,
            pointRadius: pts.length <= 3 ? 5 : 3,
            pointHoverRadius: 6,
            tension: 0.2,
          });
        }
      }
    } else {
      const seriesDefs = [
        {
          key: "interior",
          label: "Interna (Crocierissime)",
          color: "#059669",
          extract: (d) => d.cabin_prices?.interior ?? d.price_eur,
          width: 2.5,
        },
        {
          key: "exterior",
          label: "Esterna",
          color: "#d97706",
          extract: (d) => d.cabin_prices?.exterior,
          width: 2,
        },
        {
          key: "balcony",
          label: "Balcone",
          color: "#7c3aed",
          extract: (d) => d.cabin_prices?.balcony,
          width: 2,
        },
        {
          key: "suite",
          label: "Suite",
          color: "#e11d48",
          extract: (d) => d.cabin_prices?.suite,
          width: 2,
        },
      ];

      for (const def of seriesDefs) {
        if (!state.visibleSeries[def.key]) continue;
        const pts = snaps
          .map((s) => {
            const d = getSnapshotSource(s, cruise, "crocierissime");
            if (!d || d.status !== "ok") return null;
            const y = def.extract(d);
            return y !== null && y !== undefined ? { x: s.date, y } : null;
          })
          .filter(Boolean);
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
    }

    // Plus: Interna ufficiale dal sito Costa Crociere
    if (state.showCostaPlus && hasCostaSource(cruise)) {
      const costaPts = snaps
        .map((s) => {
          const d = getSnapshotSource(s, cruise, "costa");
          if (!d || d.status !== "ok") return null;
          const y = d.cabin_prices?.interior ?? d.price_eur;
          return y !== null && y !== undefined ? { x: s.date, y } : null;
        })
        .filter(Boolean);
      if (costaPts.length) {
        datasets.push({
          label: "Interna Costa (Sito Ufficiale)",
          data: costaPts,
          borderColor: "#fbbf24",
          backgroundColor: "#fbbf24",
          borderDash: [6, 4],
          borderWidth: 2.5,
          pointRadius: costaPts.length <= 3 ? 5 : 3,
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
        const st = computeStats(c, state.activeSource);
        const isMsc = c.company.toLowerCase().includes("msc");
        const badgeClass = isMsc ? "badge-msc" : "badge-costa";
        const selectedClass = c.id === state.selectedId ? "selected-row" : "";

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
    const showCostaCol = hasCostaSource(cruise);
    els.thCostaInterna.classList.toggle("hidden", !showCostaCol);
    els.historyTitle.textContent = `Storico giornaliero — ${cruise.name} (${SOURCE_LABELS[state.activeSource]})`;

    const rows = [...(cruise.snapshots || [])].reverse();
    els.historyBody.innerHTML = rows
      .map((s) => {
        const srcData = getSnapshotSource(s, cruise, state.activeSource);
        const cp = srcData?.cabin_prices || {};
        const costaData = getSnapshotSource(s, cruise, "costa");
        const costaPrice = costaData?.status === "ok"
          ? (costaData.cabin_prices?.interior ?? costaData.price_eur)
          : null;
        const statusVal = srcData?.status || "—";
        const statusCls = statusVal === "ok" ? "badge-ok" : "badge-warn";
        const interiorDisplay = srcData?.status === "ok"
          ? (cp.interior ?? srcData.price_eur)
          : null;

        return `
          <tr>
            <td><strong>${fmtDate(s.date)}</strong></td>
            <td>${fmtEur(interiorDisplay)}</td>
            <td>${fmtEur(cp.exterior)}</td>
            <td>${fmtEur(cp.balcony)}</td>
            <td>${fmtEur(cp.suite)}</td>
            ${showCostaCol ? `<td><strong>${fmtEur(costaPrice)}</strong></td>` : ""}
            <td>${escapeHtml(srcData?.fare_type || "—")}</td>
            <td>${srcData?.filling_rate !== null && srcData?.filling_rate !== undefined ? `${srcData.filling_rate}%` : "—"}</td>
            <td><span class="badge ${statusCls}" title="${escapeHtml(srcData?.error || "")}">${escapeHtml(statusVal)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  function renderAll() {
    updateSourceControls();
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

    els.sourceSelector.querySelectorAll("button[data-source]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.disabled) return;
        state.activeSource = btn.getAttribute("data-source");
        renderAll();
      });
    });

    els.costaPlusCb.addEventListener("change", (e) => {
      state.showCostaPlus = e.target.checked;
      renderChart();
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
