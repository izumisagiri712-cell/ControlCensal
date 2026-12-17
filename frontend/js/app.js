const $ = (id) => document.getElementById(id);

const state = {
  user: null,
  calles: [],
  viviendas: [],
  habitantes: [],
};

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Error en la solicitud");
  return data;
}

function showView(name) {
  ["inicio", "reg-vivienda", "reg-habitante", "documentos", "exportar"].forEach((v) => {
    $(`view-${v}`).classList.toggle("hidden", v !== name);
  });
  $("mobile-nav").classList.add("hidden");
  if (name === "inicio") loadDashboard();
  if (name === "reg-habitante") loadViviendasSelect();
}

async function loadDashboard() {
  try {
    const stats = await api("/estadisticas");
    $("stat-viviendas").textContent = stats.total_viviendas ?? stats.viviendas ?? 0;
    $("stat-familias").textContent = stats.total_familias ?? stats.familias ?? 0;
    $("stat-habitantes").textContent = stats.total_habitantes ?? stats.habitantes ?? 0;
    $("stat-prioritarios").textContent = stats.casos_prioritarios ?? stats.prioritarios ?? 0;
  } catch (e) {
    console.error(e);
  }
  await loadCalles();
  await loadHabitantes();
}

async function loadCalles() {
  state.calles = await api("/calles");
  const filterSel = $("filter-calle");
  const vivSel = $("viv-calle");
  const currentFilter = filterSel.value;
  filterSel.innerHTML = `<option value="">Todas las calles</option>` +
    state.calles.map((c) => `<option value="${c.id}">${c.nombre}</option>`).join("");
  filterSel.value = currentFilter;
  vivSel.innerHTML = state.calles.map((c) => `<option value="${c.id}">${c.nombre}</option>`).join("");
}

async function loadHabitantes() {
  const params = new URLSearchParams();
  const q = $("search-input").value.trim();
  const calleId = $("filter-calle").value;
  const soloJefes = $("filter-jefe").checked;
  if (q) params.set("buscar", q);
  if (calleId) params.set("calle_id", calleId);
  if (soloJefes) params.set("solo_jefes", "true");

  const qs = params.toString() ? `?${params.toString()}` : "";
  state.habitantes = await api(`/habitantes${qs}`);
  renderHabitantes();
}

function renderHabitantes() {
  const tbody = $("habitantes-tbody");
  const empty = $("habitantes-empty");
  if (!state.habitantes.length) {
    tbody.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  tbody.innerHTML = state.habitantes.map((h) => `
    <tr data-id="${h.id}" class="hover:bg-blue-50 cursor-pointer transition">
      <td class="px-4 py-3 font-medium text-slate-900">${h.nombres} ${h.apellidos}</td>
      <td class="px-4 py-3 text-slate-600">${h.cedula || "S/C"}</td>
      <td class="px-4 py-3 hidden sm:table-cell text-slate-600">${h.parentesco || "-"}</td>
      <td class="px-4 py-3 hidden md:table-cell text-slate-600">${h.condicion_salud || "Sano"} ${h.tratamiento ? `(${h.tratamiento})` : ""}</td>
      <td class="px-4 py-3 text-right">
        ${h.es_jefe_familia ? `<span class="px-2 py-0.5 text-xs bg-blue-100 text-blue-700 rounded-full font-medium">Jefe</span>` : `<span class="text-xs text-slate-400">Miembro</span>`}
      </td>
    </tr>
  `).join("");
}

async function openPersonModal(id) {
  const h = state.habitantes.find((x) => x.id === Number(id));
  if (!h) return;
  let viv = null;
  if (h.vivienda_id) {
    try { viv = await api(`/viviendas/${h.vivienda_id}`); } catch (_) {}
  }
  const item = (label, val) => `
    <div class="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
      <span class="block text-xs text-slate-500">${label}</span>
      <span class="font-medium text-slate-800">${val || "—"}</span>
    </div>`;

  $("modal-body").innerHTML = [
    item("Nombre Completo", `${h.nombres} ${h.apellidos}`),
    item("Cédula", h.cedula || "Sin cédula"),
    item("Fecha de Nacimiento", h.fecha_nacimiento),
    item("Sexo", h.sexo),
    item("Parentesco", h.parentesco),
    item("Jefe de Familia", h.es_jefe_familia ? "Sí" : "No"),
    item("Teléfono", h.telefono),
    item("Ocupación", h.ocupacion),
    item("Instrucción / Colegio", h.grado_instruccion),
    item("Condición de Salud", h.condicion_salud),
    item("Tratamiento T(x)", h.tratamiento),
    item("Misión / Pensión", h.mision_pension),
    item("Centro de Votación", h.centro_votacion),
    viv ? item("Vivienda / Servicios", `N° ${viv.numero_correlativo} (${viv.estado}) | Elec: ${viv.corpoelec || "-"} | Agua: ${viv.hidrofalcon || "-"} | Gas: ${viv.gas_tipo || "-"}`) : "",
  ].join("");

  $("person-modal").classList.remove("hidden");
  $("person-modal").classList.add("flex");
}

async function loadViviendasSelect() {
  state.viviendas = await api("/viviendas");
  const sel = $("hab-vivienda");
  sel.innerHTML = state.viviendas.map((v) => `<option value="${v.id}">Casa ${v.numero_correlativo} (${v.estado})</option>`).join("");
  if (state.viviendas.length) await loadFamiliasSelect(sel.value);
}

async function loadFamiliasSelect(viviendaId) {
  const familias = await api(`/familias?vivienda_id=${viviendaId}`);
  const sel = $("hab-familia");
  sel.innerHTML = familias.map((f) => `<option value="${f.id}">${f.nombre_familia || `Familia #${f.id}`}</option>`).join("") +
    `<option value="__new__">+ Crear nuevo núcleo familiar</option>`;
  $("new-familia-wrap").classList.toggle("hidden", sel.value !== "__new__");
}

// EVENTOS
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-error").classList.add("hidden");
  try {
    const res = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username: $("login-user").value.trim(), password: $("login-pass").value }),
    });
    state.user = res.usuario || res;
    $("user-badge").textContent = state.user.username || "Usuario";
    $("login-view").classList.add("hidden");
    $("app-panel").classList.remove("hidden");
    showView("inicio");
  } catch (err) {
    $("login-error").textContent = err.message;
    $("login-error").classList.remove("hidden");
  }
});

