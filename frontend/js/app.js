/* ==========================================================================
   CensoAcosta — Lógica Frontend (100% local / offline)
   ========================================================================== */

const $ = (id) => document.getElementById(id);

const BOMBONA_TIPOS = ["10 kg", "18 kg", "27 kg", "43 kg"];

const VIEW_META = {
  inicio: {
    title: "Resumen Comunitario",
    subtitle: "Indicadores generales, gráficos y padrón de habitantes",
  },
  cuaderno: {
    title: "Cuaderno por Calle",
    subtitle:
      "Vista jerárquica de viviendas, servicios, familias e integrantes",
  },
  "reg-vivienda": {
    title: "Gestión de Vivienda",
    subtitle:
      "Registro y actualización de inmuebles, servicios y gas doméstico",
  },
  "reg-habitante": {
    title: "Gestión de Habitante",
    subtitle: "Datos personales, educación, salud T(x) y misiones",
  },
  documentos: {
    title: "Documentos PDF",
    subtitle: "Constancias de residencia y fichas familiares censales",
  },
  exportar: {
    title: "Exportar y Respaldo",
    subtitle: "Reporte Excel integral de 5 hojas y copia de seguridad SQLite",
  },
  catalogos: {
    title: "Catálogos y Configuración",
    subtitle:
      "Calles, misiones, centros de votación y datos del Consejo Comunal",
  },
  usuarios: {
    title: "Seguridad y Usuarios",
    subtitle: "Cambio de contraseña, gestión de voceros y control de roles",
  },
};

const state = {
  user: null,
  token: null,
  currentView: "inicio",
  activeCalleId: null,
  selectedHabitante: null,
  allCollapsed: false,
  calles: [],
  misiones: [],
  centrosVotacion: [],
  viviendas: [],
  habitantes: [],
  config: null,
};

let toastTimer = null;
let searchTimer = null;
let activeDialogResolver = null;
let activeDialogMode = "confirm";

// ==========================================================================
// Utilidades
// ==========================================================================
function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getInitials(nombres, apellidos = "") {
  const n = (nombres || "").trim()[0] || "";
  const a = (apellidos || "").trim()[0] || "";
  const pair = (n + a).toUpperCase();
  return pair || (nombres || "U").trim().slice(0, 2).toUpperCase();
}

