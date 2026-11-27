const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || "Something went wrong. Please try again.");
  return payload;
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => toast.classList.remove("visible"), 3200);
}

function formatNumber(value, maximumFractionDigits = 0) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits }).format(value);
}

function setFormError(element, message) {
  element.textContent = message || "";
}

function animateCounter(element, target, suffix = "") {
  const duration = 1100;
  const start = performance.now();
  const from = 0;
  function frame(now) {
    const progress = Math.min((now - start) / duration, 1);
    const eased = 1 - (1 - progress) ** 3;
    element.textContent = `${formatNumber(Math.round(from + (target - from) * eased))}${suffix}`;
    if (progress < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

function initCounters() {
  const counter = $("[data-count]");
  const start = () => {
    if (counter.dataset.started) return;
    counter.dataset.started = "true";
    animateCounter(counter, Number(counter.dataset.count), counter.dataset.suffix || "");
  };
  if (!("IntersectionObserver" in window)) {
    start();
    return;
  }
  const observer = new IntersectionObserver((entries) => {
    if (entries.some((entry) => entry.isIntersecting)) {
      start();
      observer.disconnect();
    }
  }, { threshold: 0.3 });
  observer.observe(counter);
}

function initRain() {
  const layer = $(".rain-layer");
  for (let i = 0; i < 75; i += 1) {
    const drop = document.createElement("i");
    drop.className = "rain-drop";
    drop.style.left = `${Math.random() * 100}%`;
    drop.style.animationDuration = `${1.2 + Math.random() * 1.8}s`;
    drop.style.animationDelay = `${Math.random() * -4}s`;
    drop.style.opacity = `${0.2 + Math.random() * 0.6}`;
    layer.append(drop);
  }
}

function initReveal() {
  const targets = $$(".problem-card, .mission-banner, .calculator-layout, .recommendation-card, .tank-card, .monitor-side, .chart-card, .manual-rain-card, .community-stats, .building-list-card, .add-building-card, .recharge-card, .team-card, .account-panel, .contact-form");
  targets.forEach((element) => element.classList.add("reveal"));
  if (!("IntersectionObserver" in window)) {
    targets.forEach((element) => element.classList.add("is-visible"));
    return;
  }
  const observer = new IntersectionObserver((entries, instance) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        instance.unobserve(entry.target);
      }
    });
  }, { threshold: 0.1 });
  targets.forEach((element) => observer.observe(element));
}

const calculatorForm = $("#calculatorForm");
const recommendationList = $("#recommendationList");

function calculatorValues() {
  return {
    roof_area: Number($("#roofArea").value),
    rainfall: Number($("#rainfallInput").value),
    coefficient: Number($("#roofMaterial").value),
    tank_capacity: Number($("#tankCapacity").value),
  };
}

function renderRecommendations(items) {
  recommendationList.replaceChildren();
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "recommendation-card";
    const icon = document.createElement("span");
    icon.textContent = item.kind === "overflow" ? "⌁" : item.kind === "recharge" ? "↓" : "↗";
    const heading = document.createElement("h4");
    heading.textContent = item.title;
    const detail = document.createElement("p");
    detail.textContent = item.detail;
    card.append(icon, heading, detail);
    recommendationList.append(card);
  });
}

calculatorForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = $("#calculatorError");
  setFormError(error, "");
  const data = calculatorValues();
  try {
    const payload = await api("/api/calculator", { method: "POST", body: JSON.stringify(data) });
    const result = payload.result;
    $("#harvestResult").innerHTML = `${formatNumber(result.harvestable_liters)}<small> L</small>`;
    $("#storedResult").innerHTML = `${formatNumber(result.stored_liters)} <small>L</small>`;
    $("#overflowResult").innerHTML = `${formatNumber(result.overflow_liters)} <small>L</small>`;
    $("#rechargeResult").innerHTML = `${formatNumber(result.recharge_liters)} <small>L</small>`;
    $("#meterCapacityLabel").textContent = `Capacity · ${formatNumber(result.storage_capacity_liters)} L`;
    const fill = result.harvestable_liters
      ? Math.min((result.stored_liters / result.harvestable_liters) * 100, 100)
      : 0;
    $("#resultMeterFill").style.width = `${fill}%`;
    renderRecommendations(payload.recommendations.items);
  } catch (requestError) {
    setFormError(error, requestError.message);
  }
});

