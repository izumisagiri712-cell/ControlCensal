/* ==========================================================================
   CensoAcosta — Lógica Frontend (100% local / offline)
   ========================================================================== */

const $ = (id) => document.getElementById(id);

const BOMBONA_TIPOS = ["10 kg", "18 kg", "27 kg", "43 kg"];

const state = {
  user: null,
  token: null,
  currentView: "inicio",
  activeCalleId: null,
  selectedHabitante: null,
  calles: [],
  misiones: [],
  centrosVotacion: [],
  viviendas: [],
  habitantes: [],
  config: null,
};

let toastTimer = null;
let searchTimer = null;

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
// Carga de catálogos compartidos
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

  // Header
  if (config && config.sector) {
    $("header-sector").textContent =
      `${config.nombre_consejo} — ${config.sector}`;
  }

  // Filtro calles (Inicio)
  const filterCalle = $("filter-calle");
  const prevCalle = filterCalle.value;
  filterCalle.innerHTML =
    `<option value="">Todas las calles</option>` +
    calles
      .map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`)
      .join("");
  filterCalle.value = prevCalle;

  // Filtro misiones (Inicio)
  const filterMision = $("filter-mision");
  const prevMision = filterMision.value;
  filterMision.innerHTML =
    `<option value="">Todas las misiones</option>` +
    misiones
      .map((m) => `<option value="${m.id}">${esc(m.nombre)}</option>`)
      .join("");
  filterMision.value = prevMision;

  // Select calles (Form Vivienda)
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

  // Select Centros de Votación (Form Habitante)
  const habCv = $("hab-cv");
  const prevCv = habCv.value;
  habCv.innerHTML =
    `<option value="">Ninguno / No inscrito</option>` +
    cvs
      .map((cv) => `<option value="${cv.id}">${esc(cv.nombre)}</option>`)
      .join("");
  habCv.value = prevCv;

  // Checkboxes Misiones (Form Habitante)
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
];

async function showView(name, opts = {}) {
  state.currentView = name;
  VIEWS.forEach((v) => {
    $(`view-${v}`).classList.toggle("hidden", v !== name);
  });

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === name);
  });
  $("mobile-nav").classList.add("hidden");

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
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ==========================================================================
// VISTA 1: INICIO
// ==========================================================================
async function loadDashboard() {
  await loadSharedCatalogs();
  const stats = await api("/estadisticas");

  const estados = stats.viviendas_por_estado || {};
  $("stat-viviendas").textContent = stats.total_viviendas ?? 0;
  $("stat-viviendas-sub").textContent =
    `Habitadas: ${estados["Casa Habitada"] || 0} · Deshab: ${estados["Casa Deshabitada"] || 0} · Baldíos: ${estados["Terreno Baldío"] || 0}`;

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

  const mBar = $("stats-misiones-bar");
  const mChips = $("stats-misiones-chips");
  if (stats.misiones_resumen && stats.misiones_resumen.length) {
    mBar.classList.remove("hidden");
    mChips.innerHTML = stats.misiones_resumen
      .map(
        (m) =>
          `<span class="badge badge-purple">${esc(m.nombre)}: ${m.total}</span>`,
      )
      .join("");
  } else {
    mBar.classList.add("hidden");
  }

  await loadHabitantesTable();
}

async function loadHabitantesTable() {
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
                `<div><span class="badge ${s.es_prioritario ? "badge-amber" : "badge-slate"}">${esc(s.condicion)}</span>${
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
            <div class="font-semibold">${esc(h.nombres)} ${esc(h.apellidos)}</div>
            <div class="text-xs text-muted">${esc(h.parentesco)} · ${esc(h.nombre_nucleo || "")}</div>
          </td>
          <td>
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
// VISTA 2: CUADERNO (CALLE -> CASA -> FAMILIAS -> INTEGRANTES)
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
          No hay calles registradas todavía. Ve a <strong>Catálogos</strong> para agregar las calles del sector.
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

  const [viviendas, familiasAll, habitantes] = await Promise.all([
    api(`/viviendas?calle_id=${calleId}`),
    api("/familias"),
    api(`/habitantes?calle_id=${calleId}`),
  ]);

  if (!viviendas.length) {
    housesEl.innerHTML = `
      <div class="card">
        <div class="empty-state">
          Esta calle aún no tiene viviendas registradas. Usa <strong>+ Nueva Vivienda aquí</strong> para empezar.
        </div>
      </div>`;
    return;
  }

  // Indexar familias por vivienda y habitantes por familia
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
                              <span class="text-xs text-muted">${esc(h.cedula_completa || "Sin C.I.")} · ${h.edad} años (${esc(h.sexo)})</span>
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
                      <span class="text-xs text-muted"> (${members.length} int.)</span>
                      ${f.observaciones ? `<span class="text-xs text-secondary"> — ${esc(f.observaciones)}</span>` : ""}
                    </div>
                    <div class="row">
                      <button type="button" class="btn btn-primary btn-sm" data-action="add-hab" data-viv-id="${v.id}" data-fam-id="${f.id}">+ Habitante</button>
                      <button type="button" class="btn btn-secondary btn-sm" data-action="edit-fam" data-id="${f.id}" data-viv-id="${v.id}" data-nombre="${esc(f.nombre_nucleo)}" data-obs="${esc(f.observaciones)}">Editar</button>
                      <button type="button" class="btn btn-outline-danger btn-sm" data-action="del-fam" data-id="${f.id}">Eliminar</button>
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
              <span class="house-number">${esc(v.numero_casa)}</span>
              <div>
                <div class="row-wrap">
                  <strong>Casa / Parcela ${esc(v.numero_casa)}</strong>
                  ${estadoBadge(v.estado_inmueble)}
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
              <button type="button" class="btn btn-outline-danger btn-sm" data-action="del-viv" data-id="${v.id}">Eliminar</button>
            </div>
          </div>
          <div class="house-services">${serviciosHtml}</div>
          ${familiasHtml ? `<div class="house-families">${familiasHtml}</div>` : ""}
          <div class="house-footer">
            <span><strong>Resumen casa:</strong> ${v.total_familias} familia(s) — ${v.total_habitantes} integrante(s)</span>
            <span>${esc(v.calle_nombre || "")}</span>
          </div>
        </article>`;
    })
    .join("");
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

  // Calles
  $("cat-calles-list").innerHTML = state.calles.length
    ? state.calles
        .map(
          (c) => `
          <li class="catalog-item">
            <span>${esc(c.nombre)}</span>
            <div class="row">
              <button type="button" class="btn btn-secondary btn-sm" data-cat-action="rename-calle" data-id="${c.id}" data-nombre="${esc(c.nombre)}">Renombrar</button>
              <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-calle" data-id="${c.id}">Eliminar</button>
            </div>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin calles registradas.</li>`;

  // Misiones
  $("cat-misiones-list").innerHTML = state.misiones.length
    ? state.misiones
        .map(
          (m) => `
          <li class="catalog-item">
            <span>${esc(m.nombre)} <span class="badge badge-purple">${esc(m.tipo)}</span></span>
            <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-mision" data-id="${m.id}">Eliminar</button>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin misiones registradas.</li>`;

  // Centros de Votación
  $("cat-cv-list").innerHTML = state.centrosVotacion.length
    ? state.centrosVotacion
        .map(
          (cv) => `
          <li class="catalog-item">
            <span>${esc(cv.nombre)}</span>
            <button type="button" class="btn btn-outline-danger btn-sm" data-cat-action="del-cv" data-id="${cv.id}">Eliminar</button>
          </li>`,
        )
        .join("")
    : `<li class="catalog-item text-muted">Sin centros registrados.</li>`;

  // Config comunidad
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
// Sesión y Eventos
// ==========================================================================
function enterApp(user, token) {
  state.user = user;
  state.token = token;
  sessionStorage.setItem("censo_user", JSON.stringify(user));
  sessionStorage.setItem("censo_token", token);
  $("user-badge").textContent = `${user.username} (${user.rol})`;
  $("login-view").classList.add("hidden");
  $("app-panel").classList.remove("hidden");
  showView("inicio");
}

function logoutApp() {
  state.user = null;
  state.token = null;
  sessionStorage.removeItem("censo_user");
  sessionStorage.removeItem("censo_token");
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

// Navegación
$("menu-toggle").addEventListener("click", () => {
  $("mobile-nav").classList.toggle("hidden");
});

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.nav));
});