function showToast(message, type = "success") {
  const el = $("toast");
  el.textContent = message;
  el.className = `toast ${type === "error" ? "toast-error" : "toast-success"}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.classList.add("hidden");
  }, 3400);
}

function formatApiError(data, fallback = "Error en la solicitud") {
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length) {
    return data.detail
      .map((err) => {
        const loc = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : "";
        return loc ? `${loc}: ${err.msg}` : err.msg;
      })
      .join(" | ");
  }
  return fallback;
}

async function api(url, opts = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(opts.headers || {}),
  };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const res = await fetch(url, { ...opts, headers });
  const data = await res.json().catch(() => null);
  if (res.status === 401 && url !== "/auth/login") {
    logoutApp();
    throw new Error(
      formatApiError(data, "Sesión expirada. Inicia sesión nuevamente."),
    );
  }
  if (!res.ok) {
    throw new Error(formatApiError(data, `Error HTTP ${res.status}`));
  }
  return data;
}

async function apiDownload(url, fallbackFilename) {
  const headers = {};
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const res = await fetch(url, { headers });
  if (res.status === 401) {
    logoutApp();
    throw new Error("Sesión expirada. Inicia sesión nuevamente.");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(formatApiError(data, `Error HTTP ${res.status}`));
  }

  const blob = await res.blob();
  let filename = fallbackFilename;
  const cd = res.headers.get("Content-Disposition") || "";
  const match = cd.match(/filename="?([^"]+)"?/i);
  if (match && match[1]) filename = match[1];

  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  return filename;
}

function formatBombonas(bombonas) {
  if (!bombonas || !bombonas.length) return "Sin bombonas";
  return bombonas.map((b) => `${b.tipo_bombona} (${b.cantidad})`).join(", ");
}

function estadoClass(estado) {
  if (estado === "Terreno Baldío") return "estado-baldio";
  if (estado === "Casa Deshabitada") return "estado-deshabitada";
  return "";
}

function estadoBadge(estado) {
  if (estado === "Terreno Baldío")
    return `<span class="badge badge-amber">${esc(estado)}</span>`;
  if (estado === "Casa Deshabitada")
    return `<span class="badge badge-slate">${esc(estado)}</span>`;
  return `<span class="badge badge-green">${esc(estado)}</span>`;
}

// ==========================================================================
// Tema Claro / Oscuro y Sidebar Móvil
// ==========================================================================
function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.setAttribute(
    "data-theme",
    isDark ? "dark" : "light",
  );
  localStorage.setItem("censo_theme", isDark ? "dark" : "light");
  $("theme-icon-sun").classList.toggle("hidden", !isDark);
  $("theme-icon-moon").classList.toggle("hidden", isDark);
}

function openSidebar() {
  $("sidebar").classList.add("open");
  $("sidebar-backdrop").classList.remove("hidden");
}

function closeSidebar() {
  $("sidebar").classList.remove("open");
  $("sidebar-backdrop").classList.add("hidden");
}

// ==========================================================================
// Modal Reutilizable (Sustituye confirm() y prompt() nativos)
// ==========================================================================
function openConfirm({
  title = "Confirmar acción",
  message = "¿Deseas continuar?",
  confirmText = "Confirmar",
  danger = false,
}) {
  return new Promise((resolve) => {
    activeDialogResolver = resolve;
    activeDialogMode = "confirm";
    $("dialog-title").textContent = title;
    $("dialog-message").textContent = message;
    $("dialog-input-wrap").classList.add("hidden");
    $("dialog-input").required = false;
    const btn = $("dialog-confirm");
    btn.textContent = confirmText;
    btn.className = `btn btn-sm ${danger ? "btn-danger" : "btn-primary"}`;
    $("dialog-modal").classList.remove("hidden");
    btn.focus();
  });
}

function openPrompt({
  title = "Editar valor",
  message = "",
  defaultValue = "",
  placeholder = "",
  confirmText = "Guardar",
}) {
  return new Promise((resolve) => {
    activeDialogResolver = resolve;
    activeDialogMode = "prompt";
    $("dialog-title").textContent = title;
    $("dialog-message").textContent = message;
    $("dialog-input-wrap").classList.remove("hidden");
    const input = $("dialog-input");
    input.value = defaultValue;
    input.placeholder = placeholder;
    input.required = true;
    const btn = $("dialog-confirm");
    btn.textContent = confirmText;
    btn.className = "btn btn-sm btn-primary";
    $("dialog-modal").classList.remove("hidden");
    input.focus();
    input.select();
  });
}

function closeDialog(result) {
  $("dialog-modal").classList.add("hidden");
  if (activeDialogResolver) {
    const resolver = activeDialogResolver;
    activeDialogResolver = null;
    resolver(result);
  }
}

// ==========================================================================
// Carga de Catálogos Compartidos
// ==========================================================================
async function loadSharedCatalogs() {
  const [calles, misiones, cvs, config] = await Promise.all([
    api("/calles"),
    api("/misiones"),
    api("/centros-votacion"),
    api("/config-comunidad"),
  ]);
  state.calles = calles;
  state.misiones = misiones;
  state.centrosVotacion = cvs;
  state.config = config;

  if (config && (config.sector || config.nombre_consejo)) {
    $("header-sector").textContent = config.sector || config.nombre_consejo;
  }

  const filterCalle = $("filter-calle");
  const prevCalle = filterCalle.value;
  filterCalle.innerHTML =
    `<option value="">Todas las calles</option>` +
    calles
      .map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`)
      .join("");
  filterCalle.value = prevCalle;

  const filterMision = $("filter-mision");
  const prevMision = filterMision.value;
  filterMision.innerHTML =
    `<option value="">Todas las misiones</option>` +
    misiones
      .map((m) => `<option value="${m.id}">${esc(m.nombre)}</option>`)
      .join("");
  filterMision.value = prevMision;

  const vivCalle = $("viv-calle");
  const prevVivCalle = vivCalle.value;
  vivCalle.innerHTML = calles.length
    ? calles
        .map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`)
        .join("")
    : `<option value="">Crea una calle primero en Catálogos</option>`;
  if (
    prevVivCalle &&
    calles.some((c) => String(c.id) === String(prevVivCalle))
  ) {
    vivCalle.value = prevVivCalle;
  }

  const habCv = $("hab-cv");
  const prevCv = habCv.value;
  habCv.innerHTML =
    `<option value="">Ninguno / No inscrito</option>` +
    cvs
      .map((cv) => `<option value="${cv.id}">${esc(cv.nombre)}</option>`)
      .join("");
  habCv.value = prevCv;

  renderHabitanteMisionesGrid([]);
}

// ==========================================================================
// Navegación
// ==========================================================================
const VIEWS = [
  "inicio",
  "cuaderno",
  "reg-vivienda",
  "reg-habitante",
  "catalogos",
  "documentos",
  "exportar",
  "usuarios",
];

async function showView(name, opts = {}) {
  state.currentView = name;
  VIEWS.forEach((v) => {
    $(`view-${v}`).classList.toggle("hidden", v !== name);
  });

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === name);
  });

  const meta = VIEW_META[name] || { title: "CensoAcosta", subtitle: "" };
  $("topbar-title").textContent = meta.title;
  $("topbar-subtitle").textContent = meta.subtitle;
  closeSidebar();

  try {
    if (name === "inicio") {
      await loadDashboard();
    } else if (name === "cuaderno") {
      await loadCuaderno();
    } else if (name === "reg-vivienda") {
      await loadSharedCatalogs();
      if (!opts.keepForm) resetViviendaForm(opts.defaultCalleId);
    } else if (name === "reg-habitante") {
      await loadSharedCatalogs();
      if (!opts.keepForm) {
        await resetHabitanteForm(opts.defaultViviendaId, opts.defaultFamiliaId);
      }
    } else if (name === "catalogos") {
      await loadCatalogosView();
    } else if (name === "documentos") {
      await loadDocumentosView();
    } else if (name === "exportar") {
      await loadExportarView();
    } else if (name === "usuarios") {
      await loadUsuariosView();
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==========================================================================
// VISTA 1: INICIO (KPIs + GRÁFICOS OFFLINE + PADRÓN)
// ==========================================================================
async function loadDashboard() {
  await loadSharedCatalogs();
  const [stats, viviendasAll, habitantesAll] = await Promise.all([
    api("/estadisticas"),
    api("/viviendas"),
    api("/habitantes"),
  ]);

  const estados = stats.viviendas_por_estado || {};
  const habViv = estados["Casa Habitada"] || 0;
  const desViv = estados["Casa Deshabitada"] || 0;
  const balViv = estados["Terreno Baldío"] || 0;

  $("stat-viviendas").textContent = stats.total_viviendas ?? 0;
  $("stat-viviendas-sub").textContent =
    `Habitadas: ${habViv} · Deshab: ${desViv} · Baldíos: ${balViv}`;

  $("stat-familias").textContent = stats.total_familias ?? 0;
  $("stat-calles-sub").textContent =
    `Calles activas: ${stats.total_calles ?? 0}`;

  $("stat-habitantes").textContent = stats.total_habitantes ?? 0;
  $("stat-demo-sub").textContent =
    `Mayores 60+: ${stats.adultos_mayores_60_mas ?? 0} · Menores: ${stats.menores_de_edad ?? 0}`;

  $("stat-prioritarios").textContent = stats.casos_prioritarios ?? 0;
  const bomEntries = Object.entries(stats.bombonas_por_tipo || {});
  $("stat-bombonas-sub").textContent = bomEntries.length
    ? "Gas: " + bomEntries.map(([k, v]) => `${k}×${v}`).join(" · ")
    : "Gas: sin registros";

  renderDashboardCharts(stats, viviendasAll, habitantesAll);
  renderMisionesFilterBar(stats.misiones_resumen || []);
  await loadHabitantesTable();
}

function renderDashboardCharts(stats, viviendasAll, habitantesAll) {
  const estados = stats.viviendas_por_estado || {};
  const habViv = estados["Casa Habitada"] || 0;
  const desViv = estados["Casa Deshabitada"] || 0;
  const balViv = estados["Terreno Baldío"] || 0;
  const totViv = Math.max(habViv + desViv + balViv, 0);

  // 1. Barra segmentada de ocupación de inmuebles
  const pct = (n) => (totViv ? ((n / totViv) * 100).toFixed(1) : "0");
  $("chart-viv-bar").innerHTML = totViv
    ? `
      <div class="segmented-part seg-habitada" style="width:${pct(habViv)}%" title="Habitadas: ${habViv}"></div>
      <div class="segmented-part seg-deshabitada" style="width:${pct(desViv)}%" title="Deshabitadas: ${desViv}"></div>
      <div class="segmented-part seg-baldio" style="width:${pct(balViv)}%" title="Baldíos: ${balViv}"></div>
    `
    : `<div class="segmented-part" style="width:100%; background: var(--border);"></div>`;

  $("chart-viv-legend").innerHTML = `
    <span class="legend-item"><span class="legend-dot seg-habitada"></span>Habitadas: <strong class="tabular">${habViv}</strong> (${pct(habViv)}%)</span>
    <span class="legend-item"><span class="legend-dot seg-deshabitada"></span>Deshabitadas: <strong class="tabular">${desViv}</strong></span>
    <span class="legend-item"><span class="legend-dot seg-baldio"></span>Baldíos: <strong class="tabular">${balViv}</strong></span>
  `;

  // 2. Anillo SVG demográfico (M/F + grupos etarios)
  const totalHabs = habitantesAll.length;
  const hombres = habitantesAll.filter((h) => h.sexo === "M").length;
  const mujeres = habitantesAll.filter((h) => h.sexo === "F").length;
  const menores = habitantesAll.filter((h) => Number(h.edad) < 18).length;
  const mayores60 = habitantesAll.filter((h) => Number(h.edad) >= 60).length;
  const adultos = Math.max(0, totalHabs - menores - mayores60);

  const r = 38;
  const circ = 2 * Math.PI * r;
  const mLen = totalHabs ? (hombres / totalHabs) * circ : 0;
  const fLen = totalHabs ? (mujeres / totalHabs) * circ : 0;

  $("chart-demo-total").textContent = String(totalHabs);
  $("chart-demo-donut").innerHTML = totalHabs
    ? `
      <circle cx="50" cy="50" r="${r}" fill="none" stroke="var(--border)" stroke-width="12" />
      <circle cx="50" cy="50" r="${r}" fill="none" stroke="#2563eb" stroke-width="12"
        stroke-dasharray="${mLen.toFixed(2)} ${circ.toFixed(2)}"
        transform="rotate(-90 50 50)" />
      <circle cx="50" cy="50" r="${r}" fill="none" stroke="#ec4899" stroke-width="12"
        stroke-dasharray="${fLen.toFixed(2)} ${circ.toFixed(2)}"
        stroke-dashoffset="${(-mLen).toFixed(2)}"
        transform="rotate(-90 50 50)" />
    `
    : `<circle cx="50" cy="50" r="${r}" fill="none" stroke="var(--border)" stroke-width="12" />`;

  $("chart-demo-metrics").innerHTML = `
    <div class="demo-pill"><span><span class="legend-dot" style="display:inline-block;background:#2563eb;margin-right:4px;"></span>Masculino</span><strong>${hombres}</strong></div>
    <div class="demo-pill"><span><span class="legend-dot" style="display:inline-block;background:#ec4899;margin-right:4px;"></span>Femenino</span><strong>${mujeres}</strong></div>
    <div class="demo-pill"><span>Menores (&lt;18)</span><strong>${menores}</strong></div>
    <div class="demo-pill"><span>Adultos / 60+</span><strong>${adultos} / ${mayores60}</strong></div>
  `;

  // 3. Barras horizontales de población por calle
  const calleMap = new Map();
  state.calles.forEach((c) =>
    calleMap.set(c.id, { nombre: c.nombre, habs: 0, vivs: 0 }),
  );
  viviendasAll.forEach((v) => {
    const entry = calleMap.get(v.calle_id) || {
      nombre: v.calle_nombre || "Sin calle",
      habs: 0,
      vivs: 0,
    };
    entry.vivs += 1;
    calleMap.set(v.calle_id, entry);
  });
  habitantesAll.forEach((h) => {
    for (const [id, entry] of calleMap.entries()) {
      if (entry.nombre === h.calle_nombre) {
        entry.habs += 1;
        calleMap.set(id, entry);
        break;
      }
    }
  });

  const callesList = Array.from(calleMap.values()).sort(
    (a, b) => b.habs - a.habs || b.vivs - a.vivs,
  );
  const maxHabs = Math.max(1, ...callesList.map((c) => c.habs));
  const callesEl = $("chart-calles-bars");

  if (!callesList.length) {
    callesEl.innerHTML = `<div class="text-sm text-muted">Aún no hay calles registradas.</div>`;
  } else {
    callesEl.innerHTML = callesList
      .slice(0, 6)
      .map((c) => {
        const width = c.habs
          ? Math.max(6, Math.round((c.habs / maxHabs) * 100))
          : 0;
        return `
          <div class="bar-item">
            <div class="bar-meta">
              <span class="font-semibold">${esc(c.nombre)}</span>
              <span class="text-xs text-muted tabular"><strong>${c.habs}</strong> hab. · ${c.vivs} viv.</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" style="width:${width}%"></div>
            </div>
          </div>`;
      })
      .join("");
  }

  // 4. Cuadrícula de bombonas por tamaño
  const bomMap = stats.bombonas_por_tipo || {};
  $("chart-gas-grid").innerHTML = BOMBONA_TIPOS.map(
    (tipo) => `
      <div class="gas-tile">
        <span>Gas ${esc(tipo)}</span>
        <strong>${bomMap[tipo] || 0}</strong>
      </div>`,
  ).join("");
}

function renderMisionesFilterBar(resumen) {
  const mBar = $("stats-misiones-bar");
  const mChips = $("stats-misiones-chips");
  if (!resumen.length) {
    mBar.classList.add("hidden");
    return;
  }

  const activeMisionId = $("filter-mision").value;
  mBar.classList.remove("hidden");
  mChips.innerHTML = resumen
    .map((m) => {
      const catMatch = state.misiones.find((cm) => cm.nombre === m.nombre);
      const mid = m.id ?? (catMatch ? catMatch.id : "");
      const isActive = mid && String(mid) === String(activeMisionId);
      return `
        <button type="button" class="mision-filter-btn ${isActive ? "active" : ""}" data-mision-id="${esc(mid)}">
          <span>${esc(m.nombre)}</span>
          <span class="tabular">(${m.total})</span>
        </button>`;
    })
    .join("");
}

function updateClearFiltersBtn() {
  const hasFilters = Boolean(
    $("search-input").value.trim() ||
    $("filter-calle").value ||
    $("filter-mision").value ||
    $("filter-jefe").checked ||
    $("filter-prioritario").checked,
  );
  $("btn-clear-filters").classList.toggle("hidden", !hasFilters);

  const activeMisionId = $("filter-mision").value;
  document.querySelectorAll(".mision-filter-btn").forEach((btn) => {
    btn.classList.toggle(
      "active",
      Boolean(activeMisionId) &&
        String(btn.dataset.misionId) === String(activeMisionId),
    );
  });
}

async function loadHabitantesTable() {
  updateClearFiltersBtn();
  const params = new URLSearchParams();
  const q = $("search-input").value.trim();
  const calleId = $("filter-calle").value;
  const misionId = $("filter-mision").value;
  const soloJefes = $("filter-jefe").checked;
  const soloPrioritarios = $("filter-prioritario").checked;

  if (q) params.set("q", q);
  if (calleId) params.set("calle_id", calleId);
  if (misionId) params.set("mision_id", misionId);
  if (soloJefes) params.set("solo_jefes", "true");
  if (soloPrioritarios) params.set("solo_prioritarios", "true");

  const qs = params.toString() ? `?${params.toString()}` : "";
  state.habitantes = await api(`/habitantes${qs}`);
  renderHabitantesTable();
}

function renderHabitantesTable() {
  const tbody = $("habitantes-tbody");
  const empty = $("habitantes-empty");
  $("habitantes-count-badge").textContent =
    `${state.habitantes.length} registro${
      state.habitantes.length === 1 ? "" : "s"
    }`;

  if (!state.habitantes.length) {
    tbody.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }

  empty.classList.add("hidden");
  tbody.innerHTML = state.habitantes
    .map((h) => {
      const saludHtml = h.salud.length
        ? h.salud
            .map(
              (s) =>
                `<div><span class="badge ${s.es_prioritario ? "badge-amber" : "badge-slate"}">${esc(
                  s.condicion,
                )}</span>${
                  s.tratamiento
                    ? ` <span class="text-xs text-muted">T(x): ${esc(s.tratamiento)}</span>`
                    : ""
                }</div>`,
            )
            .join("")
        : `<span class="badge badge-green">Sano</span>`;

      const misionesHtml = h.misiones.length
        ? h.misiones
            .map(
              (m) => `<span class="badge badge-purple">${esc(m.nombre)}</span>`,
            )
            .join(" ")
        : `<span class="text-xs text-muted">—</span>`;

      return `
        <tr data-id="${h.id}" class="clickable">
          <td>
            <div class="person-cell">
              <span class="avatar-circle ${h.es_jefe_familia ? "is-jefe" : ""}">${esc(
                getInitials(h.nombres, h.apellidos),
              )}</span>
              <div>
                <div class="font-semibold">${esc(h.nombres)} ${esc(h.apellidos)}</div>
                <div class="text-xs text-muted">${esc(h.parentesco)} · ${esc(h.nombre_nucleo || "")}</div>
              </div>
            </div>
          </td>
          <td class="tabular">
            <div>${esc(h.cedula_completa || "Sin cédula")}</div>
            <div class="text-xs text-muted">${h.edad} años (${esc(h.sexo)})</div>
          </td>
          <td>
            <div>${esc(h.calle_nombre || "-")}</div>
            <div class="text-xs text-muted">Casa ${esc(h.numero_casa || "-")}</div>
          </td>
          <td><div class="stack-sm">${saludHtml}</div></td>
          <td><div class="row-wrap">${misionesHtml}</div></td>
          <td class="text-right">
            ${
              h.es_jefe_familia
                ? `<span class="badge badge-blue">Jefe</span>`
                : `<span class="text-xs text-muted">Integrante</span>`
            }
          </td>
        </tr>
      `;
    })
    .join("");
}

// ==========================================================================
// VISTA 2: CUADERNO (CALLE -> CASA COLAPSABLE -> FAMILIAS -> INTEGRANTES)
// ==========================================================================
async function loadCuaderno() {
  await loadSharedCatalogs();
  const tabsEl = $("cuaderno-street-tabs");
  const housesEl = $("cuaderno-houses");

  if (!state.calles.length) {
    tabsEl.innerHTML = "";
    housesEl.innerHTML = `
      <div class="card">
        <div class="empty-state">
          <span>No hay calles registradas todavía. Ve a <strong>Catálogos y Config</strong> para agregar las calles del sector.</span>
        </div>
      </div>`;
    return;
  }

  if (
    !state.activeCalleId ||
    !state.calles.some((c) => c.id === state.activeCalleId)
  ) {
    state.activeCalleId = state.calles[0].id;
  }

  tabsEl.innerHTML = state.calles
    .map(
      (c) => `
      <button type="button" class="street-tab ${c.id === state.activeCalleId ? "active" : ""}" data-calle-id="${c.id}">
        ${esc(c.nombre)}
      </button>`,
    )
    .join("");

  await renderCuadernoCalle(state.activeCalleId);
}

async function renderCuadernoCalle(calleId) {
  const housesEl = $("cuaderno-houses");
  housesEl.innerHTML = `<div class="card"><div class="empty-state">Cargando cuaderno...</div></div>`;
  state.allCollapsed = false;
  $("btn-cuaderno-toggle-all").textContent = "Colapsar casas";

  const [viviendas, familiasAll, habitantes] = await Promise.all([
    api(`/viviendas?calle_id=${calleId}`),
    api("/familias"),
    api(`/habitantes?calle_id=${calleId}`),
  ]);

  if (!viviendas.length) {
    housesEl.innerHTML = `
      <div class="card">
        <div class="empty-state">
          <span>Esta calle aún no tiene viviendas registradas. Usa <strong>+ Nueva Vivienda aquí</strong> para empezar.</span>
        </div>
      </div>`;
    return;
  }

  const familiasByViv = new Map();
  familiasAll.forEach((f) => {
    if (!familiasByViv.has(f.vivienda_id)) familiasByViv.set(f.vivienda_id, []);
    familiasByViv.get(f.vivienda_id).push(f);
  });

  const habsByFam = new Map();
  habitantes.forEach((h) => {
    if (!habsByFam.has(h.familia_id)) habsByFam.set(h.familia_id, []);
    habsByFam.get(h.familia_id).push(h);
  });

  housesEl.innerHTML = viviendas
    .map((v) => {
      const fams = familiasByViv.get(v.id) || [];
      const serviciosHtml =
        v.estado_inmueble === "Terreno Baldío"
          ? `<span class="service-chip">Documentos: ${esc(v.documentos_casa || "Sin indicar")}</span>`
          : `
            <span class="service-chip">Corpoelec: Contrato ${v.corpoelec_contrato ? "Sí" : "No"} / Medidor ${v.corpoelec_medidor ? "Sí" : "No"}</span>
            <span class="service-chip">Hidrofalcón: Contrato ${v.hidrofalcon_contrato ? "Sí" : "No"} / Medidor ${v.hidrofalcon_medidor ? "Sí" : "No"}</span>
            <span class="service-chip">Gas: ${esc(formatBombonas(v.bombonas))}</span>
            <span class="service-chip">Agua: ${v.agua_cantidad_tanques} tanque(s) · ${v.agua_litros_total} L</span>
            ${v.documentos_casa ? `<span class="service-chip">Doc: ${esc(v.documentos_casa)}</span>` : ""}
          `;

      const familiasHtml = fams.length
        ? fams
            .map((f) => {
              const members = habsByFam.get(f.id) || [];
              const membersHtml = members.length
                ? members
                    .map((h, idx) => {
                      const letra = h.es_jefe_familia
                        ? "★"
                        : `${String.fromCharCode(97 + idx)})`;
                      const saludTxt = h.salud.length
                        ? h.salud
                            .map(
                              (s) =>
                                `${s.condicion}${s.tratamiento ? ` [T(x): ${s.tratamiento}]` : ""}`,
                            )
                            .join("; ")
                        : "Sano";
                      const misionesTxt = h.misiones
                        .map((m) => m.nombre)
                        .join(", ");
                      return `
                        <div class="member-row ${h.es_jefe_familia ? "is-jefe" : ""}">
                          <div style="flex: 1 1 260px;">
                            <div class="row-wrap">
                              <span class="font-bold">${esc(letra)} ${esc(h.nombres)} ${esc(h.apellidos)}</span>
                              <span class="text-xs text-muted tabular">${esc(h.cedula_completa || "Sin C.I.")} · ${h.edad} años (${esc(h.sexo)})</span>
                              ${h.es_jefe_familia ? `<span class="badge badge-blue">Jefe</span>` : `<span class="badge badge-slate">${esc(h.parentesco)}</span>`}
                              ${h.es_prioritario ? `<span class="badge badge-amber">Prioritario</span>` : ""}
                            </div>
                            <div class="text-xs text-secondary" style="margin-top: 0.25rem;">
                              Salud: ${esc(saludTxt)}
                              ${misionesTxt ? ` · Misiones: <strong>${esc(misionesTxt)}</strong>` : ""}
                              ${h.centro_votacion_nombre ? ` · C.V.: ${esc(h.centro_votacion_nombre)}${h.observacion_electoral ? ` (${esc(h.observacion_electoral)})` : ""}` : ""}
                            </div>
                          </div>
                          <div class="row">
                            <button type="button" class="btn btn-secondary btn-sm" data-action="view-hab" data-id="${h.id}">Ver ficha</button>
                          </div>
                        </div>`;
                    })
                    .join("")
                : `<div class="member-row text-xs text-muted">Núcleo sin integrantes registrados.</div>`;

              return `
                <div class="family-block">
                  <div class="family-header">
                    <div>
                      <strong class="text-sm">${esc(f.nombre_nucleo)}</strong>
                      <span class="text-xs text-muted tabular"> (${members.length} int.)</span>
                      ${f.observaciones ? `<span class="text-xs text-secondary"> — ${esc(f.observaciones)}</span>` : ""}
                    </div>
                    <div class="row-wrap">
                      <button type="button" class="btn btn-primary btn-sm" data-action="add-hab" data-viv-id="${v.id}" data-fam-id="${f.id}">+ Habitante</button>
                      <button type="button" class="btn btn-secondary btn-sm" data-action="edit-fam" data-id="${f.id}" data-viv-id="${v.id}" data-nombre="${esc(f.nombre_nucleo)}" data-obs="${esc(f.observaciones)}">Editar</button>
                      <button type="button" class="btn btn-outline-danger btn-sm" data-action="del-fam" data-id="${f.id}" data-nombre="${esc(f.nombre_nucleo)}">Eliminar</button>
                    </div>
                  </div>
                  <div class="member-list">${membersHtml}</div>
                </div>`;
            })
            .join("")
        : v.estado_inmueble === "Casa Habitada"
          ? `<div class="text-xs text-muted">Sin núcleos familiares registrados en esta vivienda.</div>`
          : "";

      return `
        <article class="house-card ${estadoClass(v.estado_inmueble)}">
          <div class="house-header">
            <div class="row">
              <button type="button" class="house-toggle" data-action="toggle-house" title="Mostrar / ocultar detalles" aria-label="Alternar vivienda">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
              </button>
              <span class="house-number">${esc(v.numero_casa)}</span>
              <div>
                <div class="row-wrap">
                  <strong>Casa / Parcela ${esc(v.numero_casa)}</strong>
                  ${estadoBadge(v.estado_inmueble)}
                  <span class="text-xs text-muted tabular">${v.total_familias} fam. · ${v.total_habitantes} int.</span>
                </div>
                ${v.observaciones ? `<div class="text-xs text-muted">${esc(v.observaciones)}</div>` : ""}
              </div>
            </div>
            <div class="row-wrap">
              ${
                v.estado_inmueble !== "Terreno Baldío"
                  ? `<button type="button" class="btn btn-secondary btn-sm" data-action="add-fam" data-viv-id="${v.id}">+ Familia</button>`
                  : ""
              }
              <button type="button" class="btn btn-secondary btn-sm" data-action="edit-viv" data-id="${v.id}">Editar Casa</button>
              <button type="button" class="btn btn-outline-danger btn-sm" data-action="del-viv" data-id="${v.id}" data-num="${esc(v.numero_casa)}">Eliminar</button>
            </div>
          </div>
          <div class="house-collapsible">
            <div class="house-services">${serviciosHtml}</div>
            ${familiasHtml ? `<div class="house-families">${familiasHtml}</div>` : ""}
            <div class="house-footer">
              <span><strong>Resumen casa:</strong> ${v.total_familias} familia(s) — ${v.total_habitantes} integrante(s)</span>
              <span>${esc(v.calle_nombre || "")}</span>
            </div>
          </div>
        </article>`;
    })
    .join("");
  if (!isAdmin()) {
    housesEl
      .querySelectorAll('[data-action="del-viv"], [data-action="del-fam"]')
      .forEach((el) => el.remove());
  }
}

// ==========================================================================
// VISTA 3: REGISTRAR / EDITAR VIVIENDA + BOMBONAS DINÁMICAS
// ==========================================================================
function addBombonaRow(tipo = "18 kg", cantidad = 1) {
  const row = document.createElement("div");
  row.className = "repeater-row repeater-row-bombona";
  row.innerHTML = `
    <select class="select bombona-tipo">
      ${BOMBONA_TIPOS.map((t) => `<option value="${t}" ${t === tipo ? "selected" : ""}>${t}</option>`).join("")}
    </select>
    <input class="input bombona-cant" type="number" min="1" max="50" value="${Number(cantidad) || 1}" />
    <button type="button" class="btn btn-outline-danger btn-sm btn-remove-row">Quitar</button>
  `;
  row
    .querySelector(".btn-remove-row")
    .addEventListener("click", () => row.remove());
  $("viv-bombonas-list").appendChild(row);
}

function collectBombonas() {
  const rows = $("viv-bombonas-list").querySelectorAll(".repeater-row-bombona");
  return Array.from(rows).map((row) => ({
    tipo_bombona: row.querySelector(".bombona-tipo").value,
    cantidad: Number(row.querySelector(".bombona-cant").value) || 1,
  }));
}

function resetViviendaForm(defaultCalleId = null) {
  $("form-vivienda").reset();
  $("viv-edit-id").value = "";
  $("viv-form-title").textContent = "Registrar Vivienda";
  $("viv-submit-btn").textContent = "Guardar Vivienda";
  $("viv-cancel-edit").classList.add("hidden");
  $("viv-bombonas-list").innerHTML = "";
  $("viv-msg").textContent = "";
  if (defaultCalleId) $("viv-calle").value = String(defaultCalleId);
}

async function startEditVivienda(viviendaId) {
  await loadSharedCatalogs();
  const v = await api(`/viviendas/${viviendaId}`);
  await showView("reg-vivienda", { keepForm: true });

  $("viv-edit-id").value = String(v.id);
  $("viv-form-title").textContent =
    `Editar Vivienda #${v.numero_casa} (${v.calle_nombre})`;
  $("viv-submit-btn").textContent = "Actualizar Vivienda";
  $("viv-cancel-edit").classList.remove("hidden");
  $("viv-msg").textContent = "";

  $("viv-calle").value = String(v.calle_id);
  $("viv-numero").value = v.numero_casa;
  $("viv-estado").value = v.estado_inmueble;
  $("viv-docs").value = v.documentos_casa || "";
  $("viv-corp-contrato").checked = Boolean(v.corpoelec_contrato);
  $("viv-corp-medidor").checked = Boolean(v.corpoelec_medidor);
  $("viv-hidro-contrato").checked = Boolean(v.hidrofalcon_contrato);
  $("viv-hidro-medidor").checked = Boolean(v.hidrofalcon_medidor);
  $("viv-tanque-cant").value = v.agua_cantidad_tanques ?? 0;
  $("viv-tanque-litros").value = v.agua_litros_total ?? 0;
  $("viv-obs").value = v.observaciones || "";

  $("viv-bombonas-list").innerHTML = "";
  (v.bombonas || []).forEach((b) => addBombonaRow(b.tipo_bombona, b.cantidad));
}

