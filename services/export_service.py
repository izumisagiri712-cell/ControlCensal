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

# Paleta de colores corporativa (CensoAcosta)
_HEADER_FILL = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
_CALLE_FILL = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
_CASA_FILL = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
_SUBHEADER_FILL = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
_SLATE_FILL = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_JEFE_FILL = PatternFill(start_color="FEFCE8", end_color="FEFCE8", fill_type="solid")
_WARN_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
_TOTAL_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")

_HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_CALLE_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1D4ED8")
_SECTION_FONT = Font(name="Calibri", size=10, bold=True, color="1E3A8A")
_CASA_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
_FAM_FONT = Font(name="Calibri", size=10, bold=True, color="1D4ED8")
_BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
_BODY_FONT = Font(name="Calibri", size=10, color="0F172A")
_MUTED_ITALIC_FONT = Font(name="Calibri", size=9.5, italic=True, color="475569")

_THIN_SIDE = Side(style="thin", color="CBD5E1")
_MED_BLUE_SIDE = Side(style="medium", color="1D4ED8")
_CELL_BORDER = Border(
    left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE
)
_TOP_ACCENT_BORDER = Border(
    left=_THIN_SIDE, right=_THIN_SIDE, top=_MED_BLUE_SIDE, bottom=_THIN_SIDE
)


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip())
    return cleaned.strip("_") or "censo"


def _si_no(flag: bool) -> str:
    return "Sí" if flag else "No"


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


def _configure_print_landscape(ws) -> None:
    """Ajusta la hoja en horizontal a 1 página de ancho para impresión limpia."""
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _add_merged_band(
    ws,
    row_idx: int,
    num_cols: int,
    text: str,
    fill: PatternFill,
    font: Font,
    height: float = 22,
    border: Border = _CELL_BORDER,
    horizontal: str = "left",
) -> None:
    ws.merge_cells(
        start_row=row_idx, start_column=1, end_row=row_idx, end_column=num_cols
    )
    first_cell = ws.cell(row=row_idx, column=1, value=text)
    first_cell.alignment = Alignment(
        horizontal=horizontal, vertical="center", wrap_text=True
    )
    for col_idx in range(1, num_cols + 1):
        c = ws.cell(row=row_idx, column=col_idx)
        c.fill = fill
        c.font = font
        c.border = border
    ws.row_dimensions[row_idx].height = height


def _style_table_sheet(
    ws, headers: list[str], rows: list[list], max_width: int = 42
) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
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

    for col_idx, header in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        best = len(str(header)) + 3
        for row_vals in rows[:250]:
            val = row_vals[col_idx - 1] if col_idx - 1 < len(row_vals) else ""
            longest_line = max((len(line) for line in str(val).splitlines()), default=0)
            best = max(best, longest_line + 3)
        ws.column_dimensions[col_letter].width = min(max(best, 10), max_width)

    _configure_print_landscape(ws)


