"use strict";

const drawer = document.querySelector("[data-filter-drawer]");
if (drawer) {
  const narrow = matchMedia("(max-width: 760px)");
  const syncDrawer = () => { drawer.open = !narrow.matches || drawer.hasAttribute("data-keep-open"); };
  narrow.addEventListener("change", syncDrawer);
  syncDrawer();
}

document.querySelectorAll("[data-photo]").forEach((image) => {
  const show = () => image.closest(".photo").classList.add("photo-loaded");
  const hide = () => { image.hidden = true; };
  image.addEventListener("load", show, {once: true});
  image.addEventListener("error", hide, {once: true});
  if (image.complete) {
    if (image.naturalWidth) show();
    else hide();
  }
});

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

document.querySelectorAll("[data-markets-url]").forEach((form) => {
  const country = form.querySelector("[data-country]");
  const market = form.querySelector("[data-market]");
  let pending;
  country.addEventListener("change", async () => {
    if (pending) pending.abort();
    pending = new AbortController();
    const responseFor = pending;
    market.replaceChildren(new Option("Todos los mercados", ""));
    market.disabled = true;
    try {
      const url = new URL(form.dataset.marketsUrl, location.origin);
      url.searchParams.set("country", country.value);
      const response = await fetch(url, {signal: responseFor.signal});
      if (!response.ok) throw new Error("Market options unavailable");
      const markets = await response.json();
      if (responseFor === pending) markets.forEach((value) => market.add(new Option(value, value)));
    } catch (error) {
      if (error.name !== "AbortError") market.add(new Option("Aplica filtros para recargar opciones", "", false, false));
    } finally {
      if (responseFor === pending) market.disabled = false;
    }
  });
});

document.querySelector("[data-amenity-search]")?.addEventListener("input", (event) => {
  const needle = event.target.value.toLocaleLowerCase();
  document.querySelectorAll("#amenities option").forEach((option) => {
    option.hidden = !option.selected && !option.text.toLocaleLowerCase().includes(needle);
  });
});

document.querySelectorAll("[data-map]").forEach((node) => {
  if (!window.L) return;
  const pick = node.dataset.map === "pick";
  const details = node.closest("details");
  const latitude = details?.querySelector("[data-latitude]");
  const longitude = details?.querySelector("[data-longitude]");
  const initialLat = pick ? latitude.value : node.dataset.lat;
  const initialLng = pick ? longitude.value : node.dataset.lng;
  const hasPoint = initialLat !== "" && initialLng !== ""
    && Number.isFinite(Number(initialLat)) && Number.isFinite(Number(initialLng))
    && Math.abs(Number(initialLat)) <= 90 && Math.abs(Number(initialLng)) <= 180;
  const center = hasPoint ? [Number(initialLat), Number(initialLng)] : [20, 0];
  const map = L.map(node, {scrollWheelZoom: false}).setView(center, hasPoint ? 13 : 1);
  node.querySelector("span")?.remove();
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  let marker = hasPoint ? L.circleMarker(center, {color: "#00665c", radius: 8}).addTo(map) : null;
  if (!pick) return;
  const resizeMap = () => { if (details.open && drawer?.open) map.invalidateSize(); };
  details.addEventListener("toggle", resizeMap);
  drawer?.addEventListener("toggle", resizeMap);
  map.on("click", (event) => {
    const point = event.latlng.wrap();
    latitude.value = point.lat.toFixed(5);
    longitude.value = point.lng.toFixed(5);
    if (marker) marker.setLatLng(point);
    else marker = L.circleMarker(point, {color: "#00665c", radius: 8}).addTo(map);
  });
});

function wrapLabel(label, maxLength) {
  const words = label.split(/\s+/);
  const lines = [""];
  for (const word of words) {
    const line = lines[lines.length - 1];
    if (line && line.length + word.length + 1 > maxLength) lines.push(word);
    else lines[lines.length - 1] = line ? line + " " + word : word;
  }
  return lines.length > 2 ? [lines[0], lines[1] + "…"] : lines;
}

document.querySelectorAll("[data-chart]").forEach((node) => {
  const canvas = node.querySelector("canvas");
  if (!canvas) return;
  if (!window.Chart) {
    canvas.parentElement.hidden = true;
    node.querySelector("details").open = true;
    return;
  }
  const chart = JSON.parse(node.dataset.chart);
  canvas.parentElement.style.height = (chart.vertical ? 235 : Math.max(133, 52 + chart.labels.length * 33)) + "px";
  const labelAxis = {
    ticks: {
      autoSkip: false,
      maxRotation: 0,
      color: "#43554a",
      callback(value) {
        const length = chart.vertical ? 13 : this.chart.width < 380 ? 17 : 26;
        return wrapLabel(this.getLabelForValue(value), length);
      },
    },
    grid: {display: false},
  };
  const numericAxis = {
    beginAtZero: true,
    ...(chart.metric === "average_rating" ? {max: 100} : {}),
    ticks: {
      maxTicksLimit: 6,
      ...(chart.metric === "count" ? {precision: 0} : {}),
      color: "#52635b",
    },
    grid: {color: "#ecece4"},
  };
  const number = new Intl.NumberFormat("es-ES", {maximumFractionDigits: 2});
  new Chart(canvas, {
    type: "bar",
    data: {labels: chart.labels, datasets: [{
      label: chart.unit, data: chart.values, backgroundColor: chart.vertical ? "#97462e" : "#286451",
      borderRadius: 4, maxBarThickness: chart.vertical ? 44 : 17,
    }]},
    options: {
      animation: false,
      indexAxis: chart.vertical ? "x" : "y", responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: {display: false},
        tooltip: {callbacks: {
          label(context) {
            const value = context.raw;
            return value === null ? "Sin dato" : number.format(value) + " · " + chart.unit;
          },
        }},
      },
      scales: chart.vertical ? {x: labelAxis, y: numericAxis} : {x: numericAxis, y: labelAxis},
    },
  });
});