// ==========================================================================
// VISTA 4: REGISTRAR / EDITAR HABITANTE + SALUD + MISIONES
// ==========================================================================
function addSaludRow(condicion = "", tratamiento = "", esPrioritario = true) {
  const row = document.createElement("div");
  row.className = "repeater-row repeater-row-salud";
  row.innerHTML = `
    <input class="input salud-condicion" type="text" placeholder="Condición (Ej: Hipertensión, Autismo)" value="${esc(condicion)}" />
    <input class="input salud-tx" type="text" placeholder="Tratamiento T(x) (medicamentos)" value="${esc(tratamiento)}" />
    <label class="checkbox-label">
      <input class="salud-prio" type="checkbox" ${esPrioritario ? "checked" : ""} />
      Prioritario
    </label>
    <button type="button" class="btn btn-outline-danger btn-sm btn-remove-row">Quitar</button>
  `;
  row
    .querySelector(".btn-remove-row")
    .addEventListener("click", () => row.remove());
  $("hab-salud-list").appendChild(row);
}

function collectSalud() {
  const rows = $("hab-salud-list").querySelectorAll(".repeater-row-salud");
  const items = [];
  rows.forEach((row) => {
    const condicion = row.querySelector(".salud-condicion").value.trim();
    const tratamiento = row.querySelector(".salud-tx").value.trim();
    const es_prioritario = row.querySelector(".salud-prio").checked;
    if (condicion) {
      items.push({ condicion, tratamiento, es_prioritario });
    }
  });
  return items;
}