let rainSeries = {
  daily: { title: "Rainfall, day by day", labels: ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"], values: [0, 3, 0, 8, 14, 2, 0, 19, 7, 0, 12, 4] },
  weekly: { title: "This week, at a glance", labels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], values: [4, 12, 0, 21, 8, 17, 6] },
  monthly: { title: "Rainfall across the month", labels: ["Wk 1", "Wk 2", "Wk 3", "Wk 4"], values: [36, 58, 24, 71] },
};

const chartCanvas = $("#rainfallChart");
let chartPoints = [];

function drawRainChart() {
  const context = chartCanvas.getContext("2d");
  const rect = chartCanvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const scale = window.devicePixelRatio || 1;
  chartCanvas.width = Math.round(rect.width * scale);
  chartCanvas.height = Math.round(rect.height * scale);
  context.setTransform(scale, 0, 0, scale, 0, 0);
  const width = rect.width;
  const height = rect.height;
  const chart = rainSeries[$("#rainfallPeriod").value];
  const padding = { left: 10, right: 12, top: 20, bottom: 30 };
  const innerWidth = width - padding.left - padding.right;
  const innerHeight = height - padding.top - padding.bottom;
  const max = Math.max(25, Math.ceil(Math.max(...chart.values) / 25) * 25);
  context.clearRect(0, 0, width, height);
  context.font = "9px DM Sans, sans-serif";
  context.textBaseline = "middle";
  for (let row = 0; row <= 4; row += 1) {
    const y = padding.top + innerHeight * row / 4;
    context.beginPath();
    context.strokeStyle = "rgba(224,255,242,.09)";
    context.lineWidth = 1;
    context.moveTo(padding.left, y);
    context.lineTo(width - padding.right, y);
    context.stroke();
    context.fillStyle = "#71847a";
    context.textAlign = "left";
    context.fillText(`${Math.round(max * (1 - row / 4))}`, padding.left, y - 9);
  }
  const step = innerWidth / chart.values.length;
  const barWidth = Math.min(20, step * 0.44);
  chartPoints = [];
  chart.values.forEach((value, index) => {
    const x = padding.left + step * index + step / 2;
    const barHeight = (value / max) * innerHeight;
    const y = padding.top + innerHeight - barHeight;
    const gradient = context.createLinearGradient(0, y, 0, padding.top + innerHeight);
    gradient.addColorStop(0, "#b8f17d");
    gradient.addColorStop(1, "rgba(82,207,166,.18)");
    context.fillStyle = gradient;
    context.beginPath();
    context.roundRect(x - barWidth / 2, y, barWidth, Math.max(2, barHeight), [3, 3, 0, 0]);
    context.fill();
    context.fillStyle = "#84968b";
    context.textAlign = "center";
    context.fillText(chart.labels[index], x, height - 12);
    chartPoints.push({ x, y, value, label: chart.labels[index] });
  });
  const total = chart.values.reduce((sum, value) => sum + value, 0);
  $("#rainTotal").textContent = formatNumber(total);
  $("#chartTitle").textContent = chart.title;
}

async function refreshWeather() {
  try {
    const data = await api("/api/weather");
    rainSeries = data.series;
    $("#weatherMode").textContent = data.mode === "live" ? "LIVE WEATHER PROVIDER" : "SAMPLE DATA · DEMO MODE";
    $("#weatherSourceHeading").textContent = data.mode === "live"
      ? "RAINFALL HISTORY · LIVE PROVIDER"
      : "RAINFALL HISTORY · SAMPLE DATA";
    drawRainChart();
  } catch (error) {
    $("#weatherMode").textContent = "WEATHER PROVIDER UNAVAILABLE";
    $("#weatherSourceHeading").textContent = "RAINFALL HISTORY · SAMPLE DATA";
    showToast(error.message);
  }
}

