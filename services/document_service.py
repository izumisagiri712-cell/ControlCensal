import io
import re
from datetime import date, datetime
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import APP_NAME, APP_VERSION
from database.connection import db_session
from services import catalogo_service, habitante_service, vivienda_service

_MESES_ES = (
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

_COLOR_PRIMARY = colors.HexColor("#1d4ed8")
_COLOR_DARK = colors.HexColor("#0f172a")
_COLOR_MUTED = colors.HexColor("#475569")
_COLOR_BG_SOFT = colors.HexColor("#eff6ff")
_COLOR_BORDER = colors.HexColor("#cbd5e1")


def _safe(value) -> str:
    """Escapa texto para evitar fallos XML en párrafos de ReportLab."""
    if value is None:
        return ""
    return xml_escape(str(value).strip())


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip())
    return cleaned.strip("_") or "documento"


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "membrete": ParagraphStyle(
            "Membrete",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=12.5,
            alignment=TA_CENTER,
            textColor=_COLOR_DARK,
        ),
        "membrete_sub": ParagraphStyle(
            "MembreteSub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            alignment=TA_CENTER,
            textColor=_COLOR_MUTED,
        ),
        "titulo": ParagraphStyle(
            "TituloDoc",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=18,
            alignment=TA_CENTER,
            textColor=_COLOR_PRIMARY,
            spaceBefore=10,
            spaceAfter=12,
        ),
        "subtitulo": ParagraphStyle(
            "SubtituloDoc",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=_COLOR_PRIMARY,
            spaceBefore=10,
            spaceAfter=5,
        ),
        "cuerpo": ParagraphStyle(
            "CuerpoDoc",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=17,
            alignment=TA_JUSTIFY,
            textColor=_COLOR_DARK,
            spaceAfter=10,
        ),
        "celda": ParagraphStyle(
            "CeldaTabla",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=_COLOR_DARK,
        ),
        "celda_bold": ParagraphStyle(
            "CeldaTablaBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10.5,
            textColor=_COLOR_DARK,
        ),
        "celda_header": ParagraphStyle(
            "CeldaHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
        "firma": ParagraphStyle(
            "Firma",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            textColor=_COLOR_DARK,
        ),
        "pie": ParagraphStyle(
            "Pie",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=10,
            alignment=TA_RIGHT,
            textColor=_COLOR_MUTED,
        ),
    }