function renderHabitanteMisionesGrid(selectedIds = []) {
  const container = $("hab-misiones-grid");
  const selectedSet = new Set(selectedIds.map(Number));
  if (!state.misiones.length) {
    container.innerHTML = `<span class="text-xs text-muted">No hay misiones en el catálogo.</span>`;
    return;
  }
  container.innerHTML = state.misiones
    .map(
      (m) => `
      <label class="mision-chip">
        <input type="checkbox" class="hab-mision-chk" value="${m.id}" ${selectedSet.has(m.id) ? "checked" : ""} />
        <span><strong>${esc(m.nombre)}</strong> <span class="text-xs text-muted">(${esc(m.tipo)})</span></span>
      </label>`,
    )
    .join("");
}

function collectMisiones() {
  return Array.from(document.querySelectorAll(".hab-mision-chk:checked")).map(
    (chk) => ({
      mision_id: Number(chk.value),
      observacion: "",
    }),
  );
}

async function loadViviendasForHabitante(
  selectedVivId = null,
  selectedFamId = null,
) {
  state.viviendas = await api("/viviendas");
  const sel = $("hab-vivienda");

  if (!state.viviendas.length) {
    sel.innerHTML = `<option value="">Registra una vivienda primero</option>`;
    $("hab-familia").innerHTML = `<option value="">Sin viviendas</option>`;
    $("new-familia-wrap").classList.add("hidden");
    return;
  }

  sel.innerHTML = state.viviendas
    .map(
      (v) =>
        `<option value="${v.id}">${esc(v.calle_nombre)} — Casa ${esc(v.numero_casa)} (${esc(v.estado_inmueble)})</option>`,
    )
    .join("");

  if (
    selectedVivId &&
    state.viviendas.some((v) => String(v.id) === String(selectedVivId))
  ) {
    sel.value = String(selectedVivId);
  }
  await loadFamiliasForVivienda(sel.value, selectedFamId);
}