// Filtros Inicio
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

$("habitantes-tbody").addEventListener("click", (e) => {
  const row = e.target.closest("tr[data-id]");
  if (row) openPersonModal(row.dataset.id);
});

// Cuaderno: pestañas y acciones delegadas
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

$("btn-cuaderno-nueva-viv").addEventListener("click", () => {
  showView("reg-vivienda", { defaultCalleId: state.activeCalleId });
});

$("cuaderno-houses").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const action = btn.dataset.action;

  try {
    if (action === "view-hab") {
      await openPersonModal(btn.dataset.id);
    } else if (action === "edit-viv") {
      await startEditVivienda(btn.dataset.id);
    } else if (action === "del-viv") {
      if (
        !confirm(
          "¿Eliminar esta vivienda? (Solo se permite si no tiene familias registradas)",
        )
      )
        return;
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
      if (
        !confirm(
          "¿Eliminar este núcleo familiar? (Solo se permite si no tiene habitantes)",
        )
      )
        return;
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
  if (!confirm(`¿Eliminar permanentemente a ${h.nombres} ${h.apellidos}?`))
    return;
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
      const nuevo = prompt("Nuevo nombre para la calle:", btn.dataset.nombre);
      if (!nuevo || !nuevo.trim() || nuevo.trim() === btn.dataset.nombre)
        return;
      await api(`/calles/${id}`, {
        method: "PUT",
        body: JSON.stringify({ nombre: nuevo.trim() }),
      });
      showToast("Calle renombrada");
      await loadCatalogosView();
    } else if (action === "del-calle") {
      if (
        !confirm(
          "¿Eliminar esta calle? (Solo se permite si no tiene viviendas)",
        )
      )
        return;
      await api(`/calles/${id}`, { method: "DELETE" });
      showToast("Calle eliminada");
      await loadCatalogosView();
    } else if (action === "del-mision") {
      if (!confirm("¿Eliminar esta misión del catálogo?")) return;
      await api(`/misiones/${id}`, { method: "DELETE" });
      showToast("Misión eliminada");
      await loadCatalogosView();
    } else if (action === "del-cv") {
      if (!confirm("¿Eliminar este centro de votación?")) return;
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
// Cerrar modales con Escape
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closePersonModal();
    closeFamiliaModal();
  }
});

// Restaurar y validar sesión contra el backend al recargar
(async function init() {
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