$("#rainfallPeriod").addEventListener("change", drawRainChart);
window.addEventListener("resize", drawRainChart);
chartCanvas.addEventListener("pointermove", (event) => {
  const bounds = chartCanvas.getBoundingClientRect();
  const x = event.clientX - bounds.left;
  const point = chartPoints.reduce((closest, candidate) =>
    Math.abs(candidate.x - x) < Math.abs(closest.x - x) ? candidate : closest, chartPoints[0]);
  const tooltip = $("#chartTooltip");
  if (point) {
    tooltip.textContent = `${point.label} · ${point.value} mm`;
    tooltip.style.left = `${point.x}px`;
    tooltip.style.top = `${Math.max(point.y, 22)}px`;
    tooltip.style.display = "block";
  }
});
chartCanvas.addEventListener("pointerleave", () => { $("#chartTooltip").style.display = "none"; });

$("#manualRainForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const rainfall = Number($("#manualRainfall").value);
  if (!Number.isFinite(rainfall) || rainfall < 0 || rainfall > 10000) {
    $("#manualRainResult").textContent = "Enter rainfall from 0 to 10,000 mm.";
    return;
  }
  const area = Number($("#roofArea").value);
  const coefficient = Number($("#roofMaterial").value);
  const estimate = rainfall * area * coefficient;
  $("#manualRainResult").textContent = `Estimated yield for this rainfall: ${formatNumber(estimate)} L · estimate`;
});

function renderBuildings(buildings) {
  const list = $("#buildingList");
  list.replaceChildren();
  const largest = Math.max(1, ...buildings.map((building) => Number(building.contribution_liters)));
  buildings.slice(0, 8).forEach((building) => {
    const row = document.createElement("div");
    row.className = "building-row";
    const identity = document.createElement("div");
    const name = document.createElement("span");
    name.className = "building-name";
    name.textContent = building.name;
    const type = document.createElement("span");
    type.className = "building-type";
    type.textContent = `${building.building_type}${building.demo ? " · sample" : ""}`;
    identity.append(name, type);
    const bar = document.createElement("div");
    bar.className = "building-bar";
    const barFill = document.createElement("span");
    barFill.style.width = `${Math.max(3, Number(building.contribution_liters) / largest * 100)}%`;
    bar.append(barFill);
    const value = document.createElement("div");
    value.className = "building-value";
    value.innerHTML = `${formatNumber(Number(building.contribution_liters) / 1000, 1)} <small>kL</small>`;
    row.append(identity, bar, value);
    list.append(row);
  });
  if (!buildings.length) list.textContent = "No building contributions yet.";
}

async function refreshCommunity() {
  const [dashboard, buildingPayload] = await Promise.all([api("/api/dashboard"), api("/api/buildings")]);
  Object.entries(dashboard).forEach(([key, value]) => {
    const target = $(`[data-stat="${key}"]`);
    if (!target || typeof value !== "number") return;
    if (!target.dataset.counted) {
      target.dataset.counted = "true";
      animateCounter(target, value);
    } else {
      target.textContent = formatNumber(value);
    }
  });
  renderBuildings(buildingPayload.buildings);
  const userBuildings = $("#userBuildingList");
  if (userBuildings && dashboard.user_buildings) {
    userBuildings.textContent = dashboard.user_buildings.length
      ? dashboard.user_buildings.map((building) => `${building.name} · ${formatNumber(building.contribution_liters / 1000, 1)} kL estimated`).join("  /  ")
      : "No buildings added yet.";
  }
}

$("#buildingForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = $("#buildingError");
  setFormError(error, "");
  const form = new FormData(event.currentTarget);
  const data = Object.fromEntries(form.entries());
  ["roof_area", "annual_rainfall", "coefficient"].forEach((key) => { data[key] = Number(data[key]); });
  try {
    const payload = await api("/api/buildings", { method: "POST", body: JSON.stringify(data) });
    event.currentTarget.reset();
    $("#buildingArea").value = 180;
    $("#buildingRainfall").value = 850;
    await refreshCommunity();
    showToast(`${payload.building.name} added to the community estimate.`);
  } catch (requestError) {
    setFormError(error, requestError.message);
  }
});