async function loadFamiliasForVivienda(viviendaId, selectedFamId = null) {
  const sel = $("hab-familia");
  if (!viviendaId) {
    sel.innerHTML = "";
    return;
  }
  const familias = await api(`/familias?vivienda_id=${viviendaId}`);
  sel.innerHTML =
    familias
      .map(
        (f) =>
          `<option value="${f.id}">${esc(f.nombre_nucleo)} (${f.total_habitantes} int.)</option>`,
      )
      .join("") +
    `<option value="__new__">+ Crear nuevo núcleo familiar</option>`;

  if (
    selectedFamId &&
    familias.some((f) => String(f.id) === String(selectedFamId))
  ) {
    sel.value = String(selectedFamId);
  }
  $("new-familia-wrap").classList.toggle("hidden", sel.value !== "__new__");
}

async function resetHabitanteForm(defaultVivId = null, defaultFamId = null) {
  $("form-habitante").reset();
  $("hab-edit-id").value = "";
  $("hab-form-title").textContent = "Registrar Habitante";
  $("hab-submit-btn").textContent = "Guardar Habitante";
  $("hab-cancel-edit").classList.add("hidden");
  $("hab-salud-list").innerHTML = "";
  $("hab-msg").textContent = "";
  renderHabitanteMisionesGrid([]);
  await loadViviendasForHabitante(defaultVivId, defaultFamId);
}

async function startEditHabitante(habitanteId) {
  await loadSharedCatalogs();
  const h = await api(`/habitantes/${habitanteId}`);
  await showView("reg-habitante", { keepForm: true });

  $("hab-edit-id").value = String(h.id);
  $("hab-form-title").textContent =
    `Editar Habitante: ${h.nombres} ${h.apellidos}`;
  $("hab-submit-btn").textContent = "Actualizar Habitante";
  $("hab-cancel-edit").classList.remove("hidden");
  $("hab-msg").textContent = "";

  await loadViviendasForHabitante(h.vivienda_id, h.familia_id);

  $("hab-nombres").value = h.nombres;
  $("hab-apellidos").value = h.apellidos;
  $("hab-nac").value = h.nacionalidad || "V";
  $("hab-cedula").value = h.cedula || "";
  $("hab-fnac").value = h.fecha_nacimiento;
  $("hab-sexo").value = h.sexo;
  $("hab-parentesco").value = h.parentesco;
  $("hab-telefono").value = h.telefono || "";
  $("hab-ocupacion").value = h.ocupacion || "";
  $("hab-jefe").checked = Boolean(h.es_jefe_familia);
  $("hab-grado").value = h.grado_instruccion || "";
  $("hab-institucion").value = h.institucion_educativa || "";
  $("hab-cv").value = h.centro_votacion_id ? String(h.centro_votacion_id) : "";
  $("hab-obs-electoral").value = h.observacion_electoral || "";

  $("hab-salud-list").innerHTML = "";
  (h.salud || []).forEach((s) =>
    addSaludRow(s.condicion, s.tratamiento, s.es_prioritario),
  );
  renderHabitanteMisionesGrid((h.misiones || []).map((m) => m.mision_id));
}

