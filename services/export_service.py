import io
import re
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config import APP_NAME, APP_VERSION, DB_PATH
from services import catalogo_service, habitante_service, vivienda_service

_HEADER_FILL = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
_SUBHEADER_FILL = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_WARN_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

_HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=13, bold=True, color="1D4ED8")
_SECTION_FONT = Font(name="Calibri", size=10, bold=True, color="1E3A8A")
_BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
_BODY_FONT = Font(name="Calibri", size=10, color="0F172A")

_THIN_SIDE = Side(style="thin", color="CBD5E1")
_CELL_BORDER = Border(
    left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE
)


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip())
    return cleaned.strip("_") or "censo"


def _si_no(flag: bool) -> str:
    return "Sí" if flag else "No"


def _style_table_sheet(ws, headers: list[str], rows: list[list], max_width: int = 42) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _CELL_BORDER
    ws.row_dimensions[1].height = 24

    for r_idx, row_vals in enumerate(rows, start=2):
        ws.append(row_vals)
        is_even = r_idx % 2 == 0
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = _BODY_FONT
            cell.border = _CELL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if is_even:
                cell.fill = _ZEBRA_FILL

    ws.freeze_panes = "A2"
    if headers:
        last_col = get_column_letter(len(headers))
        last_row = max(1, len(rows) + 1)
        ws.auto_filter.ref = f"A1:{last_col}{last_row}"

    # Ajuste automático de anchos
    for col_idx, header in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        best = len(str(header)) + 3
        for row_vals in rows[:200]:
            val = row_vals[col_idx - 1] if col_idx - 1 < len(row_vals) else ""
            longest_line = max((len(line) for line in str(val).splitlines()), default=0)
            best = max(best, longest_line + 3)
        ws.column_dimensions[col_letter].width = min(max(best, 10), max_width)


def _format_bombonas(bombonas: list[dict]) -> str:
    if not bombonas:
        return "Ninguna"
    return ", ".join(f"{b['tipo_bombona']} ({b['cantidad']})" for b in bombonas)


def _bombona_por_tipo(bombonas: list[dict]) -> dict[str, int]:
    conteo = {"10 kg": 0, "18 kg": 0, "27 kg": 0, "43 kg": 0}
    for b in bombonas or []:
        tipo = b.get("tipo_bombona", "")
        if tipo in conteo:
            conteo[tipo] += int(b.get("cantidad", 0))
    return conteo