const authDialog = $("#authDialog");
function openAuth(mode = "login") {
  switchAuthTab(mode);
  authDialog.showModal();
}

function switchAuthTab(mode) {
  $$(".auth-tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.authTab === mode));
  $("#loginForm").classList.toggle("hidden", mode !== "login");
  $("#registerForm").classList.toggle("hidden", mode !== "register");
  $("#authTitle").textContent = mode === "login" ? "Welcome back." : "Start your water-wise journey.";
  $(".auth-subtitle").textContent = mode === "login" ? "Your water-wise workspace is waiting." : "Create your RainWise project account.";
  setFormError($("#authFeedback"), "");
}

$$(".auth-tab").forEach((tab) => tab.addEventListener("click", () => switchAuthTab(tab.dataset.authTab)));
$("#accountButton").addEventListener("click", () => openAuth("login"));
$("#accountCta").addEventListener("click", () => openAuth("register"));
$("#dashboardSignIn").addEventListener("click", () => openAuth("login"));
$("#dialogClose").addEventListener("click", () => authDialog.close());
authDialog.addEventListener("click", (event) => {
  if (event.target === authDialog) authDialog.close();
});

async function updateSignedInUser(user) {
  $("#dashboardEmpty").classList.toggle("hidden", Boolean(user));
  $("#dashboardUser").classList.toggle("hidden", !user);
  $("#accountButton").textContent = user ? user.name.split(" ")[0] : "Sign in";
  if (user) {
    $("#userGreeting").textContent = `Hello, ${user.name.split(" ")[0]}.`;
    $("#profileName").value = user.name;
  }
  await refreshCommunity();
}

async function loadCurrentUser() {
  try {
    const { user } = await api("/api/auth/me");
    await updateSignedInUser(user);
  } catch (error) {
    showToast(error.message);
    refreshCommunity().catch((communityError) => showToast(communityError.message));
  }
}

$("#loginForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  setFormError($("#authFeedback"), "");
  try {
    const user = await api("/api/auth/login", { method: "POST", body: JSON.stringify({
      email: $("#loginEmail").value,
      password: $("#loginPassword").value,
    }) });
    await updateSignedInUser(user.user);
    authDialog.close();
    event.currentTarget.reset();
    showToast("You’re signed in to RainWise.");
  } catch (error) {
    setFormError($("#authFeedback"), error.message);
  }
});

$("#registerForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  setFormError($("#authFeedback"), "");
  try {
    const user = await api("/api/auth/register", { method: "POST", body: JSON.stringify({
      name: $("#registerName").value,
      email: $("#registerEmail").value,
      password: $("#registerPassword").value,
    }) });
    await updateSignedInUser(user.user);
    authDialog.close();
    event.currentTarget.reset();
    showToast("Your RainWise account is ready.");
  } catch (error) {
    setFormError($("#authFeedback"), error.message);
  }
});

$("#logoutButton").addEventListener("click", async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
    await updateSignedInUser(null);
    showToast("You’re signed out.");
  } catch (error) {
    $("#profileMessage").textContent = error.message;
  }
});

$("#profileForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  setFormError($("#profileMessage"), "");
  try {
    const result = await api("/api/auth/profile", {
      method: "PATCH",
      body: JSON.stringify({ name: $("#profileName").value }),
    });
    await updateSignedInUser(result.user);
    $("#profileMessage").textContent = "Profile updated.";
  } catch (error) {
    setFormError($("#profileMessage"), error.message);
  }
});

$("#contactForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const feedback = $("#contactFeedback");
  setFormError(feedback, "");
  const form = Object.fromEntries(new FormData(event.currentTarget).entries());
  try {
    const result = await api("/api/contact", { method: "POST", body: JSON.stringify(form) });
    feedback.textContent = result.message;
    feedback.style.color = "var(--mint)";
    event.currentTarget.reset();
  } catch (error) {
    feedback.style.color = "";
    setFormError(feedback, error.message);
  }
});