// ==========================================================================
// MODALES (DETALLE PERSONA + FAMILIA)
// ==========================================================================
async function openPersonModal(habitanteId) {
  try {
    const h = await api(`/habitantes/${habitanteId}`);
    state.selectedHabitante = h;
    let viv = null;
    if (h.vivienda_id) {
      try {
        viv = await api(`/viviendas/${h.vivienda_id}`);
      } catch (_) {}
    }

    const item = (label, val) => `
      <div class="detail-item">
        <span>${esc(label)}</span>
        <strong>${val ? esc(val) : "—"}</strong>
      </div>`;

    const saludHtml = h.salud.length
      ? h.salud
          .map(
            (s) => `
            <div class="detail-item">
              <span>${s.es_prioritario ? "Condición Prioritaria" : "Condición de Salud"}</span>
              <strong>${esc(s.condicion)}${s.tratamiento ? ` — T(x): ${esc(s.tratamiento)}` : ""}</strong>
            </div>`,
          )
          .join("")
      : `<div class="detail-item"><span>Salud</span><strong>Sano / Sin condiciones registradas</strong></div>`;

    const misionesHtml = h.misiones.length
      ? h.misiones
          .map(
            (m) => `<span class="badge badge-purple">${esc(m.nombre)}</span>`,
          )
          .join(" ")
      : `<span class="text-sm text-muted">Ninguna</span>`;

    $("person-modal-title").textContent = `${h.nombres} ${h.apellidos}`;
    $("person-modal-body").innerHTML = `
      <div class="detail-grid">
        ${item("Cédula", h.cedula_completa || "Sin cédula")}
        ${item("Fecha de Nacimiento / Edad", `${h.fecha_nacimiento} (${h.edad} años)`)}
        ${item("Sexo", h.sexo === "M" ? "Masculino" : "Femenino")}
        ${item("Parentesco / Rol", `${h.parentesco}${h.es_jefe_familia ? " (Jefe de Familia)" : ""}`)}
        ${item("Ubicación", `${h.calle_nombre || "-"} · Casa ${h.numero_casa || "-"} · ${h.nombre_nucleo || "-"}`)}
        ${item("Teléfono", h.telefono)}
        ${item("Ocupación", h.ocupacion)}
        ${item("Grado de Instrucción", h.grado_instruccion)}
        ${item("Institución Educativa", h.institucion_educativa)}
        ${item("Centro de Votación", h.centro_votacion_nombre)}
        ${item("Observación Electoral", h.observacion_electoral)}
        ${
          viv
            ? item(
                "Servicios de la Vivienda",
                `Corpoelec (${viv.corpoelec_contrato ? "C:Sí" : "C:No"}/${viv.corpoelec_medidor ? "M:Sí" : "M:No"}) · Hidrofalcón (${viv.hidrofalcon_contrato ? "C:Sí" : "C:No"}/${viv.hidrofalcon_medidor ? "M:Sí" : "M:No"}) · Gas: ${formatBombonas(viv.bombonas)} · Agua: ${viv.agua_cantidad_tanques} tanq. (${viv.agua_litros_total} L)`,
              )
            : ""
        }
      </div>
      <div class="stack-sm">
        <div class="text-xs font-bold text-muted">SALUD Y TRATAMIENTO</div>
        ${saludHtml}
      </div>
      <div class="stack-sm">
        <div class="text-xs font-bold text-muted">MISIONES Y PENSIONES</div>
        <div class="row-wrap">${misionesHtml}</div>
      </div>
    `;

    $("person-modal").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closePersonModal() {
  $("person-modal").classList.add("hidden");
  state.selectedHabitante = null;
}

function openFamiliaModal({ id = "", viviendaId, nombre = "", obs = "" }) {
  $("fam-modal-id").value = String(id || "");
  $("fam-modal-vivienda-id").value = String(viviendaId);
  $("fam-modal-nombre").value = nombre;
  $("fam-modal-obs").value = obs;
  $("fam-modal-title").textContent = id
    ? "Editar Núcleo Familiar"
    : "Nuevo Núcleo Familiar";
  $("familia-modal").classList.remove("hidden");
  $("fam-modal-nombre").focus();
}

function closeFamiliaModal() {
  $("familia-modal").classList.add("hidden");
}

// ==========================================================================
// VISTA 5: CATÁLOGOS Y CONFIGURACIÓN
// ==========================================================================
async function loadCatalogosView() {
  await loadSharedCatalogs();

  $("cat-calles-list").innerHTML = state.calles.length
    ? state.calles
        .map(
          (c) => `
          <li class="catalog-item">
            <span>${esc(c.nombre)}</span>
            <div class="row">
              <button type="button" class="btn btn-secondary btn-sm" data-cat-action="rename-calle" data-id="${c.id}" data-nombre="${esc(c.nombre)}">Renombrar</button>
              <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-calle" data-id="${c.id}" data-nombre="${esc(c.nombre)}">Eliminar</button>
            </div>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin calles registradas.</li>`;

  $("cat-misiones-list").innerHTML = state.misiones.length
    ? state.misiones
        .map(
          (m) => `
          <li class="catalog-item">
            <span>${esc(m.nombre)} <span class="badge badge-purple">${esc(m.tipo)}</span></span>
            <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-mision" data-id="${m.id}" data-nombre="${esc(m.nombre)}">Eliminar</button>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin misiones registradas.</li>`;

  $("cat-cv-list").innerHTML = state.centrosVotacion.length
    ? state.centrosVotacion
        .map(
          (cv) => `
          <li class="catalog-item">
            <span>${esc(cv.nombre)}</span>
            <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-cv" data-id="${cv.id}" data-nombre="${esc(cv.nombre)}">Eliminar</button>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin centros registrados.</li>`;

  if (state.config) {
    $("cfg-nombre").value = state.config.nombre_consejo || "";
    $("cfg-rif").value = state.config.rif || "";
    $("cfg-sector").value = state.config.sector || "";
    $("cfg-parroquia").value = state.config.parroquia || "";
    $("cfg-municipio").value = state.config.municipio || "";
    $("cfg-estado").value = state.config.estado || "";
    $("cfg-msg").textContent = "";
  }
}

// ==========================================================================
// VISTAS 6 Y 7: DOCUMENTOS PDF Y EXPORTACIÓN
// ==========================================================================
async function loadDocumentosView() {
  const [habitantes, familias, viviendas] = await Promise.all([
    api("/habitantes"),
    api("/familias"),
    api("/viviendas"),
  ]);

  const habSel = $("doc-habitante");
  if (habitantes.length) {
    habSel.innerHTML = habitantes
      .map(
        (h) =>
          `<option value="${h.id}">${esc(h.nombres)} ${esc(h.apellidos)} — ${esc(
            h.cedula_completa || "Sin C.I.",
          )} (${esc(h.calle_nombre || "-")}, Casa ${esc(h.numero_casa || "-")})</option>`,
      )
      .join("");
  } else {
    habSel.innerHTML = `<option value="">No hay habitantes registrados</option>`;
  }

  const vivMap = new Map(viviendas.map((v) => [v.id, v]));
  const famSel = $("doc-familia");
  if (familias.length) {
    famSel.innerHTML = familias
      .map((f) => {
        const v = vivMap.get(f.vivienda_id);
        const ubic = v
          ? `${v.calle_nombre}, Casa ${v.numero_casa}`
          : "Sin ubicación";
        return `<option value="${f.id}">${esc(f.nombre_nucleo)} — ${esc(ubic)} (${f.total_habitantes} int.)</option>`;
      })
      .join("");
  } else {
    famSel.innerHTML = `<option value="">No hay núcleos familiares registrados</option>`;
  }
}

async function loadExportarView() {
  await loadSharedCatalogs();
  const sel = $("exp-calle");
  const prev = sel.value;
  sel.innerHTML =
    `<option value="">Todas las calles (Censo completo)</option>` +
    state.calles
      .map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`)
      .join("");
  sel.value = prev;

  const isAdmin = state.user && state.user.rol === "admin";
  $("btn-exp-backup").disabled = !isAdmin;
  $("exp-backup-note").classList.toggle("hidden", isAdmin);
}

// ==========================================================================
// Sesión y Eventos
// ==========================================================================
function enterApp(user, token) {
  state.user = user;
  state.token = token;
  sessionStorage.setItem("censo_user", JSON.stringify(user));
  sessionStorage.setItem("censo_token", token);

  $("user-avatar").textContent = getInitials(user.username);
  $("user-name").textContent = user.username;
  $("user-role").textContent = user.rol;
  applyRolePermissions();

  $("login-view").classList.add("hidden");
  $("app-panel").classList.remove("hidden");
  showView("inicio");
}

function logoutApp() {
  state.user = null;
  state.token = null;
  sessionStorage.removeItem("censo_user");
  sessionStorage.removeItem("censo_token");
  closeSidebar();
  $("app-panel").classList.add("hidden");
  $("login-view").classList.remove("hidden");
  $("login-form").reset();
}

// Login / Logout
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = $("login-error");
  errEl.classList.add("hidden");
  try {
    const res = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: $("login-user").value.trim(),
        password: $("login-pass").value,
      }),
    });
    enterApp(res.usuario, res.access_token);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

$("logout-btn").addEventListener("click", logoutApp);

// Sidebar, tema y exportación rápida
$("menu-toggle").addEventListener("click", openSidebar);
$("sidebar-backdrop").addEventListener("click", closeSidebar);

$("theme-toggle").addEventListener("click", () => {
  const current =
    document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
});

$("btn-quick-export").addEventListener("click", async () => {
  try {
    const file = await apiDownload("/exportar/excel", "censo_acosta.xlsx");
    showToast(`Excel descargado: ${file}`);
  } catch (err) {
    showToast(err.message, "error");
  }
});

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.nav));
});

// Filtros Inicio + chips de misiones
$("search-input").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(
    () => loadHabitantesTable().catch((e) => showToast(e.message, "error")),
    200,
  );
});

["filter-calle", "filter-mision", "filter-jefe", "filter-prioritario"].forEach(
  (id) => {
    $(id).addEventListener("change", () =>
      loadHabitantesTable().catch((e) => showToast(e.message, "error")),
    );
  },
);

$("btn-clear-filters").addEventListener("click", () => {
  $("search-input").value = "";
  $("filter-calle").value = "";
  $("filter-mision").value = "";
  $("filter-jefe").checked = false;
  $("filter-prioritario").checked = false;
  loadHabitantesTable().catch((e) => showToast(e.message, "error"));
});

$("stats-misiones-chips").addEventListener("click", (e) => {
  const btn = e.target.closest(".mision-filter-btn");
  if (!btn || !btn.dataset.misionId) return;
  const sel = $("filter-mision");
  sel.value = sel.value === btn.dataset.misionId ? "" : btn.dataset.misionId;
  loadHabitantesTable().catch((err) => showToast(err.message, "error"));
});

$("habitantes-tbody").addEventListener("click", (e) => {
  const row = e.target.closest("tr[data-id]");
  if (row) openPersonModal(row.dataset.id);
});

// Cuaderno: pestañas, colapsar todo y acciones delegadas
$("cuaderno-street-tabs").addEventListener("click", (e) => {
  const btn = e.target.closest(".street-tab");
  if (!btn) return;
  state.activeCalleId = Number(btn.dataset.calleId);
  document.querySelectorAll(".street-tab").forEach((t) => {
    t.classList.toggle(
      "active",
      Number(t.dataset.calleId) === state.activeCalleId,
    );
  });
  renderCuadernoCalle(state.activeCalleId).catch((err) =>
    showToast(err.message, "error"),
  );
});

$("btn-cuaderno-toggle-all").addEventListener("click", () => {
  const cards = $("cuaderno-houses").querySelectorAll(".house-card");
  if (!cards.length) return;
  state.allCollapsed = !state.allCollapsed;
  cards.forEach((card) =>
    card.classList.toggle("is-collapsed", state.allCollapsed),
  );
  $("btn-cuaderno-toggle-all").textContent = state.allCollapsed
    ? "Expandir casas"
    : "Colapsar casas";
});

$("btn-cuaderno-nueva-viv").addEventListener("click", () => {
  showView("reg-vivienda", { defaultCalleId: state.activeCalleId });
});

$("cuaderno-houses").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const action = btn.dataset.action;

  try {
    if (action === "toggle-house") {
      const card = btn.closest(".house-card");
      if (card) card.classList.toggle("is-collapsed");
    } else if (action === "view-hab") {
      await openPersonModal(btn.dataset.id);
    } else if (action === "edit-viv") {
      await startEditVivienda(btn.dataset.id);
    } else if (action === "del-viv") {
      const ok = await openConfirm({
        title: `Eliminar Casa / Parcela ${btn.dataset.num || ""}`,
        message:
          "Solo se permite eliminar la vivienda si no tiene núcleos familiares registrados.",
        confirmText: "Eliminar vivienda",
        danger: true,
      });
      if (!ok) return;
      await api(`/viviendas/${btn.dataset.id}`, { method: "DELETE" });
      showToast("Vivienda eliminada");
      await renderCuadernoCalle(state.activeCalleId);
    } else if (action === "add-fam") {
      openFamiliaModal({ viviendaId: btn.dataset.vivId });
    } else if (action === "edit-fam") {
      openFamiliaModal({
        id: btn.dataset.id,
        viviendaId: btn.dataset.vivId,
        nombre: btn.dataset.nombre,
        obs: btn.dataset.obs,
      });
    } else if (action === "del-fam") {
      const ok = await openConfirm({
        title: `Eliminar ${btn.dataset.nombre || "núcleo familiar"}`,
        message:
          "Solo se permite eliminar este núcleo si no tiene habitantes registrados.",
        confirmText: "Eliminar núcleo",
        danger: true,
      });
      if (!ok) return;
      await api(`/familias/${btn.dataset.id}`, { method: "DELETE" });
      showToast("Núcleo familiar eliminado");
      await renderCuadernoCalle(state.activeCalleId);
    } else if (action === "add-hab") {
      await showView("reg-habitante", {
        defaultViviendaId: btn.dataset.vivId,
        defaultFamiliaId: btn.dataset.famId,
      });
    }
  } catch (err) {
    showToast(err.message, "error");
  }
});

// Formulario Vivienda
$("btn-add-bombona").addEventListener("click", () => addBombonaRow());
$("viv-cancel-edit").addEventListener("click", () => {
  resetViviendaForm();
  showView("cuaderno");
});

$("form-vivienda").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("viv-msg");
  msg.textContent = "";
  const editId = $("viv-edit-id").value;

  const payload = {
    calle_id: Number($("viv-calle").value),
    numero_casa: $("viv-numero").value.trim(),
    estado_inmueble: $("viv-estado").value,
    documentos_casa: $("viv-docs").value.trim(),
    corpoelec_contrato: $("viv-corp-contrato").checked,
    corpoelec_medidor: $("viv-corp-medidor").checked,
    hidrofalcon_contrato: $("viv-hidro-contrato").checked,
    hidrofalcon_medidor: $("viv-hidro-medidor").checked,
    agua_cantidad_tanques: Number($("viv-tanque-cant").value) || 0,
    agua_litros_total: Number($("viv-tanque-litros").value) || 0,
    observaciones: $("viv-obs").value.trim(),
    bombonas: collectBombonas(),
  };

  try {
    if (editId) {
      await api(`/viviendas/${editId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Vivienda actualizada correctamente");
      state.activeCalleId = payload.calle_id;
      resetViviendaForm();
      await showView("cuaderno");
    } else {
      await api("/viviendas", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Vivienda registrada correctamente");
      state.activeCalleId = payload.calle_id;
      resetViviendaForm(payload.calle_id);
      msg.className = "text-sm font-semibold";
      msg.style.color = "var(--success)";
      msg.textContent =
        "Vivienda guardada. Puedes registrar otra o ir al Cuaderno.";
    }
  } catch (err) {
    msg.className = "text-sm font-semibold";
    msg.style.color = "var(--danger)";
    msg.textContent = err.message;
  }
});

// Formulario Habitante
$("btn-add-salud").addEventListener("click", () => addSaludRow());
$("hab-cancel-edit").addEventListener("click", () => {
  resetHabitanteForm();
  showView("cuaderno");
});

$("hab-vivienda").addEventListener("change", (e) => {
  loadFamiliasForVivienda(e.target.value).catch((err) =>
    showToast(err.message, "error"),
  );
});

$("hab-familia").addEventListener("change", (e) => {
  $("new-familia-wrap").classList.toggle(
    "hidden",
    e.target.value !== "__new__",
  );
});

$("form-habitante").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("hab-msg");
  msg.textContent = "";
  const editId = $("hab-edit-id").value;

  try {
    const viviendaId = Number($("hab-vivienda").value);
    if (!viviendaId) throw new Error("Debes seleccionar una vivienda válida.");

    let familiaId = $("hab-familia").value;
    if (familiaId === "__new__") {
      const nombreNucleo =
        $("hab-new-familia").value.trim() ||
        `Familia ${$("hab-apellidos").value.trim()}`;
      const fam = await api("/familias", {
        method: "POST",
        body: JSON.stringify({
          vivienda_id: viviendaId,
          nombre_nucleo: nombreNucleo,
        }),
      });
      familiaId = fam.id;
    }

    const rawCedula = $("hab-cedula").value.trim();
    const cvVal = $("hab-cv").value;

    const payload = {
      familia_id: Number(familiaId),
      es_jefe_familia: $("hab-jefe").checked,
      nombres: $("hab-nombres").value.trim(),
      apellidos: $("hab-apellidos").value.trim(),
      nacionalidad: rawCedula ? $("hab-nac").value : null,
      cedula: rawCedula || null,
      fecha_nacimiento: $("hab-fnac").value,
      sexo: $("hab-sexo").value,
      parentesco: $("hab-parentesco").value.trim(),
      telefono: $("hab-telefono").value.trim(),
      ocupacion: $("hab-ocupacion").value.trim(),
      grado_instruccion: $("hab-grado").value.trim(),
      institucion_educativa: $("hab-institucion").value.trim(),
      centro_votacion_id: cvVal ? Number(cvVal) : null,
      observacion_electoral: $("hab-obs-electoral").value.trim(),
      salud: collectSalud(),
      misiones: collectMisiones(),
    };

    if (editId) {
      await api(`/habitantes/${editId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Habitante actualizado correctamente");
      await resetHabitanteForm();
      await showView("cuaderno");
    } else {
      await api("/habitantes", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Habitante registrado correctamente");
      await resetHabitanteForm(viviendaId, familiaId);
      msg.className = "text-sm font-semibold";
      msg.style.color = "var(--success)";
      msg.textContent = "Habitante guardado en el núcleo familiar.";
    }
  } catch (err) {
    msg.className = "text-sm font-semibold";
    msg.style.color = "var(--danger)";
    msg.textContent = err.message;
  }
});

// Modal Persona
$("person-modal-close").addEventListener("click", closePersonModal);
$("person-modal").addEventListener("click", (e) => {
  if (e.target === $("person-modal")) closePersonModal();
});

$("person-modal-edit").addEventListener("click", () => {
  if (!state.selectedHabitante) return;
  const id = state.selectedHabitante.id;
  closePersonModal();
  startEditHabitante(id).catch((err) => showToast(err.message, "error"));
});

$("person-modal-delete").addEventListener("click", async () => {
  if (!state.selectedHabitante) return;
  const h = state.selectedHabitante;
  const ok = await openConfirm({
    title: "Eliminar habitante",
    message: `¿Deseas eliminar permanentemente a ${h.nombres} ${h.apellidos} del censo? Esta acción no se puede deshacer.`,
    confirmText: "Sí, eliminar",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(`/habitantes/${h.id}`, { method: "DELETE" });
    closePersonModal();
    showToast("Habitante eliminado");
    if (state.currentView === "cuaderno")
      await renderCuadernoCalle(state.activeCalleId);
    if (state.currentView === "inicio") await loadDashboard();
  } catch (err) {
    showToast(err.message, "error");
  }
});

// Modal Familia
$("fam-modal-close").addEventListener("click", closeFamiliaModal);
$("fam-modal-cancel").addEventListener("click", closeFamiliaModal);
$("familia-modal").addEventListener("click", (e) => {
  if (e.target === $("familia-modal")) closeFamiliaModal();
});

$("form-familia-modal").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("fam-modal-id").value;
  const viviendaId = Number($("fam-modal-vivienda-id").value);
  const nombre = $("fam-modal-nombre").value.trim();
  const obs = $("fam-modal-obs").value.trim();

  try {
    if (id) {
      await api(`/familias/${id}`, {
        method: "PUT",
        body: JSON.stringify({ nombre_nucleo: nombre, observaciones: obs }),
      });
      showToast("Núcleo familiar actualizado");
    } else {
      await api("/familias", {
        method: "POST",
        body: JSON.stringify({
          vivienda_id: viviendaId,
          nombre_nucleo: nombre,
          observaciones: obs,
        }),
      });
      showToast("Núcleo familiar creado");
    }
    closeFamiliaModal();
    if (state.currentView === "cuaderno")
      await renderCuadernoCalle(state.activeCalleId);
  } catch (err) {
    showToast(err.message, "error");
  }
});

// Modal Diálogo (Confirmar / Prompt)
$("dialog-close").addEventListener("click", () =>
  closeDialog(activeDialogMode === "prompt" ? null : false),
);
$("dialog-cancel").addEventListener("click", () =>
  closeDialog(activeDialogMode === "prompt" ? null : false),
);
$("dialog-modal").addEventListener("click", (e) => {
  if (e.target === $("dialog-modal"))
    closeDialog(activeDialogMode === "prompt" ? null : false);
});
$("dialog-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (activeDialogMode === "prompt") {
    closeDialog($("dialog-input").value.trim());
  } else {
    closeDialog(true);
  }
});

// Catálogos y Config
$("form-calle").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/calles", {
      method: "POST",
      body: JSON.stringify({ nombre: $("cat-calle-nombre").value.trim() }),
    });
    $("cat-calle-nombre").value = "";
    showToast("Calle agregada");
    await loadCatalogosView();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("form-mision").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/misiones", {
      method: "POST",
      body: JSON.stringify({
        nombre: $("cat-mision-nombre").value.trim(),
        tipo: $("cat-mision-tipo").value,
      }),
    });
    $("cat-mision-nombre").value = "";
    showToast("Misión agregada");
    await loadCatalogosView();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("form-cv").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/centros-votacion", {
      method: "POST",
      body: JSON.stringify({ nombre: $("cat-cv-nombre").value.trim() }),
    });
    $("cat-cv-nombre").value = "";
    showToast("Centro de votación agregado");
    await loadCatalogosView();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("view-catalogos").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-cat-action]");
  if (!btn) return;
  const action = btn.dataset.catAction;
  const id = btn.dataset.id;

  try {
    if (action === "rename-calle") {
      const nuevo = await openPrompt({
        title: "Renombrar calle",
        message: "Escribe el nuevo nombre para esta calle o sector:",
        defaultValue: btn.dataset.nombre || "",
        placeholder: "Nombre de la calle",
        confirmText: "Guardar nombre",
      });
      if (!nuevo || nuevo === btn.dataset.nombre) return;
      await api(`/calles/${id}`, {
        method: "PUT",
        body: JSON.stringify({ nombre: nuevo }),
      });
      showToast("Calle renombrada");
      await loadCatalogosView();
    } else if (action === "del-calle") {
      const ok = await openConfirm({
        title: `Eliminar calle "${btn.dataset.nombre || ""}"`,
        message:
          "Solo se permite eliminar si la calle no tiene viviendas asociadas.",
        confirmText: "Eliminar",
        danger: true,
      });
      if (!ok) return;
      await api(`/calles/${id}`, { method: "DELETE" });
      showToast("Calle eliminada");
      await loadCatalogosView();
    } else if (action === "del-mision") {
      const ok = await openConfirm({
        title: `Eliminar "${btn.dataset.nombre || "misión"}"`,
        message: "¿Deseas eliminar esta misión o pensión del catálogo?",
        confirmText: "Eliminar",
        danger: true,
      });
      if (!ok) return;
      await api(`/misiones/${id}`, { method: "DELETE" });
      showToast("Misión eliminada");
      await loadCatalogosView();
    } else if (action === "del-cv") {
      const ok = await openConfirm({
        title: `Eliminar centro "${btn.dataset.nombre || ""}"`,
        message: "¿Deseas eliminar este centro de votación del catálogo?",
        confirmText: "Eliminar",
        danger: true,
      });
      if (!ok) return;
      await api(`/centros-votacion/${id}`, { method: "DELETE" });
      showToast("Centro de votación eliminado");
      await loadCatalogosView();
    }
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("form-config").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("cfg-msg");
  try {
    await api("/config-comunidad", {
      method: "PUT",
      body: JSON.stringify({
        nombre_consejo: $("cfg-nombre").value.trim(),
        rif: $("cfg-rif").value.trim(),
        sector: $("cfg-sector").value.trim(),
        parroquia: $("cfg-parroquia").value.trim(),
        municipio: $("cfg-municipio").value.trim(),
        estado: $("cfg-estado").value.trim(),
      }),
    });
    await loadSharedCatalogs();
    msg.style.color = "var(--success)";
    msg.textContent = "Configuración guardada.";
    showToast("Datos del consejo comunal actualizados");
  } catch (err) {
    msg.style.color = "var(--danger)";
    msg.textContent = err.message;
  }
});

// Documentos PDF y Exportación
$("btn-doc-constancia").addEventListener("click", async () => {
  const habId = $("doc-habitante").value;
  if (!habId) return showToast("Selecciona un habitante primero", "error");
  const motivo = $("doc-motivo").value.trim();
  const qs = motivo ? `?motivo=${encodeURIComponent(motivo)}` : "";
  try {
    const file = await apiDownload(
      `/documentos/constancia/${habId}${qs}`,
      `constancia_${habId}.pdf`,
    );
    showToast(`Descargado: ${file}`);
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("btn-doc-ficha").addEventListener("click", async () => {
  const famId = $("doc-familia").value;
  if (!famId)
    return showToast("Selecciona un núcleo familiar primero", "error");
  try {
    const file = await apiDownload(
      `/documentos/ficha-familiar/${famId}`,
      `ficha_familiar_${famId}.pdf`,
    );
    showToast(`Descargado: ${file}`);
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("btn-exp-excel").addEventListener("click", async () => {
  const calleId = $("exp-calle").value;
  const qs = calleId ? `?calle_id=${calleId}` : "";
  try {
    const file = await apiDownload(`/exportar/excel${qs}`, "censo_acosta.xlsx");
    showToast(`Descargado: ${file}`);
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("btn-exp-backup").addEventListener("click", async () => {
  try {
    const file = await apiDownload(
      "/exportar/respaldo-bd",
      "respaldo_censo_acosta.db",
    );
    showToast(`Respaldo guardado: ${file}`);
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ==========================================================================
// VISTA 8: SEGURIDAD, ROLES Y USUARIOS
// ==========================================================================
function isAdmin() {
  return Boolean(state.user && state.user.rol === "admin");
}

function applyRolePermissions() {
  const admin = isAdmin();
  document.querySelectorAll('[data-admin-only="true"]').forEach((el) => {
    el.classList.toggle("hidden", !admin);
  });
  const delHabBtn = $("person-modal-delete");
  if (delHabBtn) delHabBtn.classList.toggle("hidden", !admin);
}

async function loadUsuariosView() {
  $("my-pass-msg").textContent = "";
  applyRolePermissions();
  if (!isAdmin()) return;

  const usuarios = await api("/auth/usuarios");
  const tbody = $("usuarios-tbody");
  if (!usuarios.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted">Sin usuarios registrados.</td></tr>`;
    return;
  }

  tbody.innerHTML = usuarios
    .map((u) => {
      const esYo = state.user && u.id === state.user.id;
      const rolBadge =
        u.rol === "admin"
          ? `<span class="badge badge-blue">Administrador</span>`
          : `<span class="badge badge-slate">Vocero</span>`;
      const estadoBadgeHtml = u.activo
        ? `<span class="badge badge-green">Activo</span>`
        : `<span class="badge badge-red">Suspendido</span>`;

      const acciones = esYo
        ? `<span class="text-xs text-muted">Sesión actual</span>`
        : `
          <div class="row-wrap" style="justify-content: flex-end;">
            <button type="button" class="btn btn-secondary btn-sm" data-user-action="reset-pass" data-id="${u.id}" data-username="${esc(u.username)}">Resetear clave</button>
            <button type="button" class="btn btn-secondary btn-sm" data-user-action="toggle-role" data-id="${u.id}" data-username="${esc(u.username)}" data-rol="${esc(u.rol)}">${u.rol === "admin" ? "Pasar a vocero" : "Hacer admin"}</button>
            <button type="button" class="btn ${u.activo ? "btn-outline-danger" : "btn-primary"} btn-sm" data-user-action="toggle-active" data-id="${u.id}" data-username="${esc(u.username)}" data-activo="${u.activo ? "1" : "0"}">${u.activo ? "Suspender" : "Reactivar"}</button>
          </div>`;

      return `
        <tr>
          <td class="font-semibold">${esc(u.username)} ${esYo ? `<span class="badge badge-purple">Tú</span>` : ""}</td>
          <td>${esc(u.nombre_completo || "—")}</td>
          <td>${rolBadge}</td>
          <td>${estadoBadgeHtml}</td>
          <td class="text-right">${acciones}</td>
        </tr>`;
    })
    .join("");
}

$("form-my-password").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("my-pass-msg");
  msg.textContent = "";
  const actual = $("my-pass-actual").value;
  const nueva = $("my-pass-nueva").value;
  const confirm = $("my-pass-confirm").value;

  if (nueva !== confirm) {
    msg.style.color = "var(--danger)";
    msg.textContent = "La nueva contraseña y su confirmación no coinciden.";
    return;
  }

  try {
    await api("/auth/me/password", {
      method: "PUT",
      body: JSON.stringify({ password_actual: actual, password_nueva: nueva }),
    });
    $("form-my-password").reset();
    msg.style.color = "var(--success)";
    msg.textContent = "Contraseña actualizada correctamente.";
    showToast("Contraseña actualizada");
  } catch (err) {
    msg.style.color = "var(--danger)";
    msg.textContent = err.message;
  }
});

$("form-new-user").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/auth/usuarios", {
      method: "POST",
      body: JSON.stringify({
        username: $("new-user-username").value.trim(),
        nombre_completo: $("new-user-nombre").value.trim(),
        password: $("new-user-pass").value,
        rol: $("new-user-rol").value,
      }),
    });
    $("form-new-user").reset();
    showToast("Usuario creado correctamente");
    await loadUsuariosView();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("usuarios-tbody").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-user-action]");
  if (!btn) return;
  const action = btn.dataset.userAction;
  const id = btn.dataset.id;
  const username = btn.dataset.username || "";

  try {
    if (action === "reset-pass") {
      const nueva = await openPrompt({
        title: `Restablecer contraseña de "${username}"`,
        message: "Escribe la nueva contraseña temporal (mínimo 4 caracteres):",
        placeholder: "Nueva contraseña",
        confirmText: "Restablecer",
      });
      if (!nueva) return;
      if (nueva.length < 4) {
        return showToast(
          "La contraseña debe tener al menos 4 caracteres",
          "error",
        );
      }
      await api(`/auth/usuarios/${id}/password`, {
        method: "PUT",
        body: JSON.stringify({ password_nueva: nueva }),
      });
      showToast(`Contraseña de ${username} restablecida`);
    } else if (action === "toggle-role") {
      const nuevoRol = btn.dataset.rol === "admin" ? "vocero" : "admin";
      const ok = await openConfirm({
        title: `Cambiar rol de "${username}"`,
        message: `¿Deseas cambiar el nivel de acceso de "${username}" a ${nuevoRol === "admin" ? "Administrador" : "Vocero"}?`,
        confirmText: "Cambiar rol",
      });
      if (!ok) return;
      await api(`/auth/usuarios/${id}`, {
        method: "PUT",
        body: JSON.stringify({ rol: nuevoRol }),
      });
      showToast(`Rol actualizado a ${nuevoRol}`);
      await loadUsuariosView();
    } else if (action === "toggle-active") {
      const estaActivo = btn.dataset.activo === "1";
      const ok = await openConfirm({
        title: `${estaActivo ? "Suspender" : "Reactivar"} cuenta "${username}"`,
        message: estaActivo
          ? "Este usuario no podrá iniciar sesión hasta que lo reactives."
          : "Este usuario volverá a tener acceso al sistema.",
        confirmText: estaActivo ? "Suspender" : "Reactivar",
        danger: estaActivo,
      });
      if (!ok) return;
      await api(`/auth/usuarios/${id}`, {
        method: "PUT",
        body: JSON.stringify({ activo: !estaActivo }),
      });
      showToast(estaActivo ? "Usuario suspendido" : "Usuario reactivado");
      await loadUsuariosView();
    }
  } catch (err) {
    showToast(err.message, "error");
  }
});

// Cerrar modales con Escape
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (!$("dialog-modal").classList.contains("hidden")) {
      closeDialog(activeDialogMode === "prompt" ? null : false);
      return;
    }
    closePersonModal();
    closeFamiliaModal();
    closeSidebar();
  }
});

// Inicializar tema y validar sesión al cargar
(async function init() {
  applyTheme(localStorage.getItem("censo_theme") || "light");
  const savedToken = sessionStorage.getItem("censo_token");
  if (!savedToken) return;
  state.token = savedToken;
  try {
    const user = await api("/auth/me");
    enterApp(user, savedToken);
  } catch (_) {
    logoutApp();
  }
})();
