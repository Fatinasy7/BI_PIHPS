const API_BASE = "http://127.0.0.1:8000";

(() => {
  "use strict";

  let BACKUP = window.PIHPS_BACKUP_DATA || null;
  const GEOJSON_URL =
    "https://raw.githubusercontent.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces/main/GeoJSON/indonesia-38-provinces.geojson";
  const $ = (id) => document.getElementById(id);
  const state = {
    live: false,
    health: null,
    filters: null,
    clusterLabel: "",
    compare: false,
    compareKind: "provinsi",
    compareA: "",
    compareB: "",
    mapMetric: "disparity_vs_national_pct",
    mapView: "map",
    pivotGroup: "pulau",
    pivotSearch: "",
    pivotSort: "avg_price",
    pivotDirection: -1,
    pivotDrill: false,
    pivotPreviousIsland: "",
    province: "",
    island: "",
  };
  const cache = { kpi: null, trend: null, disparity: null, clusters: null, pivot: null };
  let trendChart = null;
  let rankingChart = null;
  let map = null;
  let geoLayer = null;
  let geoFeatures = null;
  let refreshTimer = 0;

  const number = (value, digits = 0) =>
    value === null || value === undefined || !Number.isFinite(Number(value))
      ? "—"
      : new Intl.NumberFormat("id-ID", {
          minimumFractionDigits: digits,
          maximumFractionDigits: digits,
        }).format(Number(value));
  const rupiah = (value) => (value === null || value === undefined || !Number.isFinite(Number(value)) ? "—" : `Rp ${number(value)}`);
  const percent = (value) => (value === null || value === undefined || !Number.isFinite(Number(value)) ? "—" : `${number(value, 2)}%`);
  const html = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[char]);
  const queryString = (params) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== null && value !== undefined && value !== "") query.set(key, value);
    });
    return query.toString();
  };
  const filtersFromUI = () => ({
    start_date: $("start-date").value,
    end_date: $("end-date").value,
    kelompok: $("group-filter").value,
    komoditas: $("commodity-filter").value,
    pulau: $("island-filter").value,
    provinsi: $("province-filter").value || state.province,
    granularity: $("granularity-filter").value,
    outlier_method: $("outlier-filter").value,
  });
  const api = async (path, params = {}) => {
    const query = queryString(params);
    const response = await fetch(`${API_BASE}${path}${query ? `?${query}` : ""}`, {
      signal: AbortSignal.timeout(12000),
    });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
  };
  const setNotice = (message) => {
    $("notice").textContent = message;
    $("notice").hidden = !message;
  };
  const showError = (scope, error) => {
    console.error(`[PIHPS] ${scope}`, error);
    setNotice(`${scope} gagal dimuat: ${error.message || error}. Data panel lain tetap tersedia.`);
  };
  const isOffline = () => !state.live && Boolean(BACKUP);

  function setSourceBadge(source, offline) {
    const badge = $("source-badge");
    if (offline) {
      badge.textContent = "OFFLINE BACKUP";
      badge.className = "source-badge is-offline";
    } else if (source === "postgres") {
      badge.textContent = "LIVE: PostgreSQL";
      badge.className = "source-badge";
    } else {
      badge.textContent = "LIVE: CSV Lokal";
      badge.className = "source-badge is-csv";
    }
  }

  function initSelects(filters) {
    state.filters = filters;
    const range = filters.date_range || {};
    $("start-date").min = range.min || "";
    $("start-date").max = range.max || "";
    $("end-date").min = range.min || "";
    $("end-date").max = range.max || "";
    if (!$("start-date").value) $("start-date").value = range.min || "";
    if (!$("end-date").value) $("end-date").value = range.max || "";
    fillSelect("group-filter", filters.kelompok || [], "Semua kelompok");
    fillSelect("island-filter", filters.pulau || [], "Semua pulau");
    fillSelect("province-filter", filters.provinsi || [], "Semua provinsi");
    populateCommodities();
    refreshCompareOptions();
    updateFilterSummary();
  }

  function fillSelect(id, values, placeholder, keepValue = true) {
    const select = $(id);
    const selected = keepValue ? select.value : "";
    select.replaceChildren(new Option(placeholder, ""));
    values.forEach((value) => select.add(new Option(value, value)));
    if (values.includes(selected)) select.value = selected;
  }

  function populateCommodities() {
    const filters = state.filters || {};
    const group = $("group-filter").value;
    const items = (filters.komoditas_by_kelompok || [])
      .filter((item) => !group || item.kelompok === group)
      .map((item) => item.komoditas);
    fillSelect("commodity-filter", [...new Set(items)], "Semua komoditas");
  }

  function refreshCompareOptions() {
    if (!state.filters) return;
    const kind = $("compare-kind").value;
    const values = kind === "provinsi"
      ? state.filters.provinsi
      : (state.filters.komoditas_by_kelompok || [])
          .filter((item) => !$("group-filter").value || item.kelompok === $("group-filter").value)
          .map((item) => item.komoditas);
    fillSelect("compare-a", values || [], "Pilih seri A");
    fillSelect("compare-b", values || [], "Pilih seri B");
    if (values && values.length > 1 && !$("compare-a").value) $("compare-a").value = values[0];
    if (values && values.length > 1 && !$("compare-b").value) $("compare-b").value = values[1];
    state.compareKind = kind;
    state.compareA = $("compare-a").value;
    state.compareB = $("compare-b").value;
  }

  function updateFilterSummary() {
    const f = filtersFromUI();
    const parts = [];
    if (f.start_date || f.end_date) parts.push(`${f.start_date || "…"} – ${f.end_date || "…"}`);
    if (f.kelompok) parts.push(f.kelompok);
    if (f.komoditas) parts.push(f.komoditas);
    if (f.pulau) parts.push(f.pulau);
    if (f.provinsi) parts.push(f.provinsi);
    $("filter-summary").textContent = parts.length ? parts.join(" · ") : "Seluruh data";
    const chosen = f.provinsi;
    $("selected-province-wrap").hidden = !chosen;
    $("selected-province-label").textContent = chosen || "";
  }

  function offlineKpi() {
    const baseline = BACKUP?.kpi_all;
    if (!baseline) throw new Error("Snapshot KPI tidak tersedia di file backup.");
    const result = { ...baseline };
    const province = state.province || $("province-filter").value;
    if (province) {
      const row = (BACKUP?.disparity_all?.provinces || []).find((item) => normalizeProvince(item.provinsi) === normalizeProvince(province));
      if (row) {
        result.avg_price = row.avg_price;
        result.min_price = row.min_price;
        result.max_price = row.max_price;
        result.disparity_k02 = {
          spread_rp: row.max_price - row.min_price,
          spread_pct: row.disparity_vs_national_pct,
          highest_province: row.provinsi,
          lowest_province: row.provinsi,
        };
        result.inflation_mom_pct = row.inflasi_mom_pct;
        result.inflation_yoy_pct = row.inflasi_yoy_pct;
        result.outlier_count = row.outlier_count;
      }
    }
    return result;
  }

  async function getData() {
    const f = filtersFromUI();
    const common = {
      start_date: f.start_date,
      end_date: f.end_date,
      kelompok: f.kelompok,
      komoditas: f.komoditas,
      pulau: f.pulau,
      provinsi: f.provinsi,
      outlier_method: f.outlier_method,
    };
    if (state.live) {
      const responses = await Promise.allSettled([
        api("/api/kpi", common),
        api("/api/disparity", { ...common, provinsi: undefined }),
        api("/api/clusters", { label: state.clusterLabel || undefined }),
        api("/api/pivot", { ...common, group_by: state.pivotGroup }),
      ]);
      const keys = ["kpi", "disparity", "clusters", "pivot"];
      responses.forEach((result, index) => {
        if (result.status === "fulfilled") cache[keys[index]] = result.value;
        else showError(keys[index], result.reason);
      });
      await loadTrend(common, f.granularity);
    } else {
      cache.kpi = offlineKpi();
      cache.disparity = offlineDisparity();
      cache.clusters = offlineClusters();
      cache.pivot = offlinePivot();
      cache.trend = offlineTrend(f.granularity);
    }
    renderAll();
  }

  async function loadTrend(common, granularity) {
    if (!state.compare) {
      try {
        cache.trend = await api("/api/trend", { ...common, granularity });
      } catch (error) {
        showError("Tren harga", error);
      }
      return;
    }
    const kind = $("compare-kind").value;
    const a = $("compare-a").value;
    const b = $("compare-b").value;
    if (!a || !b || a === b) {
      cache.trend = { points: [], event_markers: [] };
      return;
    }
    try {
      const makeParams = (value) => ({
        ...common,
        [kind]: value,
        provinsi: kind === "provinsi" ? value : common.provinsi,
        komoditas: kind === "komoditas" ? value : common.komoditas,
        granularity,
      });
      const [seriesA, seriesB] = await Promise.all([
        api("/api/trend", makeParams(a)),
        api("/api/trend", makeParams(b)),
      ]);
      cache.trend = { compare: [{ name: a, points: seriesA.points }, { name: b, points: seriesB.points }], event_markers: seriesA.event_markers };
    } catch (error) {
      showError("Compare tren", error);
    }
  }

  function offlineDisparity() {
    const data = BACKUP?.disparity_all;
    if (!data) throw new Error("Snapshot peta tidak tersedia.");
    let rows = [...data.provinces];
    const province = state.province || $("province-filter").value;
    const island = $("island-filter").value;
    if (province) rows = rows.filter((row) => normalizeProvince(row.provinsi) === normalizeProvince(province));
    if (island) rows = rows.filter((row) => row.pulau === island);
    return { ...data, provinces: rows };
  }

  function offlineClusters() {
    const data = BACKUP?.clusters;
    if (!data) throw new Error("Snapshot klaster tidak tersedia.");
    let provinces = [...data.provinces];
    if (state.clusterLabel) provinces = provinces.filter((row) => row.cluster_label === state.clusterLabel);
    const province = state.province || $("province-filter").value;
    if (province) provinces = provinces.filter((row) => normalizeProvince(row.provinsi) === normalizeProvince(province));
    return { ...data, provinces };
  }

  function offlinePivot() {
    const group = state.pivotGroup;
    if (group === "provinsi") {
      const rows = (BACKUP?.disparity_all?.provinces || []).map((row) => ({
        key: row.provinsi,
        avg_price: row.avg_price,
        min_price: row.min_price,
        max_price: row.max_price,
        inflasi_mom_pct: row.inflasi_mom_pct,
        inflasi_yoy_pct: row.inflasi_yoy_pct,
        total_obs: null,
        outlier_count: row.outlier_count,
      }));
      const province = state.province || $("province-filter").value;
      return { rows: rows.filter((row) => (!province || normalizeProvince(row.key) === normalizeProvince(province)) && (!$("island-filter").value || row.key === $("island-filter").value || (BACKUP.disparity_all.provinces.find((item) => item.provinsi === row.key) || {}).pulau === $("island-filter").value)) };
    }
    const snapshot = group === "kelompok" ? BACKUP?.pivot_kelompok : group === "komoditas" ? BACKUP?.pivot_komoditas : BACKUP?.pivot_pulau;
    return { rows: snapshot?.rows || [] };
  }

  function offlineTrend(granularity) {
    if (granularity === "daily") {
      const points = BACKUP?.trend_monthly?.points || [];
      return { points: [], event_markers: BACKUP?.filters?.event_markers || [], unsupportedDaily: points.length > 0 };
    }
    return granularity === "quarterly" ? BACKUP?.trend_quarterly : BACKUP?.trend_monthly;
  }

  function renderAll() {
    updateFilterSummary();
    renderKpi(cache.kpi);
    renderTrend(cache.trend);
    renderMap(cache.disparity);
    renderClusters(cache.clusters);
    renderPivot(cache.pivot);
  }

  function renderKpi(data) {
    const empty = !data || data.empty;
    $("kpi-average").textContent = empty ? "—" : rupiah(data.avg_price);
    $("kpi-range").textContent = empty ? "Tidak ada data pada filter ini" : `Min ${rupiah(data.min_price)} · Maks ${rupiah(data.max_price)}`;
    $("kpi-change").textContent = empty ? "—" : percent(data.max_daily_change_pct);
    $("kpi-observations").textContent = empty ? "0 observasi" : `${number(data.total_rows)} observasi`;
    const spread = data?.disparity_k02;
    $("kpi-spread").textContent = empty || !spread ? "—" : `${rupiah(spread.spread_rp)} · ${percent(spread.spread_pct)}`;
    $("kpi-spread-detail").textContent = spread ? `${spread.highest_province} vs ${spread.lowest_province}` : "Disparitas tidak tersedia";
    $("kpi-mom").textContent = empty ? "—" : percent(data.inflation_mom_pct);
    $("kpi-yoy").textContent = empty ? "—" : percent(data.inflation_yoy_pct);
    $("kpi-outliers").textContent = `Outlier ${empty ? "0" : number(data.outlier_count)} · metode ${methodLabel(filtersFromUI().outlier_method)}`;
  }

  function methodLabel(method) {
    return ({ rolling: "Rolling IQR", zscore: "Z-Score", static: "Statis" })[method] || method;
  }

  const eventColors = { Ramadan: "#d88935", Idulfitri: "#277d62", Nataru: "#647da4" };
  const eventMarkerPlugin = {
    id: "pihpsEvents",
    afterDatasetsDraw(chart, args, options) {
      const markers = options.markers || [];
      if (!markers.length || !chart.chartArea) return;
      const { ctx, chartArea, scales } = chart;
      const labels = chart.data.labels || [];
      markers.forEach((event) => {
        const period = event.tanggal.slice(0, 7);
        const [year, month] = event.tanggal.split("-").map(Number);
        const quarter = `${year}-Q${Math.ceil(month / 3)}`;
        const index = labels.findIndex((label) => String(label).startsWith(period) || String(label) === quarter);
        if (index < 0) return;
        const x = scales.x.getPixelForValue(index);
        ctx.save();
        ctx.strokeStyle = eventColors[event.kategori] || "#75849a";
        ctx.setLineDash([3, 4]);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, chartArea.top);
        ctx.lineTo(x, chartArea.bottom);
        ctx.stroke();
        ctx.restore();
      });
    },
  };

  function renderTrend(data) {
    const points = data?.points || [];
    const comparison = data?.compare || null;
    const trendPoints = comparison ? comparison[0].points || [] : points;
    const labels = trendPoints.map((point) => point.period);
    const datasets = [];
    if (comparison) {
      const second = comparison[1].points || [];
      const secondByPeriod = new Map(second.map((point) => [point.period, point]));
      datasets.push(lineDataset(comparison[0].name, trendPoints.map((point) => point.avg_price), "#1b365d", 2.5));
      datasets.push(lineDataset(comparison[1].name, labels.map((label) => secondByPeriod.get(label)?.avg_price ?? null), "#d88935", 2.5));
    } else if (trendPoints.length) {
      datasets.push({
        ...lineDataset("Rata-rata harga", trendPoints.map((point) => point.avg_price), "#1b365d", 2.5),
        pointRadius: trendPoints.map((point) => (point.is_outlier ? 4 : 1.5)),
        pointBackgroundColor: trendPoints.map((point) => (point.is_outlier ? "#c94f4f" : "#1b365d")),
      });
      if (filtersFromUI().outlier_method === "rolling") {
        datasets.push(lineDataset("Batas atas IQR", trendPoints.map((point) => point.upper_bound_rolling), "#d88935", 1, [4, 3]));
        datasets.push({
          ...lineDataset("Batas bawah IQR", trendPoints.map((point) => point.lower_bound_rolling), "#d88935", 1, [4, 3]),
          fill: "-1",
          backgroundColor: "rgba(216, 137, 53, .10)",
          pointRadius: 0,
        });
      }
    }
    $("trend-empty").hidden = Boolean(trendPoints.length);
    if (data?.unsupportedDaily) $("trend-empty").textContent = "Snapshot offline hanya menyimpan agregasi bulanan dan kuartalan.";
    else $("trend-empty").textContent = "Tidak ada data untuk filter ini.";
    if (typeof Chart === "undefined") {
      $("trend-empty").hidden = false;
      $("trend-empty").textContent = "Chart.js tidak termuat. Periksa koneksi CDN.";
      return;
    }
    if (trendChart) trendChart.destroy();
    trendChart = new Chart($("trend-chart"), {
      type: "line",
      data: { labels, datasets },
      plugins: [eventMarkerPlugin],
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 9, boxHeight: 9, usePointStyle: true, font: { size: 9 } } },
          tooltip: { callbacks: { label: (context) => `${context.dataset.label}: ${rupiah(context.parsed.y)}` } },
          pihpsEvents: { markers: data?.event_markers || [] },
        },
        scales: {
          x: { grid: { display: false }, ticks: { maxTicksLimit: 10, maxRotation: 0, font: { size: 9 } } },
          y: { ticks: { font: { size: 9 }, callback: (value) => number(value / 1000, 0) + "k" }, grid: { color: "#edf1f5" } },
        },
      },
    });
    renderEventLegend(data?.event_markers || []);
  }

  function lineDataset(label, values, color, width, dash = []) {
    return { label, data: values, borderColor: color, borderWidth: width, borderDash: dash, pointRadius: 0, tension: 0.25, spanGaps: true };
  }

  function renderEventLegend(events) {
    const categories = [...new Set(events.map((event) => event.kategori))];
    $("event-legend").innerHTML = categories.map((category) => `<span style="--event-color:${eventColors[category] || "#75849a"}">${html(category)}</span>`).join("");
  }

  function normalizeProvince(name) {
    const clean = String(name || "").toUpperCase().replace(/[^A-Z0-9]+/g, " ").trim();
    const aliases = {
      "JAKARTA RAYA": "DKI JAKARTA",
      "DAERAH KHUSUS IBUKOTA JAKARTA": "DKI JAKARTA",
      "DAERAH ISTIMEWA YOGYAKARTA": "DI YOGYAKARTA",
      "YOGYAKARTA": "DI YOGYAKARTA",
      "BANGKA BELITUNG": "KEPULAUAN BANGKA BELITUNG",
      "KEP BANGKA BELITUNG": "KEPULAUAN BANGKA BELITUNG",
      "KEPULAUAN RIAU": "KEPULAUAN RIAU",
      "RIAU ISLANDS": "KEPULAUAN RIAU",
      "NANGGROE ACEH DARUSSALAM": "ACEH",
      "IRIAN JAYA": "PAPUA",
      "PAPUA BARAT": "PAPUA BARAT",
      "PAPUA BARAT DAYA": "PAPUA BARAT DAYA",
      "KALIMANTAN UTARA": "KALIMANTAN UTARA",
      "SULAWESI BARAT": "SULAWESI BARAT",
    };
    return aliases[clean] || clean;
  }

  function featureProvince(feature) {
    const properties = feature?.properties || {};
    return properties.PROVINSI || properties.Propinsi || properties.provinsi || properties.name || properties.NAME_1 || properties.NAME || "";
  }

  function provinceMetric(row) {
    if (state.mapMetric === "cluster_label") {
      return ({ Aman: 0, Sedang: 1, Tinggi: 2 })[row.cluster_label] ?? 1;
    }
    return Number(row[state.mapMetric]);
  }

  function metricColor(value) {
    if (state.mapMetric === "cluster_label") return ["#d9eee3", "#f7e6bf", "#f1c8c0"][value] || "#e5eaf0";
    if (!Number.isFinite(value)) return "#dce3eb";
    if (state.mapMetric === "disparity_vs_national_pct") return value < 0 ? "#d9e8f5" : value < 8 ? "#f5e9c9" : value < 16 ? "#edc888" : "#d88571";
    return value < 0 ? "#d9e8f5" : value < 1 ? "#d9eee3" : value < 3 ? "#f5e9c9" : "#d88571";
  }

  async function ensureMap() {
    if (map) return true;
    if (typeof L === "undefined") {
      $("province-map").hidden = true;
      $("map-unavailable").hidden = false;
      $("map-unavailable").textContent = "Pustaka peta Leaflet tidak termuat. Periksa koneksi CDN; ranking provinsi tetap dapat digunakan.";
      return false;
    }
    try {
      map = L.map("province-map", { zoomControl: true, scrollWheelZoom: false, attributionControl: false }).setView([-2.2, 118], 4);
      L.control.attribution({ prefix: false }).addAttribution("GeoJSON · denyherianto/indonesia-geojson-topojson-maps-with-38-provinces").addTo(map);
      const response = await fetch(GEOJSON_URL, { signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw new Error(`GeoJSON HTTP ${response.status}`);
      const geojson = await response.json();
      const availableProvinces = new Set((state.filters?.provinsi || []).map(normalizeProvince));
      geojson.features = (geojson.features || []).filter((feature) => availableProvinces.has(normalizeProvince(featureProvince(feature))));
      if (geojson.features.length !== 34) throw new Error(`GeoJSON hanya cocok untuk ${geojson.features.length} dari 34 provinsi`);
      geoFeatures = geojson.features;
      geoLayer = L.geoJSON(geojson, {
        style: (feature) => featureStyle(feature),
        onEachFeature: (feature, layer) => {
          layer.bindTooltip(tooltipContent(feature), { sticky: true, direction: "top" });
          layer.on({
            mouseover: () => layer.setStyle({ weight: 2, color: "#1b365d", fillOpacity: 0.88 }),
            mouseout: () => geoLayer.resetStyle(layer),
            click: () => chooseProvince(featureProvince(feature)),
          });
        },
      }).addTo(map);
      map.fitBounds(geoLayer.getBounds(), { padding: [2, 2] });
      return true;
    } catch (error) {
      console.warn("[PIHPS] Peta choropleth tidak tersedia", error);
      if (map) map.remove();
      map = null;
      geoLayer = null;
      $("province-map").hidden = true;
      $("map-unavailable").hidden = false;
      return false;
    }
  }

  function featureStyle(feature) {
    const name = normalizeProvince(featureProvince(feature));
    const row = (cache.disparity?.provinces || []).find((item) => normalizeProvince(item.provinsi) === name);
    const selected = name === normalizeProvince(state.province || $("province-filter").value);
    return {
      fillColor: row ? metricColor(provinceMetric(row)) : "#dce3eb",
      weight: selected ? 2.5 : 0.65,
      color: selected ? "#102a4b" : "#fff",
      fillOpacity: selected ? 0.95 : 0.82,
    };
  }

  function tooltipContent(feature) {
    const name = featureProvince(feature);
    const row = (cache.disparity?.provinces || []).find((item) => normalizeProvince(item.provinsi) === normalizeProvince(name));
    if (!row) return `<b>${html(name)}</b><br>Data wilayah tidak tersedia pada filter aktif`;
    return `<b>${html(row.provinsi)}</b><br>Pulau: ${html(row.pulau || "—")}<br>Harga rata-rata: ${rupiah(row.avg_price)}<br>Inflasi MoM: ${percent(row.inflasi_mom_pct)} · YoY: ${percent(row.inflasi_yoy_pct)}<br>Klaster: ${html(row.cluster_label || "—")}<br>Outlier: ${number(row.outlier_count)}`;
  }

  async function renderMap(data) {
    const rows = data?.provinces || [];
    const useMap = state.mapView === "map";
    $("province-map").hidden = !useMap;
    $("ranking-wrap").hidden = useMap;
    $("map-unavailable").hidden = true;
    $("map-legend").innerHTML = mapLegend();
    if (useMap) {
      if (await ensureMap()) {
        if (geoLayer) geoLayer.setStyle(featureStyle);
        geoLayer?.eachLayer((layer) => layer.setTooltipContent(tooltipContent(layer.feature)));
        setTimeout(() => map?.invalidateSize(), 50);
      }
    } else {
      renderRanking(rows);
    }
  }

  function mapLegend() {
    const label = $("map-metric").selectedOptions[0]?.textContent || "Metrik";
    const swatches = state.mapMetric === "cluster_label"
      ? [["#d9eee3", "Aman"], ["#f7e6bf", "Sedang"], ["#f1c8c0", "Tinggi"]]
      : [["#d9e8f5", "Rendah"], ["#f5e9c9", "Menengah"], ["#d88571", "Tinggi"]];
    return `<span>${html(label)}</span><span class="legend-swatches">${swatches.map(([color, name]) => `<i style="background:${color}" title="${name}"></i><span>${name}</span>`).join("")}</span>`;
  }

  function renderRanking(rows) {
    if (typeof Chart === "undefined") return;
    const sorted = [...rows].filter((row) => Number.isFinite(provinceMetric(row))).sort((a, b) => provinceMetric(b) - provinceMetric(a)).slice(0, 5);
    if (rankingChart) rankingChart.destroy();
    rankingChart = new Chart($("ranking-chart"), {
      type: "bar",
      data: {
        labels: sorted.map((row) => row.provinsi),
        datasets: [{
          data: sorted.map((row) => provinceMetric(row)),
          backgroundColor: sorted.map((row) => metricColor(provinceMetric(row))),
          borderRadius: 4,
          maxBarThickness: 26,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (context) => `${$("map-metric").selectedOptions[0].textContent}: ${state.mapMetric === "cluster_label" ? sorted[context.dataIndex].cluster_label : percent(context.parsed.x)}` } } },
        scales: { x: { grid: { color: "#edf1f5" }, ticks: { font: { size: 9 } } }, y: { grid: { display: false }, ticks: { font: { size: 9 } } } },
        onClick: (event, elements) => {
          if (elements.length) chooseProvince(sorted[elements[0].index].provinsi);
        },
      },
    });
  }

  function chooseProvince(province) {
    const match = (state.filters?.provinsi || []).find((name) => normalizeProvince(name) === normalizeProvince(province));
    if (!match) return;
    state.province = state.province === match ? "" : match;
    $("province-filter").value = state.province;
    refreshData();
  }

  function renderClusters(data) {
    const summary = data?.summary || {};
    $("cluster-chips").innerHTML = ["Tinggi", "Sedang", "Aman"].map((label) =>
      `<button class="cluster-chip status-${label.toLowerCase()} ${state.clusterLabel === label ? "active" : ""}" type="button" data-cluster="${label}" aria-pressed="${state.clusterLabel === label}"><span>${label}</span><b>${number(summary[label] || 0)}</b></button>`,
    ).join("");
    const selectedProvince = state.province || $("province-filter").value;
    const selectedIsland = $("island-filter").value;
    const rows = [...(data?.provinces || [])]
      .filter((row) => (!selectedProvince || normalizeProvince(row.provinsi) === normalizeProvince(selectedProvince)))
      .filter((row) => (!selectedIsland || row.pulau === selectedIsland))
      .sort((a, b) => Number(b.skor_kerentanan || 0) - Number(a.skor_kerentanan || 0));
    $("cluster-rows").innerHTML = rows.map((row) => {
      const outliers = outlierValue(row);
      return `<tr class="clickable" data-province="${html(row.provinsi)}">
        <td><b>${html(row.provinsi)}</b></td><td>${html(row.pulau || "—")}</td>
        <td>${number(row.skor_kerentanan, 1)}</td>
        <td>${metricCell(row.inflasi_mom_rata2 ?? row.inflasi_mom_pct, 1.5, 3)}</td>
        <td>${metricCell(row.inflasi_yoy_rata2 ?? row.inflasi_yoy_pct, 8, 12)}</td>
        <td>${number(outliers)}</td><td><span class="status-badge status-${html(String(row.cluster_label || "Sedang").toLowerCase())}">${html(row.cluster_label || "Sedang")}</span></td>
      </tr>`;
    }).join("");
    $("cluster-empty").hidden = rows.length > 0;
  }

  function outlierValue(row) {
    const method = filtersFromUI().outlier_method;
    const disparityRow = (cache.disparity?.provinces || []).find((item) => normalizeProvince(item.provinsi) === normalizeProvince(row.provinsi));
    if (disparityRow?.outlier_count !== undefined) return disparityRow.outlier_count;
    if (method === "static") return row.outlier_statis ?? row.outlier_count ?? 0;
    if (method === "zscore") return row.outlier_zscore ?? row.outlier_count ?? 0;
    return row.outlier_rolling ?? row.outlier_count ?? 0;
  }

  function metricCell(value, warmAt, hotAt) {
    if (value === null || value === undefined) return "—";
    const cls = Number(value) >= hotAt ? "metric-hot" : Number(value) >= warmAt ? "metric-warm" : "";
    return `<span class="${cls}">${percent(value)}</span>`;
  }

  function renderPivot(data) {
    const rows = [...(data?.rows || [])];
    const search = state.pivotSearch.toLocaleLowerCase("id-ID");
    const visible = rows.filter((row) => String(row.key).toLocaleLowerCase("id-ID").includes(search));
    visible.sort((a, b) => {
      const av = a[state.pivotSort];
      const bv = b[state.pivotSort];
      const compare = typeof av === "string" ? String(av).localeCompare(String(bv), "id") : (Number(av) || 0) - (Number(bv) || 0);
      return compare * state.pivotDirection;
    });
    $("pivot-rows").innerHTML = visible.map((row) => {
      const isIslandRow = state.pivotGroup === "pulau";
      return `<tr class="${isIslandRow ? "clickable" : ""}" ${isIslandRow ? `data-island="${html(row.key)}"` : ""}>
        <td><b>${html(row.key)}</b></td><td>${rupiah(row.avg_price)}</td>
        <td>${metricCell(row.inflasi_mom_pct, 1.5, 3)}</td>
        <td>${metricCell(row.inflasi_yoy_pct, 8, 12)}</td>
        <td>${Number(row.outlier_count) > 5000 ? `<span class="metric-hot">${number(row.outlier_count)}</span>` : number(row.outlier_count)}</td>
      </tr>`;
    }).join("");
    $("pivot-empty").hidden = visible.length > 0;
    document.querySelectorAll("[data-pivot-group]").forEach((button) => button.classList.toggle("active", button.dataset.pivotGroup === state.pivotGroup));
    $("pivot-back").hidden = !state.pivotDrill;
  }

  async function refreshData() {
    window.clearTimeout(refreshTimer);
    updateFilterSummary();
    refreshTimer = window.setTimeout(async () => {
      try {
        await getData();
      } catch (error) {
        showError("Memuat dashboard", error);
      }
    }, 100);
  }

  function setDatePreset(name) {
    const range = state.filters?.date_range || {};
    const end = new Date(`${range.max || new Date().toISOString().slice(0, 10)}T00:00:00`);
    const start = new Date(end);
    if (name === "month") start.setMonth(start.getMonth() - 1);
    if (name === "q1") {
      start.setFullYear(2025, 0, 1);
      end.setFullYear(2025, 2, 31);
    }
    if (name === "ytd") start.setMonth(0, 1);
    if (name === "all") {
      $("start-date").value = range.min || "";
      $("end-date").value = range.max || "";
      refreshData();
      return;
    }
    const toISO = (date) => {
      const normalized = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
      return normalized.toISOString().slice(0, 10);
    };
    $("start-date").value = toISO(start);
    $("end-date").value = toISO(end);
    refreshData();
  }

  function resetFilters() {
    state.clusterLabel = "";
    state.compare = false;
    state.province = "";
    state.island = "";
    state.pivotDrill = false;
    state.pivotPreviousIsland = "";
    $("compare-toggle").checked = false;
    $("compare-kind").value = "provinsi";
    $("compare-a").value = "";
    $("compare-b").value = "";
    $("compare-controls").hidden = true;
    $("start-date").value = state.filters?.date_range?.min || "";
    $("end-date").value = state.filters?.date_range?.max || "";
    $("group-filter").value = "";
    $("commodity-filter").value = "";
    $("island-filter").value = "";
    $("province-filter").value = "";
    $("granularity-filter").value = "monthly";
    $("outlier-filter").value = "rolling";
    state.mapMetric = "disparity_vs_national_pct";
    state.mapView = "map";
    state.pivotGroup = "pulau";
    state.pivotSearch = "";
    $("map-metric").value = state.mapMetric;
    $("pivot-search").value = "";
    document.querySelectorAll("[data-map-view]").forEach((button) => button.classList.toggle("active", button.dataset.mapView === "map"));
    populateCommodities();
    refreshCompareOptions();
    refreshData();
  }

  function pivotDrill(island) {
    state.pivotPreviousIsland = $("island-filter").value;
    state.pivotDrill = true;
    $("island-filter").value = island;
    state.pivotGroup = "provinsi";
    refreshData();
  }

  function downloadOfflineCsv() {
    const rows = (cache.pivot?.rows || []).filter((row) => String(row.key).toLocaleLowerCase("id-ID").includes(state.pivotSearch.toLocaleLowerCase("id-ID")));
    if (!rows.length) {
      setNotice("Tidak ada data ringkasan yang cocok untuk diekspor.");
      return;
    }
    const columns = ["key", "avg_price", "min_price", "max_price", "inflasi_mom_pct", "inflasi_yoy_pct", "total_obs", "outlier_count"];
    const csv = [
      columns.join(","),
      ...rows.map((row) => columns.map((column) => csvCell(row[column])).join(",")),
    ].join("\r\n");
    const blob = new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "pihps_backup_ringkasan.csv";
    link.click();
    URL.revokeObjectURL(link.href);
    setNotice("Mode offline: CSV berisi ringkasan tersimpan, bukan observasi harian mentah.");
  }

  function csvCell(value) {
    const text = value === null || value === undefined ? "" : String(value);
    return `"${text.replace(/"/g, '""')}"`;
  }

  async function exportData(format) {
    const f = filtersFromUI();
    const params = {
      format,
      start_date: f.start_date,
      end_date: f.end_date,
      kelompok: f.kelompok,
      komoditas: f.komoditas,
      pulau: f.pulau,
      provinsi: f.provinsi,
    };
    if (!state.live) {
      if (format === "csv") downloadOfflineCsv();
      else setNotice("Export Excel membutuhkan koneksi ke API. Gunakan Export CSV untuk snapshot backup offline.");
      return;
    }
    try {
      const response = await fetch(`${API_BASE}/api/export?${queryString(params)}`, { signal: AbortSignal.timeout(30000) });
      if (!response.ok) throw new Error(`Export gagal: HTTP ${response.status}`);
      const blob = await response.blob();
      const disposition = response.headers.get("content-disposition") || "";
      const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || `pihps_export.${format}`;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      showError("Export", error);
    }
  }

  function bindEvents() {
    ["start-date", "end-date", "group-filter", "commodity-filter", "island-filter", "province-filter", "granularity-filter", "outlier-filter"].forEach((id) => {
      $(id).addEventListener("change", () => {
        if (id === "group-filter") {
          populateCommodities();
          refreshCompareOptions();
        }
        if (id === "island-filter") {
          const currentProv = $("province-filter").value;
          const allowed = (state.filters?.provinsi_by_pulau || []).filter((item) => !$("island-filter").value || item.pulau === $("island-filter").value).map((item) => item.provinsi);
          fillSelect("province-filter", allowed, "Semua provinsi");
          if (allowed.includes(currentProv)) $("province-filter").value = currentProv;
          else {
            $("province-filter").value = "";
            state.province = "";
          }
        }
        if (id === "province-filter") state.province = $("province-filter").value;
        refreshData();
      });
    });
    document.querySelectorAll("[data-preset]").forEach((button) => button.addEventListener("click", () => setDatePreset(button.dataset.preset)));
    $("reset-filters").addEventListener("click", resetFilters);
    $("clear-map-filter").addEventListener("click", () => {
      state.province = "";
      $("province-filter").value = "";
      refreshData();
    });
    $("export-csv").addEventListener("click", () => exportData("csv"));
    $("export-xlsx").addEventListener("click", () => exportData("xlsx"));
    $("compare-toggle").addEventListener("change", (event) => {
      state.compare = event.target.checked;
      $("compare-controls").hidden = !state.compare;
      refreshData();
    });
    $("compare-kind").addEventListener("change", () => {
      refreshCompareOptions();
      refreshData();
    });
    ["compare-a", "compare-b"].forEach((id) => $(id).addEventListener("change", () => {
      state.compareA = $("compare-a").value;
      state.compareB = $("compare-b").value;
      refreshData();
    }));
    $("map-metric").addEventListener("change", (event) => {
      state.mapMetric = event.target.value;
      renderMap(cache.disparity);
    });
    document.querySelectorAll("[data-map-view]").forEach((button) => button.addEventListener("click", () => {
      state.mapView = button.dataset.mapView;
      document.querySelectorAll("[data-map-view]").forEach((item) => item.classList.toggle("active", item === button));
      renderMap(cache.disparity);
    }));
    $("cluster-chips").addEventListener("click", (event) => {
      const button = event.target.closest("[data-cluster]");
      if (!button) return;
      state.clusterLabel = state.clusterLabel === button.dataset.cluster ? "" : button.dataset.cluster;
      refreshData();
    });
    $("cluster-rows").addEventListener("click", (event) => {
      const row = event.target.closest("[data-province]");
      if (row) chooseProvince(row.dataset.province);
    });
    document.querySelectorAll("[data-pivot-group]").forEach((button) => button.addEventListener("click", () => {
      state.pivotGroup = button.dataset.pivotGroup;
      state.pivotDrill = false;
      refreshData();
    }));
    $("pivot-search").addEventListener("input", (event) => {
      state.pivotSearch = event.target.value;
      renderPivot(cache.pivot);
    });
    document.querySelector(".pivot-panel thead").addEventListener("click", (event) => {
      const button = event.target.closest("[data-sort]");
      if (!button) return;
      const key = button.dataset.sort;
      state.pivotDirection = state.pivotSort === key ? state.pivotDirection * -1 : (key === "key" ? 1 : -1);
      state.pivotSort = key;
      renderPivot(cache.pivot);
    });
    $("pivot-rows").addEventListener("click", (event) => {
      const row = event.target.closest("[data-island]");
      if (row) pivotDrill(row.dataset.island);
    });
    $("pivot-back").addEventListener("click", () => {
      state.pivotDrill = false;
      state.pivotGroup = "pulau";
      $("island-filter").value = state.pivotPreviousIsland;
      refreshData();
    });
  }

  async function boot() {
    bindEvents();
    if (!BACKUP) {
      try {
        const response = await fetch("./pihps_backup_data.json", { signal: AbortSignal.timeout(5000) });
        if (response.ok) BACKUP = await response.json();
        } catch (error) {
          console.warn("[PIHPS] File backup JSON tidak dapat dimuat", error);
        BACKUP = null;
      }
    }
    try {
      const health = await api("/api/health");
      state.live = true;
      state.health = health;
      setSourceBadge(health.source, false);
      $("last-date").textContent = health.last_date || "—";
      $("rows-daily").textContent = number(health.rows_daily);
      $("rows-monthly").textContent = number(health.rows_monthly);
      $("date-span").textContent = `Rentang data: ${health.first_date || "—"} – ${health.last_date || "—"}`;
      const filters = await api("/api/filters");
      initSelects(filters);
    } catch (error) {
      state.live = false;
      if (!BACKUP) {
        setSourceBadge("", true);
        $("source-badge").textContent = "DATA TIDAK TERSEDIA";
        setNotice(`API tidak dapat dihubungi (${error.message}) dan file backup tidak ditemukan. Jalankan backend atau sediakan dashboard/pihps_backup_data.js.`);
        return;
      }
      state.health = BACKUP.health;
      setSourceBadge("", true);
      $("last-date").textContent = BACKUP.health?.last_date || "—";
      $("rows-daily").textContent = number(BACKUP.health?.rows_daily);
      $("rows-monthly").textContent = number(BACKUP.health?.rows_monthly);
      $("date-span").textContent = `Rentang data: ${BACKUP.health?.first_date || "—"} – ${BACKUP.health?.last_date || "—"}`;
      initSelects(BACKUP.filters);
      setNotice("Mode offline memakai snapshot agregat yang tersimpan. Filter periode/komoditas tidak dapat menghitung ulang observasi harian; export CSV berisi ringkasan snapshot.");
    }
    await getData();
    if (isOffline()) {
      $("granularity-filter").addEventListener("change", () => refreshData());
    }
  }

  boot().catch((error) => {
    showError("Inisialisasi dashboard", error);
    setSourceBadge("", true);
  });
})();