def generar_excel_censo(calle_id: Optional[int] = None) -> tuple[bytes, str]:
    """
    Genera un archivo Excel (.xlsx) integral de 5 hojas:
    1) Resumen General (indicadores, desglose por calle con fórmulas SUM, gas y misiones)
    2) Cuaderno Descriptivo (Calle -> Casa -> Servicios -> Núcleos -> Integrantes)
    3) Padrón Habitantes (tabla plana con filtros)
    4) Viviendas y Servicios (tabla plana con filtros)
    5) Casos Prioritarios (salud prioritaria y T(x))
    """
    cfg = catalogo_service.obtener_config_comunidad()

    if calle_id is not None:
        calles_todas = vivienda_service.listar_calles(solo_activas=False)
        calles = [c for c in calles_todas if c["id"] == calle_id]
        if not calles:
            raise ValueError("La calle seleccionada no existe.")
        calle_label = calles[0]["nombre"]
        slug_ambito = _slug(calles[0]["nombre"])
    else:
        calles = vivienda_service.listar_calles(solo_activas=True)
        calle_label = "Todas las calles (Censo completo)"
        slug_ambito = "completo"

    viviendas = vivienda_service.listar_viviendas(calle_id=calle_id)
    viv_ids = {v["id"] for v in viviendas}
    familias = [
        f for f in habitante_service.listar_familias() if f["vivienda_id"] in viv_ids
    ]
    habitantes = habitante_service.listar_habitantes(calle_id=calle_id)
    prioritarios = [h for h in habitantes if h.get("es_prioritario")]

    # Indexación jerárquica compartida
    viviendas_por_calle: dict[int, list[dict]] = {}
    for v in viviendas:
        viviendas_por_calle.setdefault(v["calle_id"], []).append(v)

    familias_por_viv: dict[int, list[dict]] = {}
    for f in familias:
        familias_por_viv.setdefault(f["vivienda_id"], []).append(f)

    habs_por_fam: dict[int, list[dict]] = {}
    for h in habitantes:
        habs_por_fam.setdefault(h["familia_id"], []).append(h)

    wb = Workbook()
    fecha_emision = datetime.now().strftime("%d/%m/%Y %H:%M")

    # =========================================================================
    # HOJA 1: RESUMEN GENERAL (INDICADORES + DESGLOSE POR CALLE + GAS/MISIONES)
    # =========================================================================
    ws_res = wb.active
    ws_res.title = "Resumen General"
    ws_res["A1"] = f"{cfg.get('nombre_consejo') or APP_NAME} — Reporte Censal Integral"
    ws_res["A1"].font = _TITLE_FONT
    ws_res["A2"] = (
        f"Sector: {cfg.get('sector') or '—'} | Parroquia: {cfg.get('parroquia') or '—'} | "
        f"Municipio: {cfg.get('municipio') or '—'} | Estado: {cfg.get('estado') or 'Falcón'}"
    )
    ws_res["A2"].font = _BODY_FONT
    ws_res["A3"] = (
        f"RIF: {cfg.get('rif') or '—'} | Ámbito: {calle_label} | "
        f"Generado: {fecha_emision} ({APP_NAME} v{APP_VERSION})"
    )
    ws_res["A3"].font = _BODY_FONT

    # Indicadores generales calculados sobre el ámbito
    estados_ambito = {"Casa Habitada": 0, "Casa Deshabitada": 0, "Terreno Baldío": 0}
    bombonas_ambito: dict[str, int] = {}
    for v in viviendas:
        est = v.get("estado_inmueble") or ""
        estados_ambito[est] = estados_ambito.get(est, 0) + 1
        for b in v.get("bombonas") or []:
            tipo = b["tipo_bombona"]
            bombonas_ambito[tipo] = bombonas_ambito.get(tipo, 0) + int(b["cantidad"])

    hombres = sum(1 for h in habitantes if h.get("sexo") == "M")
    mujeres = sum(1 for h in habitantes if h.get("sexo") == "F")
    mayores_60 = sum(1 for h in habitantes if h.get("edad", 0) >= 60)
    menores_18 = sum(1 for h in habitantes if h.get("edad", 0) < 18)

    misiones_ambito: dict[str, int] = {}
    for h in habitantes:
        for m in h.get("misiones") or []:
            misiones_ambito[m["nombre"]] = misiones_ambito.get(m["nombre"], 0) + 1

    # Bloque 1A: Indicadores Globales
    row_cursor = 5
    ws_res.cell(row=row_cursor, column=1, value="INDICADORES GENERALES DEL ÁMBITO")
    ws_res.cell(row=row_cursor, column=2, value="Total")
    ws_res.cell(row=row_cursor, column=4, value="DEMOGRAFÍA Y SALUD")
    ws_res.cell(row=row_cursor, column=5, value="Total")
    for col_idx in (1, 2, 4, 5):
        c = ws_res.cell(row=row_cursor, column=col_idx)
        c.fill = _HEADER_FILL
        c.font = _HEADER_FONT
        c.border = _CELL_BORDER
        c.alignment = Alignment(horizontal="center" if col_idx in (2, 5) else "left", vertical="center")
    ws_res.row_dimensions[row_cursor].height = 22

    pares_globales = [
        ("Calles incluidas", len(calles), "Habitantes activos", len(habitantes)),
        ("Viviendas / Parcelas registradas", len(viviendas), "  · Masculino (M)", hombres),
        ("  · Casas habitadas", estados_ambito.get("Casa Habitada", 0), "  · Femenino (F)", mujeres),
        ("  · Casas deshabitadas", estados_ambito.get("Casa Deshabitada", 0), "  · Adultos mayores (60+)", mayores_60),
        ("  · Terrenos baldíos", estados_ambito.get("Terreno Baldío", 0), "  · Menores de edad (<18)", menores_18),
        ("Núcleos familiares registrados", len(familias), "Casos prioritarios de salud", len(prioritarios)),
    ]
    for izq_lbl, izq_val, der_lbl, der_val in pares_globales:
        row_cursor += 1
        for col_idx, val, is_label in (
            (1, izq_lbl, True),
            (2, izq_val, False),
            (4, der_lbl, True),
            (5, der_val, False),
        ):
            c = ws_res.cell(row=row_cursor, column=col_idx, value=val)
            c.border = _CELL_BORDER
            if is_label:
                c.font = _BODY_FONT if str(val).startswith("  ") else _BOLD_FONT
            else:
                c.font = _BOLD_FONT
                c.alignment = Alignment(horizontal="center")

    # Bloque 1B: Desglose Comparativo por Calle (con fórmulas =SUM)
    row_cursor += 2
    calle_headers = [
        "Calle / Sector",
        "Viviendas",
        "Habitadas",
        "Deshab.",
        "Baldíos",
        "Familias",
        "Habitantes",
        "Prioritarios",
        "Gas 10 kg",
        "Gas 18 kg",
        "Gas 27 kg",
        "Gas 43 kg",
    ]
    for col_idx, h_text in enumerate(calle_headers, start=1):
        c = ws_res.cell(row=row_cursor, column=col_idx, value=h_text)
        c.fill = _HEADER_FILL
        c.font = _HEADER_FONT
        c.border = _CELL_BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws_res.row_dimensions[row_cursor].height = 24

    calle_start_row = row_cursor + 1
    for idx_c, calle in enumerate(calles):
        row_cursor += 1
        vivs_c = viviendas_por_calle.get(calle["id"], [])
        fams_c = [f for v in vivs_c for f in familias_por_viv.get(v["id"], [])]
        habs_c = [h for f in fams_c for h in habs_por_fam.get(f["id"], [])]
        prio_c = sum(1 for h in habs_c if h.get("es_prioritario"))

        hab_v = sum(1 for v in vivs_c if v.get("estado_inmueble") == "Casa Habitada")
        des_v = sum(1 for v in vivs_c if v.get("estado_inmueble") == "Casa Deshabitada")
        bal_v = sum(1 for v in vivs_c if v.get("estado_inmueble") == "Terreno Baldío")

        gas_c = {"10 kg": 0, "18 kg": 0, "27 kg": 0, "43 kg": 0}
        for v in vivs_c:
            bmap = _bombona_por_tipo(v.get("bombonas") or [])
            for k in gas_c:
                gas_c[k] += bmap[k]

        vals = [
            calle["nombre"],
            len(vivs_c),
            hab_v,
            des_v,
            bal_v,
            len(fams_c),
            len(habs_c),
            prio_c,
            gas_c["10 kg"],
            gas_c["18 kg"],
            gas_c["27 kg"],
            gas_c["43 kg"],
        ]
        for col_idx, val in enumerate(vals, start=1):
            c = ws_res.cell(row=row_cursor, column=col_idx, value=val)
            c.border = _CELL_BORDER
            c.font = _BOLD_FONT if col_idx == 1 else _BODY_FONT
            c.alignment = Alignment(horizontal="left" if col_idx == 1 else "center")
            if idx_c % 2 == 1:
                c.fill = _ZEBRA_FILL

    if calles:
        calle_end_row = row_cursor
        row_cursor += 1
        c_tot = ws_res.cell(row=row_cursor, column=1, value="TOTAL GENERAL")
        c_tot.font = _BOLD_FONT
        c_tot.fill = _TOTAL_FILL
        c_tot.border = _CELL_BORDER
        for col_idx in range(2, len(calle_headers) + 1):
            col_let = get_column_letter(col_idx)
            c = ws_res.cell(
                row=row_cursor,
                column=col_idx,
                value=f"=SUM({col_let}{calle_start_row}:{col_let}{calle_end_row})",
            )
            c.font = _BOLD_FONT
            c.fill = _TOTAL_FILL
            c.border = _CELL_BORDER
            c.alignment = Alignment(horizontal="center")

    # Bloque 1C: Resumen de Gas y Misiones en paralelo
    row_cursor += 2
    sub_start = row_cursor
    ws_res.cell(row=sub_start, column=1, value="BOMBONAS DE GAS (RESUMEN)")
    ws_res.cell(row=sub_start, column=2, value="Cantidad")
    ws_res.cell(row=sub_start, column=4, value="MISIONES / PENSIONES")
    ws_res.cell(row=sub_start, column=5, value="Beneficiarios")
    for col_idx in (1, 2, 4, 5):
        c = ws_res.cell(row=sub_start, column=col_idx)
        c.fill = _SUBHEADER_FILL
        c.font = _SECTION_FONT
        c.border = _CELL_BORDER
        c.alignment = Alignment(horizontal="center" if col_idx in (2, 5) else "left")

    gas_items = sorted(bombonas_ambito.items()) or [("Sin bombonas registradas", 0)]
    mis_items = sorted(misiones_ambito.items(), key=lambda x: (-x[1], x[0])) or [
        ("Sin beneficiarios registrados", 0)
    ]
    max_sub = max(len(gas_items), len(mis_items))
    for i in range(max_sub):
        r = sub_start + 1 + i
        if i < len(gas_items):
            c1 = ws_res.cell(row=r, column=1, value=f"Bombona {gas_items[i][0]}" if bombonas_ambito else gas_items[i][0])
            c2 = ws_res.cell(row=r, column=2, value=gas_items[i][1])
            c1.font = _BODY_FONT
            c2.font = _BOLD_FONT
            c2.alignment = Alignment(horizontal="center")
            c1.border = _CELL_BORDER
            c2.border = _CELL_BORDER
        if i < len(mis_items):
            c4 = ws_res.cell(row=r, column=4, value=mis_items[i][0])
            c5 = ws_res.cell(row=r, column=5, value=mis_items[i][1])
            c4.font = _BODY_FONT
            c5.font = _BOLD_FONT
            c5.alignment = Alignment(horizontal="center")
            c4.border = _CELL_BORDER
            c5.border = _CELL_BORDER

    # Anchos de columnas Hoja 1
    res_widths = {
        "A": 34, "B": 12, "C": 11, "D": 28, "E": 12, "F": 11,
        "G": 12, "H": 12, "I": 11, "J": 11, "K": 11, "L": 11,
    }
    for col_let, width in res_widths.items():
        ws_res.column_dimensions[col_let].width = width
    _configure_print_landscape(ws_res)

    # =========================================================================
    # HOJA 2: CUADERNO DESCRIPTIVO (CALLE -> CASA -> FAMILIAS -> INTEGRANTES)
    # =========================================================================
    ws_cua = wb.create_sheet("Cuaderno Descriptivo")
    num_cua_cols = 11
    cua_headers = [
        "N° / Rol",
        "Nombre Completo",
        "Cédula",
        "Edad / Sexo",
        "Fecha Nac.",
        "Parentesco",
        "Teléfono / Ocupación",
        "Educación",
        "Centro de Votación",
        "Salud y T(x)",
        "Misiones / Pensiones",
    ]
    cua_widths = [11, 26, 14, 12, 12, 16, 24, 24, 24, 30, 24]
    for col_idx, width in enumerate(cua_widths, start=1):
        ws_cua.column_dimensions[get_column_letter(col_idx)].width = width

    ws_cua["A1"] = f"CUADERNO CENSAL DESCRIPTIVO — {cfg.get('nombre_consejo') or APP_NAME}"
    ws_cua["A1"].font = _TITLE_FONT
    ws_cua["A2"] = (
        f"Sector: {cfg.get('sector') or '—'} | Ámbito: {calle_label} | "
        f"Viviendas: {len(viviendas)} · Familias: {len(familias)} · Habitantes: {len(habitantes)} | "
        f"Emitido: {fecha_emision}"
    )
    ws_cua["A2"].font = _BODY_FONT

    r_cua = 4
    if not calles:
        _add_merged_band(
            ws_cua, r_cua, num_cua_cols,
            "No hay calles activas registradas en el sistema.",
            _ZEBRA_FILL, _MUTED_ITALIC_FONT,
        )

    for calle in calles:
        vivs_c = viviendas_por_calle.get(calle["id"], [])
        fams_c_cnt = sum(len(familias_por_viv.get(v["id"], [])) for v in vivs_c)
        habs_c_cnt = sum(
            len(habs_por_fam.get(f["id"], []))
            for v in vivs_c
            for f in familias_por_viv.get(v["id"], [])
        )

        # Banda principal de la Calle
        _add_merged_band(
            ws_cua,
            r_cua,
            num_cua_cols,
            f"CALLE: {calle['nombre'].upper()}   —   "
            f"{len(vivs_c)} vivienda(s) · {fams_c_cnt} familia(s) · {habs_c_cnt} habitante(s)",
            _CALLE_FILL,
            _CALLE_FONT,
            height=26,
        )
        r_cua += 1

        if not vivs_c:
            _add_merged_band(
                ws_cua, r_cua, num_cua_cols,
                "Sin viviendas registradas en esta calle.",
                _ZEBRA_FILL, _MUTED_ITALIC_FONT, height=20,
            )
            r_cua += 2
            continue

        for v in vivs_c:
            fams_v = familias_por_viv.get(v["id"], [])
            habs_v_cnt = sum(len(habs_por_fam.get(f["id"], [])) for f in fams_v)

            # Cabecera de la Casa / Parcela
            _add_merged_band(
                ws_cua,
                r_cua,
                num_cua_cols,
                f"CASA / PARCELA N° {v['numero_casa']}   |   Estado: {v['estado_inmueble']}   |   "
                f"Resumen: {len(fams_v)} familia(s) — {habs_v_cnt} integrante(s)",
                _CASA_FILL,
                _CASA_FONT,
                height=22,
                border=_TOP_ACCENT_BORDER,
            )
            r_cua += 1

            # Servicios, bombonas, documentos y observaciones de la casa
            if v.get("estado_inmueble") == "Terreno Baldío":
                detalles_v = [f"Documentos: {v.get('documentos_casa') or 'Sin indicar'}"]
            else:
                detalles_v = [
                    f"Corpoelec: Contrato {_si_no(bool(v['corpoelec_contrato']))} / Medidor {_si_no(bool(v['corpoelec_medidor']))}",
                    f"Hidrofalcón: Contrato {_si_no(bool(v['hidrofalcon_contrato']))} / Medidor {_si_no(bool(v['hidrofalcon_medidor']))}",
                    f"Gas: {_format_bombonas(v.get('bombonas') or [])}",
                    f"Agua: {v['agua_cantidad_tanques']} tanque(s) ({v['agua_litros_total']} L)",
                ]
                if v.get("documentos_casa"):
                    detalles_v.append(f"Doc: {v['documentos_casa']}")
            if v.get("observaciones"):
                detalles_v.append(f"Obs: {v['observaciones']}")

            _add_merged_band(
                ws_cua,
                r_cua,
                num_cua_cols,
                "   ·   ".join(detalles_v),
                _ZEBRA_FILL,
                _BODY_FONT,
                height=24,
            )
            r_cua += 1

            if not fams_v:
                if v.get("estado_inmueble") == "Casa Habitada":
                    _add_merged_band(
                        ws_cua, r_cua, num_cua_cols,
                        "Sin núcleos familiares registrados en esta vivienda.",
                        _ZEBRA_FILL, _MUTED_ITALIC_FONT, height=19,
                    )
                    r_cua += 1
                r_cua += 1  # Espacio en blanco entre casas
                continue

            for f in fams_v:
                members = habs_por_fam.get(f["id"], [])
                fam_title = f"Núcleo Familiar: {f['nombre_nucleo']} ({len(members)} integrante(s))"
                if f.get("observaciones"):
                    fam_title += f"   —   Obs: {f['observaciones']}"
                _add_merged_band(
                    ws_cua, r_cua, num_cua_cols,
                    fam_title, _SUBHEADER_FILL, _FAM_FONT, height=20,
                )
                r_cua += 1

                # Encabezado de integrantes del núcleo
                for col_idx, h_text in enumerate(cua_headers, start=1):
                    c = ws_cua.cell(row=r_cua, column=col_idx, value=h_text)
                    c.fill = _SLATE_FILL
                    c.font = _HEADER_FONT
                    c.border = _CELL_BORDER
                    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                ws_cua.row_dimensions[r_cua].height = 20
                r_cua += 1

                if not members:
                    _add_merged_band(
                        ws_cua, r_cua, num_cua_cols,
                        "Núcleo sin integrantes activos registrados.",
                        _ZEBRA_FILL, _MUTED_ITALIC_FONT, height=19,
                    )
                    r_cua += 1
                    continue

                for idx_m, h in enumerate(members, start=1):
                    es_jefe = bool(h.get("es_jefe_familia"))
                    rol_tag = "★ JEFE" if es_jefe else str(idx_m)

                    tel_ocu = " / ".join(
                        p for p in (h.get("telefono"), h.get("ocupacion")) if p
                    ) or "—"
                    educ = " — ".join(
                        p for p in (h.get("grado_instruccion"), h.get("institucion_educativa")) if p
                    ) or "—"

                    cv_nombre = h.get("centro_votacion_nombre") or ""
                    obs_el = h.get("observacion_electoral") or ""
                    if cv_nombre and obs_el:
                        cv_txt = f"{cv_nombre} ({obs_el})"
                    else:
                        cv_txt = cv_nombre or obs_el or "—"

                    salud_items = h.get("salud") or []
                    if salud_items:
                        salud_txt = "\n".join(
                            f"• {s['condicion']}"
                            f"{' [PRIO]' if s.get('es_prioritario') else ''}"
                            f"{' — T(x): ' + s['tratamiento'] if s.get('tratamiento') else ''}"
                            for s in salud_items
                        )
                    else:
                        salud_txt = "Sano"

                    misiones_txt = (
                        ", ".join(m["nombre"] for m in (h.get("misiones") or []))
                        or "—"
                    )

                    row_vals = [
                        rol_tag,
                        f"{h.get('nombres', '')} {h.get('apellidos', '')}".strip(),
                        h.get("cedula_completa") or "Sin C.I.",
                        f"{h.get('edad', 0)} a. / {h.get('sexo', '')}",
                        h.get("fecha_nacimiento") or "",
                        h.get("parentesco") or "",
                        tel_ocu,
                        educ,
                        cv_txt,
                        salud_txt,
                        misiones_txt,
                    ]

                    for col_idx, val in enumerate(row_vals, start=1):
                        c = ws_cua.cell(row=r_cua, column=col_idx, value=val)
                        c.border = _CELL_BORDER
                        c.font = _BOLD_FONT if (es_jefe and col_idx in (1, 2)) else _BODY_FONT
                        c.alignment = Alignment(
                            horizontal="center" if col_idx in (1, 3, 4, 5) else "left",
                            vertical="top",
                            wrap_text=True,
                        )
                        if es_jefe:
                            c.fill = _JEFE_FILL
                        elif idx_m % 2 == 0:
                            c.fill = _ZEBRA_FILL
                        if col_idx == 10 and h.get("es_prioritario"):
                            c.fill = _WARN_FILL

                    # Altura adaptada si tiene varias condiciones de salud
                    lineas_salud = max(1, salud_txt.count("\n") + 1)
                    ws_cua.row_dimensions[r_cua].height = max(20, lineas_salud * 16 + 6)
                    r_cua += 1

            r_cua += 1  # Separador visual entre viviendas

        r_cua += 1  # Separador visual entre calles

    ws_cua.freeze_panes = "A4"
    _configure_print_landscape(ws_cua)

    # =========================================================================
    # HOJA 3: PADRÓN DE HABITANTES (PLANO CON FILTROS)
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
    # HOJA 4: VIVIENDAS Y SERVICIOS (PLANO CON FILTROS)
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
    # HOJA 5: CASOS PRIORITARIOS DE SALUD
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