def _add_membrete(story: list, cfg: dict, styles: dict[str, ParagraphStyle]) -> None:
    estado = _safe(cfg.get("estado") or "Falcón")
    municipio = _safe(cfg.get("municipio") or "Municipio por configurar")
    parroquia = _safe(cfg.get("parroquia") or "Parroquia por configurar")
    consejo = _safe(cfg.get("nombre_consejo") or "Consejo Comunal")
    rif = _safe(cfg.get("rif") or "Por configurar")
    sector = _safe(cfg.get("sector") or "Sector por configurar")

    story.append(Paragraph("REPÚBLICA BOLIVARIANA DE VENEZUELA", styles["membrete"]))
    story.append(
        Paragraph(
            f"ESTADO {estado.upper()} · MUNICIPIO {municipio.upper()} · PARROQUIA {parroquia.upper()}",
            styles["membrete_sub"],
        )
    )
    story.append(Paragraph(consejo.upper(), styles["membrete"]))
    story.append(
        Paragraph(f"RIF: {rif} · Sector: {sector}", styles["membrete_sub"])
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(HRFlowable(width="100%", thickness=1.2, color=_COLOR_PRIMARY))
    story.append(Spacer(1, 0.35 * cm))


def _format_bombonas(bombonas: list[dict]) -> str:
    if not bombonas:
        return "Sin bombonas registradas"
    return ", ".join(f"{b['tipo_bombona']} ({b['cantidad']})" for b in bombonas)


def generar_constancia_residencia(
    habitante_id: int, motivo: str = ""
) -> tuple[bytes, str]:
    """Genera una Constancia de Residencia en PDF para un habitante."""
    hab = habitante_service.obtener_habitante(habitante_id)
    if not hab:
        raise ValueError("Habitante no encontrado.")

    cfg = catalogo_service.obtener_config_comunidad()
    styles = _build_styles()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=2.2 * cm,
        rightMargin=2.2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Constancia de Residencia - {hab['nombres']} {hab['apellidos']}",
    )

    hoy = date.today()
    mes_nombre = _MESES_ES[hoy.month]
    motivo_limpio = motivo.strip() or "fines legales y administrativos pertinentes"

    nombre_completo = f"{hab['nombres']} {hab['apellidos']}".strip()
    cedula_txt = (
        f"titular de la cédula de identidad N° <b>{_safe(hab['cedula_completa'])}</b>"
        if hab.get("cedula_completa")
        else "menor de edad sin cédula de identidad registrada"
    )
    tratamiento_genero = "la ciudadana" if hab.get("sexo") == "F" else "el ciudadano"

    consejo = _safe(cfg.get("nombre_consejo") or "Consejo Comunal")
    rif = _safe(cfg.get("rif") or "Por configurar")
    sector = _safe(cfg.get("sector") or "la comunidad")
    parroquia = _safe(cfg.get("parroquia") or "—")
    municipio = _safe(cfg.get("municipio") or "—")
    estado = _safe(cfg.get("estado") or "Falcón")

    calle = _safe(hab.get("calle_nombre") or "Sin calle")
    casa = _safe(hab.get("numero_casa") or "S/N")
    nucleo = _safe(hab.get("nombre_nucleo") or "—")

    story: list = []
    _add_membrete(story, cfg, styles)
    story.append(Paragraph("CONSTANCIA DE RESIDENCIA", styles["titulo"]))
    story.append(Spacer(1, 0.35 * cm))

    story.append(
        Paragraph(
            f"Quienes suscriben, voceros y voceras del <b>{consejo}</b>, "
            f"identificado con el RIF <b>{rif}</b>, ubicado en el sector <b>{sector}</b>, "
            f"parroquia <b>{parroquia}</b>, municipio <b>{municipio}</b>, estado <b>{estado}</b>, "
            f"hacen constar por medio de la presente que {tratamiento_genero} "
            f"<b>{_safe(nombre_completo).upper()}</b>, {cedula_txt}, de <b>{hab['edad']} años</b> "
            f"de edad, se encuentra debidamente registrado(a) en nuestro censo comunitario y "
            f"reside actualmente en esta jurisdicción, específicamente en la dirección: "
            f"<b>{calle}, Casa/Parcela N° {casa}</b> (Núcleo familiar: <b>{nucleo}</b>).",
            styles["cuerpo"],
        )
    )

    story.append(Spacer(1, 0.2 * cm))
    story.append(
        Paragraph(
            f"Constancia que se expide a solicitud de la parte interesada para "
            f"<b>{_safe(motivo_limpio)}</b>, en el sector {sector}, a los "
            f"<b>{hoy.day}</b> días del mes de <b>{mes_nombre}</b> del año <b>{hoy.year}</b>.",
            styles["cuerpo"],
        )
    )

    story.append(Spacer(1, 0.4 * cm))
    resumen_data = [
        [
            Paragraph("<b>Fecha de nacimiento:</b>", styles["celda"]),
            Paragraph(_safe(hab.get("fecha_nacimiento")), styles["celda"]),
            Paragraph("<b>Teléfono:</b>", styles["celda"]),
            Paragraph(_safe(hab.get("telefono") or "No registrado"), styles["celda"]),
        ],
        [
            Paragraph("<b>Parentesco / Rol:</b>", styles["celda"]),
            Paragraph(
                _safe(
                    f"{hab.get('parentesco', '')}{' (Jefe de Familia)' if hab.get('es_jefe_familia') else ''}"
                ),
                styles["celda"],
            ),
            Paragraph("<b>Ocupación:</b>", styles["celda"]),
            Paragraph(_safe(hab.get("ocupacion") or "No registrada"), styles["celda"]),
        ],
    ]
    resumen_table = Table(resumen_data, colWidths=[3.6 * cm, 5.0 * cm, 3.0 * cm, 5.5 * cm])
    resumen_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _COLOR_BG_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.6, _COLOR_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, _COLOR_BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(resumen_table)

    story.append(Spacer(1, 2.2 * cm))
    firmas = Table(
        [
            [
                Paragraph("_______________________________<br/><b>Vocero(a) Unidad Ejecutiva</b><br/>C.I.:", styles["firma"]),
                Paragraph("_______________________________<br/><b>Vocero(a) Contraloría Social</b><br/>C.I.:", styles["firma"]),
            ]
        ],
        colWidths=[8.5 * cm, 8.5 * cm],
    )
    firmas.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(firmas)

    story.append(Spacer(1, 1.4 * cm))
    story.append(Paragraph("<i>(Sello húmedo del Consejo Comunal)</i>", styles["firma"]))
    story.append(Spacer(1, 1.0 * cm))
    stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
    story.append(
        Paragraph(
            f"Generado por {APP_NAME} v{APP_VERSION} el {stamp}",
            styles["pie"],
        )
    )

    doc.build(story)
    identificador = _slug(hab.get("cedula_completa") or f"{hab['nombres']}_{hab['apellidos']}")
    filename = f"constancia_residencia_{identificador}.pdf"
    return buffer.getvalue(), filename


