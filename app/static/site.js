"use strict";

const drawer = document.querySelector("[data-filter-drawer]");
if (drawer) {
  const narrow = matchMedia("(max-width: 760px)");
  const syncDrawer = () => { drawer.open = !narrow.matches || drawer.hasAttribute("data-keep-open"); };
  narrow.addEventListener("change", syncDrawer);
  syncDrawer();
}

const photoControl = document.querySelector("[data-show-without-photo]");
const photoGrid = document.querySelector("[data-photo-filter-grid]");
const photoStatus = document.querySelector("[data-photo-filter-status]");
const photoPreference = "airbnb-explorer-show-without-photo";
const unavailableCards = new Set();
const photoCount = new Intl.NumberFormat("es-ES");

function updatePhotoVisibility() {
  const hide = !photoControl.checked;
  unavailableCards.forEach((card) => { card.hidden = hide; });
  const count = unavailableCards.size;
  if (!hide || !count) {
    photoStatus.textContent = "";
  } else if (count === photoGrid.children.length) {
    photoStatus.textContent = "Todas las fotos de esta página están indisponibles. Puedes mostrarlas desde los filtros.";
  } else {
    photoStatus.textContent = count === 1
      ? "Se ocultó 1 alojamiento sin foto en esta página."
      : "Se ocultaron " + photoCount.format(count) + " alojamientos sin foto en esta página.";
  }
}

function markPhotoUnavailable(figure) {
  const card = figure.closest("[data-photo-filter-grid] > .listing-card");
  if (!card || !photoControl) return;
  unavailableCards.add(card);
  updatePhotoVisibility();
}

if (photoControl && photoGrid) {
  photoControl.closest("[data-photo-filter]").hidden = false;
  try {
    photoControl.checked = sessionStorage.getItem(photoPreference) === "true";
  } catch {
    // The checkbox remains usable on this page if browser storage is disabled.
  }
  photoControl.addEventListener("change", () => {
    updatePhotoVisibility();
    try {
      sessionStorage.setItem(photoPreference, String(photoControl.checked));
    } catch {
      // The visible results were already updated.
    }
  });
  photoGrid.querySelectorAll(".photo:not(:has([data-photo]))").forEach(markPhotoUnavailable);
}

document.querySelectorAll("[data-photo]").forEach((image) => {
  const fallbacks = JSON.parse(image.dataset.photoFallbacks);
  const show = () => {
    image.hidden = false;
    image.closest(".photo").classList.add("photo-loaded");
  };
  const recover = () => {
    const next = fallbacks.shift();
    if (next) image.src = next;
    else {
      image.hidden = true;
      markPhotoUnavailable(image.closest(".photo"));
    }
  };
  image.addEventListener("load", show, {once: true});
  image.addEventListener("error", recover);
  if (image.complete) {
    if (image.naturalWidth) show();
    else recover();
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
  let marker = hasPoint ? L.circleMarker(center, {color: "#245ba6", fillColor: "#3b82f6", fillOpacity: 0.75, radius: 8}).addTo(map) : null;
  if (!pick) return;
  const resizeMap = () => { if (details.open && drawer?.open) map.invalidateSize(); };
  details.addEventListener("toggle", resizeMap);
  drawer?.addEventListener("toggle", resizeMap);
  map.on("click", (event) => {
    const point = event.latlng.wrap();
    latitude.value = point.lat.toFixed(5);
    longitude.value = point.lng.toFixed(5);
    if (marker) marker.setLatLng(point);
    else marker = L.circleMarker(point, {color: "#245ba6", fillColor: "#3b82f6", fillOpacity: 0.75, radius: 8}).addTo(map);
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
    canvas.closest(".chart-scroll").hidden = true;
    node.querySelector("details").open = true;
    return;
  }
  const chart = JSON.parse(node.dataset.chart);
  if (node.hasAttribute("data-price-bands")) {
    chart.labels = chart.labels.map((label) => label.includes(" a menos de ")
      ? label.replace(" a menos de ", " € a menos de ") + " €"
      : label);
  }
  const appearance = getComputedStyle(node);
  const color = appearance.getPropertyValue("--chart").trim() || "#3a73be";
  const height = chart.vertical ? 222 : Math.max(124, 56 + chart.labels.length * 33);
  canvas.parentElement.style.height = height + "px";
  const scroll = canvas.closest(".chart-scroll");
  if (height > scroll.clientHeight) {
    scroll.tabIndex = 0;
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-label", "Desplazar gráfico: " + node.querySelector("h3").textContent);
  }
  const labelAxis = {
    ticks: {
      autoSkip: false,
      maxRotation: 0,
      color: "#34435d",
      font: {size: 13},
      callback(value) {
        const length = chart.vertical ? 13 : this.chart.width < 380 ? 17 : 26;
        return wrapLabel(this.getLabelForValue(value), length);
      },
    },
    grid: {display: false},
  };
  const number = new Intl.NumberFormat("es-ES", {
    useGrouping: "always",
    maximumFractionDigits: chart.metric === "count" ? 0 : 2,
  });
  const formatValue = (value) => number.format(value) + (chart.metric === "average_price" ? "\u00a0€" : "");
  const numericAxis = {
    beginAtZero: true,
    ...(chart.metric === "average_rating" ? {max: 100} : {}),
    ticks: {
      maxTicksLimit: 6,
      ...(chart.metric === "count" ? {precision: 0} : {}),
      color: "#526079",
      font: {size: 13},
      callback: formatValue,
    },
    grid: {color: "#e5eaf2"},
  };
  new Chart(canvas, {
    type: "bar",
    data: {labels: chart.labels, datasets: [{
      label: chart.unit, data: chart.values, backgroundColor: color,
      borderRadius: 6, maxBarThickness: chart.vertical ? 49 : 16,
    }]},
    options: {
      animation: false,
      font: {family: appearance.fontFamily, size: 14},
      indexAxis: chart.vertical ? "x" : "y", responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: {display: false},
        tooltip: {backgroundColor: "#182438", padding: 11, displayColors: false, callbacks: {
          title(items) { return chart.labels[items[0].dataIndex]; },
          label(context) {
            const value = context.raw;
            return value === null ? "Sin dato" : formatValue(value) + " · " + chart.unit;
          },
        }},
      },
      scales: chart.vertical ? {x: labelAxis, y: numericAxis} : {x: numericAxis, y: labelAxis},
    },
  });
});