function renderSensor(reading, mode) {
  const isDemo = mode !== "hardware";
  const height = Number(reading.tank_height_cm);
  const levelCm = Number(reading.level_cm);
  const capacity = Number(reading.tank_capacity_liters);
  const percentage = Math.max(0, Math.min(100, levelCm / height * 100));
  const currentLiters = capacity * percentage / 100;
  const remaining = capacity - currentLiters;
  const status = percentage <= 20 ? "Low level" : percentage >= 85 ? "Near overflow" : "Normal level";
  const near = status === "Near overflow";
  const low = status === "Low level";
  $("#tankWater").style.height = `${percentage}%`;
  $("#tankPercent").textContent = `${Math.round(percentage)}%`;
  $("#tankLevel").innerHTML = `${formatNumber(currentLiters)} <small>L</small>`;
  $("#tankRemaining").innerHTML = `${formatNumber(remaining)} <small>L</small>`;
  $("#tankCapacityDisplay").innerHTML = `${formatNumber(capacity)} <small>L</small>`;
  $("#tankStatus").innerHTML = `<i class="status-dot"></i> ${status}`;
  $("#tankStatus").classList.toggle("near", near);
  $("#tankStatus").classList.toggle("low", low);
  $("#statusTitle").textContent = near ? "Overflow risk" : low ? "Level is running low" : "Tank level is healthy";
  $("#statusDescription").textContent = near
    ? "Tank is near capacity. Check the overflow outlet and use stored water if appropriate."
    : low
      ? "There is limited stored water. Review demand and consider your next collection opportunity."
      : "There is useful water in reserve. Keep the inlet, outlet and tank cover in good condition.";
  $("#overflowAlert").classList.toggle("near", near);
  const isStale = !isDemo && reading.stale;
  $("#sensorMode").innerHTML = `<span class="status-dot"></span><span>${isDemo ? "DEMO MODE · SIMULATED" : isStale ? "HARDWARE DATA · STALE" : "LIVE MODE · HARDWARE"}</span>`;
  $("#sensorUpdated").textContent = reading.updated_at
    ? `Updated ${new Date(reading.updated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}${isStale ? " · stale" : ""}`
    : "Simulated just now";
}

function demoReading() {
  const seconds = Date.now() / 1000;
  const percent = 55 + Math.sin(seconds / 29) * 18 + Math.sin(seconds / 11) * 4;
  return {
    level_cm: Math.round(180 * percent / 100),
    tank_height_cm: 180,
    tank_capacity_liters: 1000,
    source: "demo",
  };
}

async function refreshSensor() {
  try {
    const result = await api("/api/sensor/latest");
    if (result.reading && result.mode === "hardware") {
      renderSensor(result.reading, "hardware");
    } else {
      renderSensor(demoReading(), "demo");
    }
  } catch (error) {
    $("#sensorMode").innerHTML = `<span class="status-dot"></span><span>CONNECTION ERROR</span>`;
    $("#statusTitle").textContent = "Sensor service unavailable";
    $("#statusDescription").textContent = error.message;
    $("#tankStatus").textContent = "Unable to update";
  }
}

const menuToggle = $("#menuToggle");
menuToggle.addEventListener("click", () => {
  const open = menuToggle.getAttribute("aria-expanded") !== "true";
  menuToggle.setAttribute("aria-expanded", String(open));
  $("#mainNav").classList.toggle("open", open);
});
$$(".main-nav a").forEach((link) => link.addEventListener("click", () => {
  menuToggle.setAttribute("aria-expanded", "false");
  $("#mainNav").classList.remove("open");
}));

initRain();
initReveal();
initCounters();
drawRainChart();
refreshWeather();
calculatorForm.requestSubmit();
loadCurrentUser();
refreshSensor();
window.setInterval(refreshSensor, 5000);