def generar_ficha_familiar(familia_id: int) -> tuple[bytes, str]:
    """Genera una Ficha Familiar Censal en PDF con vivienda, servicios e integrantes."""
    with db_session() as conn:
        fam_row = conn.execute(
            """
            SELECT id, vivienda_id, nombre_nucleo, observaciones, activa
            FROM familias
            WHERE id = ?
            """,
            (familia_id,),
        ).fetchone()

    if not fam_row:
        raise ValueError("Núcleo familiar no encontrado.")

    familia = dict(fam_row)
    vivienda = vivienda_service.obtener_vivienda(familia["vivienda_id"])
    if not vivienda:
        raise ValueError("La vivienda asociada al núcleo no fue encontrada.")

    integrantes = habitante_service.listar_habitantes(familia_id=familia_id)
    cfg = catalogo_service.obtener_config_comunidad()
    styles = _build_styles()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=1.75 * cm,
        rightMargin=1.75 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"Ficha Familiar - {familia['nombre_nucleo']}",
    )

    story: list = []
    _add_membrete(story, cfg, styles)
    story.append(
        Paragraph(
            f"FICHA FAMILIAR CENSAL — {_safe(familia['nombre_nucleo']).upper()}",
            styles["titulo"],
        )
    )

    # Sección 1: Vivienda y servicios
    story.append(Paragraph("1. Ubicación y Servicios de la Vivienda", styles["subtitulo"]))

    corp_txt = (
        f"Contrato: {'Sí' if vivienda['corpoelec_contrato'] else 'No'} | "
        f"Medidor: {'Sí' if vivienda['corpoelec_medidor'] else 'No'}"
    )
    hidro_txt = (
        f"Contrato: {'Sí' if vivienda['hidrofalcon_contrato'] else 'No'} | "
        f"Medidor: {'Sí' if vivienda['hidrofalcon_medidor'] else 'No'}"
    )
    agua_txt = f"{vivienda['agua_cantidad_tanques']} tanque(s) · {vivienda['agua_litros_total']} litros"
    gas_txt = _format_bombonas(vivienda.get("bombonas", []))

    viv_rows = [
        [
            Paragraph("<b>Calle / Sector:</b>", styles["celda"]),
            Paragraph(_safe(vivienda.get("calle_nombre")), styles["celda"]),
            Paragraph("<b>Casa / Parcela N°:</b>", styles["celda"]),
            Paragraph(
                f"{_safe(vivienda.get('numero_casa'))} ({_safe(vivienda.get('estado_inmueble'))})",
                styles["celda"],
            ),
        ],
        [
            Paragraph("<b>Documentos:</b>", styles["celda"]),
            Paragraph(_safe(vivienda.get("documentos_casa") or "No especificado"), styles["celda"]),
            Paragraph("<b>Almacenamiento agua:</b>", styles["celda"]),
            Paragraph(_safe(agua_txt), styles["celda"]),
        ],
        [
            Paragraph("<b>Corpoelec:</b>", styles["celda"]),
            Paragraph(_safe(corp_txt), styles["celda"]),
            Paragraph("<b>Hidrofalcón:</b>", styles["celda"]),
            Paragraph(_safe(hidro_txt), styles["celda"]),
        ],
        [
            Paragraph("<b>Bombonas de gas:</b>", styles["celda"]),
            Paragraph(_safe(gas_txt), styles["celda"]),
            Paragraph("<b>Obs. vivienda:</b>", styles["celda"]),
            Paragraph(_safe(vivienda.get("observaciones") or "Ninguna"), styles["celda"]),
        ],
    ]
    viv_table = Table(viv_rows, colWidths=[3.2 * cm, 5.8 * cm, 3.4 * cm, 5.6 * cm])
    viv_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("BACKGROUND", (0, 0), (0, -1), _COLOR_BG_SOFT),
                ("BACKGROUND", (2, 0), (2, -1), _COLOR_BG_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.6, _COLOR_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, _COLOR_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(viv_table)
    story.append(Spacer(1, 0.35 * cm))

    # Sección 2: Integrantes
    story.append(
        Paragraph(
            f"2. Integrantes del Núcleo Familiar ({len(integrantes)} registrado(s))",
            styles["subtitulo"],
        )
    )

    table_data = [
        [
            Paragraph("N°", styles["celda_header"]),
            Paragraph("Nombre y Apellido", styles["celda_header"]),
            Paragraph("Cédula", styles["celda_header"]),
            Paragraph("Edad / Sexo", styles["celda_header"]),
            Paragraph("Parentesco", styles["celda_header"]),
            Paragraph("Salud y T(x)", styles["celda_header"]),
            Paragraph("Misiones / C.V.", styles["celda_header"]),
        ]
    ]

    if integrantes:
        for idx, h in enumerate(integrantes, start=1):
            rol_extra = " <b>[JEFE]</b>" if h.get("es_jefe_familia") else ""
            nombre_cell = f"{_safe(h['nombres'])} {_safe(h['apellidos'])}{rol_extra}"
            if h.get("telefono"):
                nombre_cell += f"<br/><font color='#475569'>Tel: {_safe(h['telefono'])}</font>"

            salud_list = h.get("salud") or []
            if salud_list:
                salud_lines = []
                for s in salud_list:
                    prio = " [PRIO]" if s.get("es_prioritario") else ""
                    tx = f" — T(x): {_safe(s['tratamiento'])}" if s.get("tratamiento") else ""
                    salud_lines.append(f"• {_safe(s['condicion'])}{prio}{tx}")
                salud_cell = "<br/>".join(salud_lines)
            else:
                salud_cell = "Sano"

            misiones_txt = ", ".join(_safe(m["nombre"]) for m in (h.get("misiones") or []))
            cv_txt = _safe(h.get("centro_votacion_nombre") or "")
            extras = []
            if misiones_txt:
                extras.append(f"<b>Mis:</b> {misiones_txt}")
            if cv_txt:
                obs_el = f" ({_safe(h['observacion_electoral'])})" if h.get("observacion_electoral") else ""
                extras.append(f"<b>C.V.:</b> {cv_txt}{obs_el}")
            extras_cell = "<br/>".join(extras) if extras else "—"

            table_data.append(
                [
                    Paragraph(str(idx), styles["celda"]),
                    Paragraph(nombre_cell, styles["celda"]),
                    Paragraph(_safe(h.get("cedula_completa") or "Sin C.I."), styles["celda"]),
                    Paragraph(f"{h['edad']} a. / {_safe(h['sexo'])}", styles["celda"]),
                    Paragraph(_safe(h.get("parentesco")), styles["celda"]),
                    Paragraph(salud_cell, styles["celda"]),
                    Paragraph(extras_cell, styles["celda"]),
                ]
            )
    else:
        table_data.append(
            [
                Paragraph("—", styles["celda"]),
                Paragraph("Este núcleo no tiene integrantes activos registrados.", styles["celda"]),
                "", "", "", "", "",
            ]
        )

    members_table = Table(
        table_data,
        colWidths=[0.8 * cm, 3.7 * cm, 2.3 * cm, 1.5 * cm, 2.3 * cm, 4.0 * cm, 3.4 * cm],
        repeatRows=1,
    )
    members_style = [
        ("BACKGROUND", (0, 0), (-1, 0), _COLOR_PRIMARY),
        ("BOX", (0, 0), (-1, -1), 0.6, _COLOR_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, _COLOR_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if not integrantes:
        members_style.append(("SPAN", (1, 1), (-1, 1)))
    else:
        for row_idx in range(1, len(table_data)):
            if row_idx % 2 == 0:
                members_style.append(("BACKGROUND", (0, row_idx), (-1, row_idx), colors.HexColor("#f8fafc")))

    members_table.setStyle(TableStyle(members_style))
    story.append(members_table)

    # Sección 3: Resumen del núcleo
    prioritarios = sum(1 for h in integrantes if h.get("es_prioritario"))
    menores = sum(1 for h in integrantes if h.get("edad", 0) < 18)
    mayores_60 = sum(1 for h in integrantes if h.get("edad", 0) >= 60)

    story.append(Spacer(1, 0.35 * cm))
    story.append(Paragraph("3. Resumen y Observaciones del Núcleo", styles["subtitulo"]))
    story.append(
        Paragraph(
            f"<b>Total integrantes:</b> {len(integrantes)} &nbsp;·&nbsp; "
            f"<b>Menores de 18:</b> {menores} &nbsp;·&nbsp; "
            f"<b>Adultos 60+:</b> {mayores_60} &nbsp;·&nbsp; "
            f"<b>Casos prioritarios:</b> {prioritarios}",
            styles["celda"],
        )
    )
    if familia.get("observaciones"):
        story.append(Spacer(1, 0.15 * cm))
        story.append(
            Paragraph(
                f"<b>Observaciones del núcleo:</b> {_safe(familia['observaciones'])}",
                styles["celda"],
            )
        )

    story.append(Spacer(1, 1.3 * cm))
    firmas = Table(
        [
            [
                Paragraph("_______________________________<br/><b>Jefe de Familia / Declarante</b>", styles["firma"]),
                Paragraph("_______________________________<br/><b>Vocero(a) Censal Responsable</b>", styles["firma"]),
            ]
        ],
        colWidths=[9.0 * cm, 9.0 * cm],
    )
    story.append(firmas)
    story.append(Spacer(1, 0.6 * cm))
    stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
    story.append(
        Paragraph(
            f"Generado por {APP_NAME} v{APP_VERSION} el {stamp}",
            styles["pie"],
        )
    )

    doc.build(story)
    filename = f"ficha_familiar_{_slug(familia['nombre_nucleo'])}.pdf"
    return buffer.getvalue(), filename