def generar_excel_censo(calle_id: Optional[int] = None) -> tuple[bytes, str]:
    """Genera un archivo Excel (.xlsx) multi-hoja con el padrón, viviendas, gas y prioritarios."""
    cfg = catalogo_service.obtener_config_comunidad()
    stats = habitante_service.obtener_estadisticas()
    viviendas = vivienda_service.listar_viviendas(calle_id=calle_id)
    habitantes = habitante_service.listar_habitantes(calle_id=calle_id)
    prioritarios = [h for h in habitantes if h.get("es_prioritario")]

    calle_label = "Todas las calles"
    slug_ambito = "completo"
    if calle_id is not None:
        calles = vivienda_service.listar_calles(solo_activas=False)
        match = next((c for c in calles if c["id"] == calle_id), None)
        if not match:
            raise ValueError("La calle seleccionada no existe.")
        calle_label = match["nombre"]
        slug_ambito = _slug(match["nombre"])

    wb = Workbook()

    # =========================================================================
    # HOJA 1: RESUMEN
    # =========================================================================
    ws_res = wb.active
    ws_res.title = "Resumen"
    ws_res["A1"] = f"{cfg.get('nombre_consejo') or APP_NAME} — Reporte Censal"
    ws_res["A1"].font = _TITLE_FONT
    ws_res["A2"] = (
        f"Sector: {cfg.get('sector') or '—'} | Parroquia: {cfg.get('parroquia') or '—'} | "
        f"Municipio: {cfg.get('municipio') or '—'} | Estado: {cfg.get('estado') or 'Falcón'}"
    )
    ws_res["A2"].font = _BODY_FONT
    ws_res["A3"] = (
        f"RIF: {cfg.get('rif') or '—'} | Ámbito: {calle_label} | "
        f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')} ({APP_NAME} v{APP_VERSION})"
    )
    ws_res["A3"].font = _BODY_FONT

    # Indicadores calculados sobre el ámbito exportado
    estados_ambito: dict[str, int] = {}
    bombonas_ambito: dict[str, int] = {}
    for v in viviendas:
        est = v.get("estado_inmueble") or "Sin estado"
        estados_ambito[est] = estados_ambito.get(est, 0) + 1
        for b in v.get("bombonas") or []:
            tipo = b["tipo_bombona"]
            bombonas_ambito[tipo] = bombonas_ambito.get(tipo, 0) + int(b["cantidad"])

    familias_unicas = {h["familia_id"] for h in habitantes}
    sexos = {"M": 0, "F": 0}
    mayores_60 = 0
    menores_18 = 0
    for h in habitantes:
        sexos[h["sexo"]] = sexos.get(h["sexo"], 0) + 1
        if h["edad"] >= 60:
            mayores_60 += 1
        if h["edad"] < 18:
            menores_18 += 1

    resumen_rows = [
        ("INDICADORES DEL ÁMBITO EXPORTADO", ""),
        ("Viviendas registradas", len(viviendas)),
        ("  · Casas habitadas", estados_ambito.get("Casa Habitada", 0)),
        ("  · Casas deshabitadas", estados_ambito.get("Casa Deshabitada", 0)),
        ("  · Terrenos baldíos", estados_ambito.get("Terreno Baldío", 0)),
        ("Núcleos familiares con integrantes", len(familias_unicas)),
        ("Habitantes activos", len(habitantes)),
        ("  · Masculino (M)", sexos.get("M", 0)),
        ("  · Femenino (F)", sexos.get("F", 0)),
        ("  · Adultos mayores (60+)", mayores_60),
        ("  · Menores de edad (<18)", menores_18),
        ("Casos prioritarios de salud", len(prioritarios)),
        ("", ""),
        ("BOMBONAS DE GAS EN EL ÁMBITO", "Cantidad"),
    ]
    if bombonas_ambito:
        for tipo, cant in sorted(bombonas_ambito.items()):
            resumen_rows.append((f"Bombona {tipo}", cant))
    else:
        resumen_rows.append(("Sin bombonas registradas", 0))

    if calle_id is None and stats.get("misiones_resumen"):
        resumen_rows.append(("", ""))
        resumen_rows.append(("MISIONES / PENSIONES (COMUNIDAD)", "Beneficiarios"))
        for m in stats["misiones_resumen"]:
            resumen_rows.append((m.get("nombre", ""), m.get("total", 0)))

    row_cursor = 5
    for label, val in resumen_rows:
        c1 = ws_res.cell(row=row_cursor, column=1, value=label)
        c2 = ws_res.cell(row=row_cursor, column=2, value=val)
        if label.isupper() and label:
            c1.fill = _SUBHEADER_FILL
            c2.fill = _SUBHEADER_FILL
            c1.font = _SECTION_FONT
            c2.font = _SECTION_FONT
            c1.border = _CELL_BORDER
            c2.border = _CELL_BORDER
        elif label:
            c1.font = _BOLD_FONT if not label.startswith("  ") else _BODY_FONT
            c2.font = _BODY_FONT
            c1.border = _CELL_BORDER
            c2.border = _CELL_BORDER
        row_cursor += 1

    ws_res.column_dimensions["A"].width = 42
    ws_res.column_dimensions["B"].width = 18

    # =========================================================================
    # HOJA 2: PADRÓN DE HABITANTES
    # =========================================================================
    ws_hab = wb.create_sheet("Padrón Habitantes")
    hab_headers = [
        "Calle",
        "Casa N°",
        "Núcleo Familiar",
        "Jefe",
        "Nombres",
        "Apellidos",
        "Cédula",
        "Fecha Nac.",
        "Edad",
        "Sexo",
        "Parentesco",
        "Teléfono",
        "Ocupación",
        "Grado Instrucción",
        "Institución Educativa",
        "Centro de Votación",
        "Obs. Electoral",
        "Condiciones de Salud y T(x)",
        "Prioritario",
        "Misiones / Pensiones",
    ]
    hab_rows = []
    for h in habitantes:
        salud_txt = (
            "; ".join(
                f"{s['condicion']}{' [T(x): ' + s['tratamiento'] + ']' if s.get('tratamiento') else ''}"
                for s in (h.get("salud") or [])
            )
            or "Sano"
        )
        misiones_txt = ", ".join(m["nombre"] for m in (h.get("misiones") or [])) or "Ninguna"
        hab_rows.append(
            [
                h.get("calle_nombre") or "",
                h.get("numero_casa") or "",
                h.get("nombre_nucleo") or "",
                _si_no(bool(h.get("es_jefe_familia"))),
                h.get("nombres") or "",
                h.get("apellidos") or "",
                h.get("cedula_completa") or "Sin C.I.",
                h.get("fecha_nacimiento") or "",
                h.get("edad", 0),
                h.get("sexo") or "",
                h.get("parentesco") or "",
                h.get("telefono") or "",
                h.get("ocupacion") or "",
                h.get("grado_instruccion") or "",
                h.get("institucion_educativa") or "",
                h.get("centro_votacion_nombre") or "",
                h.get("observacion_electoral") or "",
                salud_txt,
                _si_no(bool(h.get("es_prioritario"))),
                misiones_txt,
            ]
        )
    _style_table_sheet(ws_hab, hab_headers, hab_rows)

    # =========================================================================
    # HOJA 3: VIVIENDAS Y SERVICIOS (GAS, AGUA, CORPOELEC, HIDROFALCÓN)
    # =========================================================================
    ws_viv = wb.create_sheet("Viviendas y Servicios")
    viv_headers = [
        "Calle",
        "Casa / Parcela N°",
        "Estado Inmueble",
        "Documentos",
        "Corpoelec Contrato",
        "Corpoelec Medidor",
        "Hidrofalcón Contrato",
        "Hidrofalcón Medidor",
        "Tanques Agua",
        "Litros Agua",
        "Gas 10 kg",
        "Gas 18 kg",
        "Gas 27 kg",
        "Gas 43 kg",
        "Resumen Bombonas",
        "Familias",
        "Habitantes",
        "Observaciones",
    ]
    viv_rows = []
    for v in viviendas:
        bmap = _bombona_por_tipo(v.get("bombonas") or [])
        viv_rows.append(
            [
                v.get("calle_nombre") or "",
                v.get("numero_casa") or "",
                v.get("estado_inmueble") or "",
                v.get("documentos_casa") or "",
                _si_no(bool(v.get("corpoelec_contrato"))),
                _si_no(bool(v.get("corpoelec_medidor"))),
                _si_no(bool(v.get("hidrofalcon_contrato"))),
                _si_no(bool(v.get("hidrofalcon_medidor"))),
                v.get("agua_cantidad_tanques", 0),
                v.get("agua_litros_total", 0),
                bmap["10 kg"],
                bmap["18 kg"],
                bmap["27 kg"],
                bmap["43 kg"],
                _format_bombonas(v.get("bombonas") or []),
                v.get("total_familias", 0),
                v.get("total_habitantes", 0),
                v.get("observaciones") or "",
            ]
        )
    _style_table_sheet(ws_viv, viv_headers, viv_rows)

    # =========================================================================
    # HOJA 4: CASOS PRIORITARIOS DE SALUD
    # =========================================================================
    ws_prio = wb.create_sheet("Casos Prioritarios")
    prio_headers = [
        "Calle",
        "Casa N°",
        "Núcleo Familiar",
        "Nombre Completo",
        "Cédula",
        "Edad",
        "Teléfono",
        "Condición Prioritaria",
        "Tratamiento T(x)",
    ]
    prio_rows = []
    for h in prioritarios:
        for s in h.get("salud") or []:
            if s.get("es_prioritario"):
                prio_rows.append(
                    [
                        h.get("calle_nombre") or "",
                        h.get("numero_casa") or "",
                        h.get("nombre_nucleo") or "",
                        f"{h.get('nombres', '')} {h.get('apellidos', '')}".strip(),
                        h.get("cedula_completa") or "Sin C.I.",
                        h.get("edad", 0),
                        h.get("telefono") or "",
                        s.get("condicion") or "",
                        s.get("tratamiento") or "No especificado",
                    ]
                )
    _style_table_sheet(ws_prio, prio_headers, prio_rows)
    for r_idx in range(2, len(prio_rows) + 2):
        ws_prio.cell(row=r_idx, column=8).fill = _WARN_FILL

    buffer = io.BytesIO()
    wb.save(buffer)
    fecha_tag = datetime.now().strftime("%Y%m%d")
    filename = f"censo_acosta_{slug_ambito}_{fecha_tag}.xlsx"
    return buffer.getvalue(), filename


def generar_respaldo_bd() -> tuple[bytes, str]:
    """Crea una copia íntegra y atómica de la BD SQLite (compatible con modo WAL)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    src_conn = None
    dst_conn = None
    try:
        src_conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
        dst_conn = sqlite3.connect(str(tmp_path))
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    try:
        data = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return data, f"respaldo_censo_acosta_{stamp}.db"