$("logout-btn").addEventListener("click", () => {
  state.user = null;
  $("app-panel").classList.add("hidden");
  $("login-view").classList.remove("hidden");
  $("login-form").reset();
});

$("menu-toggle").addEventListener("click", () => $("mobile-nav").classList.toggle("hidden"));
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.nav));
});

$("search-input").addEventListener("input", () => loadHabitantes());
$("filter-calle").addEventListener("change", () => loadHabitantes());
$("filter-jefe").addEventListener("change", () => loadHabitantes());

$("habitantes-tbody").addEventListener("click", (e) => {
  const row = e.target.closest("tr[data-id]");
  if (row) openPersonModal(row.dataset.id);
});

$("modal-close").addEventListener("click", () => {
  $("person-modal").classList.add("hidden");
  $("person-modal").classList.remove("flex");
});

$("hab-vivienda").addEventListener("change", (e) => loadFamiliasSelect(e.target.value));
$("hab-familia").addEventListener("change", (e) => {
  $("new-familia-wrap").classList.toggle("hidden", e.target.value !== "__new__");
});

$("form-vivienda").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("viv-msg");
  try {
    await api("/viviendas", {
      method: "POST",
      body: JSON.stringify({
        calle_id: Number($("viv-calle").value),
        numero_correlativo: $("viv-numero").value.trim(),
        estado: $("viv-estado").value,
        documentos: $("viv-docs").value.trim() || null,
        corpoelec: $("viv-corpoelec").value.trim() || null,
        hidrofalcon: $("viv-hidrofalcon").value.trim() || null,
        gas_tipo: $("viv-gas-tipo").value.trim() || null,
        gas_cantidad: Number($("viv-gas-cant").value) || 0,
        tanques_cantidad: Number($("viv-tanque-cant").value) || 0,
        tanques_litros: Number($("viv-tanque-litros").value) || 0,
      }),
    });
    msg.className = "text-sm text-emerald-600 font-medium";
    msg.textContent = "Vivienda guardada.";
    e.target.reset();
  } catch (err) {
    msg.className = "text-sm text-red-600";
    msg.textContent = err.message;
  }
});

$("form-habitante").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("hab-msg");
  try {
    let familiaId = $("hab-familia").value;
    if (familiaId === "__new__") {
      const fam = await api("/familias", {
        method: "POST",
        body: JSON.stringify({
          vivienda_id: Number($("hab-vivienda").value),
          nombre_familia: $("hab-new-familia").value.trim() || `Familia ${$("hab-apellidos").value.trim()}`,
        }),
      });
      familiaId = fam.id;
    }
    await api("/habitantes", {
      method: "POST",
      body: JSON.stringify({
        familia_id: Number(familiaId),
        es_jefe_familia: $("hab-jefe").checked,
        nombres: $("hab-nombres").value.trim(),
        apellidos: $("hab-apellidos").value.trim(),
        cedula: $("hab-cedula").value.trim() || null,
        fecha_nacimiento: $("hab-fnac").value,
        sexo: $("hab-sexo").value,
        parentesco: $("hab-parentesco").value.trim(),
        telefono: $("hab-telefono").value.trim() || null,
        ocupacion: $("hab-ocupacion").value.trim() || null,
        grado_instruccion: $("hab-instruccion").value.trim() || null,
        condicion_salud: $("hab-salud").value.trim() || null,
        tratamiento: $("hab-tx").value.trim() || null,
        mision_pension: $("hab-mision").value.trim() || null,
        centro_votacion: $("hab-votacion").value.trim() || null,
      }),
    });
    msg.className = "text-sm text-emerald-600 font-medium";
    msg.textContent = "Habitante registrado.";
    e.target.reset();
    await loadViviendasSelect();
  } catch (err) {
    msg.className = "text-sm text-red-600";
    msg.textContent = err.message;
  }
});
