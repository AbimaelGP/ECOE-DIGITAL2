# utils/pdf_caso.py
"""
Genera un PDF con la información completa de un caso clínico.

Estructura (en este orden):
  1. Datos técnicos del caso (una hoja) + leyenda "Documento generado el ..."
  2. Datos del paciente (encabezado "Clave - Circuito") + indicaciones del caso
  3. Estudios del caso: uno por hoja (nombre del estudio y su tabla o imagen)
  4. Libreto (solo Paciente Estandarizado) y preguntas de evaluación
  5. Rúbrica de evaluación (versión resumida) + hoja de Observaciones Generales

Tipografía: Arial si está instalada en el sistema; si no, Helvetica
(equivalente métrico). Todo el texto a 12 pt (pie de página a 8 pt).

Footer institucional en todas las páginas.
"""
import io
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_JUSTIFY, TA_RIGHT, TA_CENTER
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
    PageBreak, Image, Table, TableStyle, KeepTogether
)

MORADO = colors.HexColor("#70257E")
MORADO_OSCURO = colors.HexColor("#5B1E66")
GRIS_TEXTO = colors.HexColor("#303442")
GRIS_SUAVE = colors.HexColor("#626779")

# ==================== TIPOGRAFÍA (Arial → Helvetica) ====================

_DIR_FUENTES_PROYECTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts")

# (normal, negrita, cursiva, negrita-cursiva) en las rutas habituales de cada SO.
_RUTAS_ARIAL = [
    (_DIR_FUENTES_PROYECTO, ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
    ("C:/Windows/Fonts", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
    ("/System/Library/Fonts/Supplemental", ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf")),
    ("/Library/Fonts", ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf")),
    ("/usr/share/fonts/truetype/msttcorefonts", ("Arial.ttf", "Arial_Bold.ttf", "Arial_Italic.ttf", "Arial_Bold_Italic.ttf")),
    ("/usr/share/fonts/truetype/msttcorefonts", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
]


def _registrar_fuentes():
    """Registra Arial (las 4 variantes) si existe; si no, usa Helvetica,
    que viene incluida en ReportLab y tiene las mismas métricas que Arial."""
    for carpeta, archivos in _RUTAS_ARIAL:
        rutas = [os.path.join(carpeta, a) for a in archivos]
        if all(os.path.isfile(r) for r in rutas):
            try:
                nombres = ("Arial", "Arial-Bold", "Arial-Italic", "Arial-BoldItalic")
                for nombre, ruta in zip(nombres, rutas):
                    if nombre not in pdfmetrics.getRegisteredFontNames():
                        pdfmetrics.registerFont(TTFont(nombre, ruta))
                # Para que <b> e <i> dentro de los Paragraph usen Arial
                addMapping("Arial", 0, 0, "Arial")
                addMapping("Arial", 1, 0, "Arial-Bold")
                addMapping("Arial", 0, 1, "Arial-Italic")
                addMapping("Arial", 1, 1, "Arial-BoldItalic")
                return nombres
            except Exception as e:
                print(f"⚠️ No se pudo registrar Arial ({carpeta}): {e}")
    return ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique")


FUENTE, FUENTE_BOLD, FUENTE_ITALIC, FUENTE_BOLD_ITALIC = _registrar_fuentes()

# Tamaño único: todo el documento en Arial 12 (el pie de página va a 8 pt)
TAM_TEXTO = 12
LEADING = 14
TAM_CUERPO = TAM_TABLA = TAM_TEXTO

FOOTER_TEXTO = (
    "©2026. Desarrollada por Natalia Acevedo, Maribel Aguilar, Carla Alvarado, "
    "Paulina González, Dr. Abimael Guzmán Pando & Dra. Haydeé Parra Acosta.<br/>"
    "Laboratorio de Investigación en Inteligencia Artificial y Computación Médica "
    "(LIIACOM), Facultad de Medicina y Ciencias Biomédicas, UACH."
)


# ==================== ESTILOS ====================

def _estilos():
    s = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle(
            "titulo", parent=s["Title"], fontName=FUENTE_BOLD,
            fontSize=TAM_TEXTO, leading=LEADING, textColor=MORADO, spaceAfter=8, alignment=0
        ),
        "subtitulo": ParagraphStyle(
            "subtitulo", parent=s["Heading2"], fontName=FUENTE_BOLD,
            fontSize=TAM_TEXTO, leading=LEADING, textColor=GRIS_TEXTO, spaceBefore=10, spaceAfter=6
        ),
        "seccion": ParagraphStyle(
            "seccion", parent=s["Heading2"], fontName=FUENTE_BOLD,
            fontSize=TAM_TEXTO, leading=LEADING, textColor=MORADO, spaceBefore=14, spaceAfter=8,
            keepWithNext=1,
        ),
        "label": ParagraphStyle(
            "label", parent=s["BodyText"], fontName=FUENTE_BOLD,
            fontSize=TAM_TEXTO, leading=LEADING, textColor=GRIS_TEXTO, spaceAfter=2,
            keepWithNext=1,
        ),
        "cuerpo": ParagraphStyle(
            "cuerpo", parent=s["BodyText"], fontName=FUENTE,
            fontSize=TAM_TEXTO, textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=8,
            alignment=TA_JUSTIFY,
        ),
        "cuerpo_grande": ParagraphStyle(
            "cuerpo_grande", parent=s["BodyText"], fontName=FUENTE,
            fontSize=TAM_TEXTO, textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=8,
            alignment=TA_JUSTIFY,
        ),
        "caption": ParagraphStyle(
            "caption", parent=s["BodyText"], fontName=FUENTE_ITALIC,
            fontSize=TAM_TEXTO, leading=LEADING, textColor=GRIS_SUAVE, spaceAfter=4
        ),
    }


# ==================== HELPERS ====================

def _formatear_fecha(fecha_raw):
    """Convierte la fecha de Supabase a formato legible en hora de México."""
    if not fecha_raw:
        return "—"
    try:
        from datetime import datetime as _dt
        fecha_str = str(fecha_raw)
        if not fecha_str.endswith("Z") and "+" not in fecha_str:
            if "T" in fecha_str:
                fecha_str = fecha_str.split(".")[0] + "+00:00"
            else:
                fecha_str = fecha_str.replace(" ", "T") + "+00:00"
        fecha_utc = _dt.fromisoformat(fecha_str)
        fecha_local = fecha_utc.astimezone(ZoneInfo("America/Mexico_City"))
        return fecha_local.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(fecha_raw)[:16]


def _descargar_imagen(url):
    """Descarga una imagen y retorna un BytesIO. None si falla."""
    if not url:
        return None
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return io.BytesIO(r.content)
    except Exception as e:
        print(f"⚠️ No se pudo descargar imagen {url}: {e}")
        return None


def _crear_imagen(url, max_width=4 * cm, max_height=5 * cm):
    """Crea un flowable Image escalado a partir de una URL."""
    buf = _descargar_imagen(url)
    if not buf:
        return None
    try:
        from PIL import Image as PILImage
        img = PILImage.open(buf)
        w, h = img.size
        buf.seek(0)
        ratio = min(max_width / w, max_height / h)
        return Image(buf, width=w * ratio, height=h * ratio)
    except Exception as e:
        print(f"⚠️ Error procesando imagen: {e}")
        return None


def _obtener_circuitos_del_caso(clave_caso):
    """Nombres de los circuitos (tabla `circuitos`, columnas caso_1..caso_6)
    que incluyen este caso. [] si no está en ninguno; None si no se pudo consultar."""
    try:
        from utils.supabase_client import supabase
        if not supabase or not clave_caso:
            return None
        columnas = "nombre, " + ", ".join(f"caso_{i}" for i in range(1, 7))
        filas = supabase.table("circuitos").select(columnas).execute().data or []
        return [
            f.get("nombre") or "(sin nombre)" for f in filas
            if any((f.get(f"caso_{i}") or "").strip() == clave_caso for i in range(1, 7))
        ]
    except Exception as e:
        print(f"⚠️ No se pudo consultar el circuito del caso {clave_caso}: {e}")
        return None


def _nombre_responsable(identificador):
    """Nombre completo del médico responsable (perfiles_medicos); si no se
    encuentra, el identificador tal cual."""
    if not identificador:
        return "—"
    try:
        from utils.supabase_client import supabase
        if supabase:
            r = supabase.table("perfiles_medicos").select("nombre_completo") \
                .eq("identificador", identificador).execute().data
            if r and r[0].get("nombre_completo"):
                return r[0]["nombre_completo"]
    except Exception as e:
        print(f"⚠️ No se pudo obtener el nombre del responsable {identificador}: {e}")
    return identificador


def _seccion(titulo, estilos):
    """Retorna un Paragraph de sección con línea morada."""
    return Paragraph(
        f'<font color="#70257E"><b>|</b></font> <b>{titulo}</b>',
        estilos["seccion"]
    )


def _campo(label, valor, estilos):
    """Retorna [label + valor] como Paragraphs separados."""
    valor = valor if valor not in (None, "", "None") else "—"
    return [
        Paragraph(label, estilos["label"]),
        Paragraph(str(valor).replace("\n", "<br/>"), estilos["cuerpo"]),
    ]


def _texto_pdf(texto):
    """Escapa &, <, > (rompen el parser de Paragraph) y convierte saltos de línea."""
    from xml.sax.saxutils import escape
    return escape(str(texto or "").strip()).replace("\n", "<br/>")


def _parrafos_pdf(texto, estilo):
    """Un Paragraph por línea del texto: así un bloque largo fluye a la
    siguiente hoja en lugar de saltar completo y dejar la hoja medio vacía.
    Solo la última línea conserva el espacio inferior del estilo."""
    lineas = str(texto or "").strip().split("\n") or [""]
    pegado = ParagraphStyle(estilo.name + "_linea", parent=estilo, spaceBefore=0, spaceAfter=0)
    final = ParagraphStyle(estilo.name + "_final", parent=estilo, spaceBefore=0)
    return [Paragraph(_texto_pdf(l) or "&nbsp;", final if i == len(lineas) - 1 else pegado)
            for i, l in enumerate(lineas)]


def _lineas_para_escribir(ancho, renglones=16, alto_renglon=0.65 * cm):
    """Renglones para escribir a mano (solo líneas, sin recuadro).
    Ajustado para que ocupe aprox. 1/4 de hoja."""
    t = Table([[""]] * renglones, colWidths=[ancho], rowHeights=[alto_renglon] * renglones)
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#9CA3AF")),
    ]))
    return t


def _seccion_rubricas(info_caso, estilos, ancho):
    """
    Sección final (inicia en página nueva) con la tabla de cada rúbrica:
    criterio + 5 niveles de desempeño. Usa la RÚBRICA RESUMIDA
    (utils/evaluador/rubrica_general_resumida.docx) para que quepan al menos
    3 competencias por hoja; si falta alguna, usa la descripción completa.
    Al final, una hoja de "Observaciones Generales" con renglones.
    """
    rubrica = info_caso.get("rubrica_competencias", []) or []
    if not rubrica:
        return []

    # Import local: evaluacion_dual importa streamlit/supabase
    from utils.evaluacion_dual import competencias_de_caso, NIVELES
    criterios = competencias_de_caso(rubrica, resumida=True)
    if not criterios:
        return []

    # Tamaños compactos para que quepan varias rúbricas por página
    th = ParagraphStyle("rub_th", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                        textColor=colors.white, leading=LEADING, alignment=1)
    th_rango = ParagraphStyle("rub_rango", fontName=FUENTE, fontSize=TAM_TEXTO,
                              textColor=colors.white, leading=LEADING, alignment=1)
    td = ParagraphStyle("rub_td", fontName=FUENTE, fontSize=TAM_TEXTO,
                        textColor=GRIS_TEXTO, leading=LEADING - 0.5)
    estilo_dom = ParagraphStyle("rub_dom", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                textColor=MORADO, leading=LEADING, spaceAfter=1)
    estilo_crit = ParagraphStyle("rub_crit", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                 textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=4,
                                 alignment=TA_JUSTIFY)
    estilo_puntaje = ParagraphStyle("rub_puntaje", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                    textColor=GRIS_TEXTO, leading=LEADING, spaceBefore=3)
    estilo_obs = ParagraphStyle("rub_obs", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                textColor=GRIS_TEXTO, leading=LEADING, spaceBefore=6, spaceAfter=4)

    # "Evaluador" en la esquina superior derecha de la primera hoja de rúbricas
    estilo_evaluador = ParagraphStyle("rub_evaluador", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                      textColor=colors.black, leading=LEADING, alignment=TA_RIGHT)
    # (en el mismo renglón que el título para no restar espacio a las rúbricas)
    encabezado = Table(
        [[_seccion("Rúbricas de evaluación", estilos),
          Paragraph("Evaluador: _________________________", estilo_evaluador)]],
        colWidths=[ancho * 0.45, ancho * 0.55]
    )
    encabezado.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    flows = [PageBreak(), encabezado, Paragraph(
        "Rúbrica General (5 niveles, escala 1–10) aplicada a cada competencia del caso.",
        estilos["caption"]
    ), Spacer(1, 0.2 * cm)]

    ancho_col = ancho / len(NIVELES)
    
    # Recorremos todas las competencias
    for n, c in enumerate(criterios, 1):
        descriptores = list(c.get("niveles") or [])
        descriptores += [""] * (len(NIVELES) - len(descriptores))

        fila_titulos = [[Paragraph(nombre, th), Paragraph(f"{lo}–{hi}", th_rango)]
                        for nombre, lo, hi in NIVELES]
        fila_desc = [Paragraph(_texto_pdf(d), td) for d in descriptores[:len(NIVELES)]]

        tabla = Table([fila_titulos, fila_desc], colWidths=[ancho_col] * len(NIVELES))
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), MORADO),
            ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
            ("VALIGN", (0, 1), (-1, 1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))

        bloque = [
            Paragraph(
                f'{n}. {_texto_pdf(c.get("dominio"))} '
                f'<font color="#626779">· {_texto_pdf(c.get("categoria"))}</font>',
                estilo_dom
            ),
            Paragraph(_texto_pdf(c.get("texto")), estilo_crit),
            tabla,
            Paragraph("Puntaje: ______", estilo_puntaje),
            Spacer(1, 0.3 * cm),
        ]
        
        # Agregamos la competencia (sin las observaciones dentro del KeepTogether)
        flows.append(KeepTogether(bloque))
        
        # Si es la última competencia, agregamos las observaciones justo después
        if n == len(criterios):
            flows.append(Spacer(1, 0.2 * cm))
            flows.append(Paragraph("Observaciones Generales", estilo_obs))
            flows.append(_lineas_para_escribir(ancho, renglones=5, alto_renglon=0.65 * cm))

    return flows


# ==================== FOOTER ====================

def _dibujar_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FUENTE, 8)
    canvas.setFillColor(GRIS_SUAVE)

    y = 1.2 * cm
    from reportlab.platypus import Paragraph as _P
    from reportlab.lib.styles import ParagraphStyle as _PS
    estilo_footer = _PS("footer", fontName=FUENTE, fontSize=8,
                        textColor=GRIS_SUAVE, alignment=1, leading=10)
    p = _P(FOOTER_TEXTO, estilo_footer)
    w, h = p.wrapOn(canvas, doc.pagesize[0] - 2 * cm, 3 * cm)
    p.drawOn(canvas, 1 * cm, y)

    # Línea superior del footer
    canvas.setStrokeColor(MORADO)
    canvas.setLineWidth(0.5)
    canvas.line(1 * cm, y + h + 0.3 * cm,
                doc.pagesize[0] - 1 * cm, y + h + 0.3 * cm)
    canvas.restoreState()


# ==================== CONSTRUCCIÓN DEL PDF ====================

def generar_pdf_caso(clave_caso, info_caso):
    """
    Genera el PDF del caso y retorna un BytesIO.
    `info_caso` es lo que devuelve `cargar_info_caso(clave_caso)`.
    """
    if not info_caso:
        raise ValueError("info_caso es requerido")

    estilos = _estilos()
    buffer = io.BytesIO()

    doc = BaseDocTemplate(
        buffer, pagesize=LETTER,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=3.5 * cm,
        title=f"Caso Clínico {clave_caso}",
        author="LIIACOM - UACH",
    )
    frame = Frame(
        doc.leftMargin, doc.bottomMargin,
        doc.width, doc.height, id="normal"
    )
    doc.addPageTemplates([
        PageTemplate(id="portada", frames=[frame], onPage=_dibujar_footer),
    ])

    story = []

    # ============================================================
    # 1) DATOS TÉCNICOS DEL CASO (una hoja)
    # ============================================================
    nombre_caso = info_caso.get("nombre_caso") or "(Sin nombre de caso)"
    especialidad = info_caso.get("especialidad") or "No especificada"
    tipo_caso = info_caso.get("tipo_caso") or "—"
    responsable = _nombre_responsable(info_caso.get("responsable"))
    fecha_formateada = _formatear_fecha(info_caso.get("fecha_actualizacion", ""))
    circuitos_caso = _obtener_circuitos_del_caso(clave_caso)
    if circuitos_caso is None:
        circuito_texto = "No disponible"
    elif circuitos_caso:
        circuito_texto = ", ".join(circuitos_caso)
    else:
        circuito_texto = "Sin circuito asignado"

    story.append(Paragraph("Caso Clínico", estilos["caption"]))
    story.append(Paragraph(_texto_pdf(nombre_caso), estilos["titulo"]))
    story.append(_seccion("Datos técnicos del caso", estilos))

    meta_label_style = ParagraphStyle(
        "meta_label", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
        textColor=colors.white, leading=LEADING
    )
    meta_valor_style = ParagraphStyle(
        "meta_valor", fontName=FUENTE, fontSize=TAM_TEXTO,
        textColor=GRIS_TEXTO, leading=LEADING
    )
    filas_meta = [
        ("Nombre del caso", nombre_caso),
        ("Clave", clave_caso),
        ("Especialidad", especialidad),
        ("Última actualización", fecha_formateada),
        ("Tipo de caso", tipo_caso),
        ("Responsable", responsable),
        ("Circuito", circuito_texto),
    ]
    tabla_meta = Table(
        [[Paragraph(_texto_pdf(etq).upper(), meta_label_style), Paragraph(_texto_pdf(val), meta_valor_style)]
         for etq, val in filas_meta],
        colWidths=[doc.width * 0.32, doc.width * 0.68],
    )
    tabla_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), MORADO),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#F8F4F9")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
    ]))
    story.append(tabla_meta)

    # Leyenda de generación (antes iba al final del documento)
    story.append(Spacer(1, 0.6 * cm))
    story.append(Paragraph(
        f'Documento generado el '
        f'{datetime.now(ZoneInfo("America/Mexico_City")).strftime("%d/%m/%Y %H:%M")} '
        f'— Clave del caso: {_texto_pdf(clave_caso)}',
        estilos["caption"]
    ))

    # ============================================================
    # 2) DATOS DEL PACIENTE (hoja nueva)
    # ============================================================
    story.append(PageBreak())
    # Encabezado: Clave del caso - Circuito asignado
    story.append(Paragraph(
        f"{_texto_pdf(clave_caso)} - {_texto_pdf(circuito_texto)}",
        ParagraphStyle("enc_paciente", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
                       textColor=colors.HexColor("#6B7280"), spaceAfter=6, alignment=TA_RIGHT)
    ))
    story.append(_seccion("Datos del paciente", estilos))

    # Subtítulos de los datos del paciente en negro (más contraste que el texto gris)
    label_paciente = ParagraphStyle("label_paciente", parent=estilos["label"], textColor=colors.black)
    edad = info_caso.get("edad", "—")
    edad_txt = f"{edad} años" if str(edad).isdigit() else (edad or "—")
    # Nombre, Edad y Sexo en una sola línea
    linea_id = Paragraph(
        f'<font color="#000000"><b>Nombre:</b></font> {_texto_pdf(info_caso.get("nombre") or "—")} &nbsp;&nbsp;|&nbsp;&nbsp; '
        f'<font color="#000000"><b>Edad:</b></font> {_texto_pdf(edad_txt)} &nbsp;&nbsp;|&nbsp;&nbsp; '
        f'<font color="#000000"><b>Sexo:</b></font> {_texto_pdf(info_caso.get("sexo") or "—")}',
        ParagraphStyle("linea_id", parent=estilos["cuerpo"], spaceAfter=6, alignment=0)
    )
    motivo = [Paragraph("Motivo de consulta", label_paciente),
              Paragraph(_texto_pdf(info_caso.get("motivo_consulta") or "—"), estilos["cuerpo"])]

    sprite_flow = _crear_imagen(info_caso.get("sprite_url"), 2.4 * cm, 2.8 * cm)
    if sprite_flow:
        ancho_sprite = 2.9 * cm
        tabla_paciente = Table([[sprite_flow, [linea_id] + motivo]],
                               colWidths=[ancho_sprite, doc.width - ancho_sprite])
        tabla_paciente.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
        ]))
        story.append(tabla_paciente)
    else:
        story.extend([linea_id] + motivo)

    for etiqueta, campo in (("Descripción", "descripcion"), ("Antecedentes", "antecedentes"),
                            ("Medicamentos actuales", "medicamentos_actuales")):
        story.append(Spacer(1, 0.15 * cm))
        story.append(Paragraph(etiqueta, label_paciente))
        story.extend(_parrafos_pdf(info_caso.get(campo) or "—", estilos["cuerpo"]))

    # ===== INSTRUCCIONES AL ESTUDIANTE (misma hoja del paciente) =====
    instrucciones = info_caso.get("instrucciones", {}) or {}
    instrucciones_caso = instrucciones.get("instrucciones_caso", "").strip()
    if instrucciones_caso:
        story.append(Spacer(1, 0.6 * cm))
        story.append(_seccion("Indicaciones del caso", estilos))
        story.extend(_parrafos_pdf(instrucciones_caso, estilos["cuerpo_grande"]))

    # ============================================================
    # 4) ESTUDIOS (ANEXOS): valores + imágenes
    # ============================================================
    valores_estudios = info_caso.get("valores_estudios", {}) or {}

    # Separar estudios por tipo
    estudios_valores = {
        nombre: datos for nombre, datos in valores_estudios.items()
        if isinstance(datos, dict) and datos.get("tipo") == "parametros"
    }
    estudios_imagen = {
        nombre: datos for nombre, datos in valores_estudios.items()
        if isinstance(datos, dict) and datos.get("imagen_url")
    }

    if estudios_valores or estudios_imagen:
        # Un estudio por hoja: nombre del estudio y debajo su tabla o imagen
        estilo_titulo_estudio = ParagraphStyle(
            "titulo_estudio", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=MORADO, spaceAfter=8,
        )
        th_style = ParagraphStyle(
            "th_val_gris", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
            textColor=colors.white, leading=LEADING
        )
        td_style = ParagraphStyle(
            "td_val_gris", fontName=FUENTE, fontSize=TAM_TEXTO,
            textColor=GRIS_TEXTO, leading=LEADING
        )
        GRIS_ENCABEZADO = colors.HexColor("#4B5563")  # Gris pizarra oscuro
        GRIS_FILA = colors.HexColor("#F3F4F6")        # Gris muy claro
        GRIS_BORDE = colors.HexColor("#D1D5DB")       # Gris medio para bordes

        # ===== Estudios de laboratorio (tabla) =====
        for nombre_estudio, datos in estudios_valores.items():
            parametros = datos.get("parametros", {}) or {}
            if not parametros:
                continue
            tabla_data = [[
                Paragraph("Parámetro", th_style),
                Paragraph("Resultado", th_style),
                Paragraph("Unidad", th_style),
            ]]
            for param_nombre, param_data in parametros.items():
                if isinstance(param_data, dict):
                    valor = param_data.get("valor", "—")
                    unidad = param_data.get("unidad", "") or "—"
                else:
                    valor, unidad = param_data, "—"
                tabla_data.append([
                    Paragraph(_texto_pdf(param_nombre), td_style),
                    Paragraph(_texto_pdf(valor), td_style),
                    Paragraph(_texto_pdf(unidad), td_style),
                ])
            tabla_params = Table(
                tabla_data,
                colWidths=[doc.width * 0.50, doc.width * 0.25, doc.width * 0.25],
                repeatRows=1,
            )
            tabla_params.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), GRIS_ENCABEZADO),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, GRIS_BORDE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS_FILA]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(PageBreak())
            story.append(Paragraph(_texto_pdf(nombre_estudio), estilo_titulo_estudio))
            story.append(tabla_params)

        # ===== Estudios de imagen =====
        for nombre_estudio, datos in estudios_imagen.items():
            img_flow = _crear_imagen(datos.get("imagen_url"), doc.width, doc.height - 2 * cm)
            story.append(PageBreak())
            story.append(Paragraph(_texto_pdf(nombre_estudio), estilo_titulo_estudio))
            story.append(img_flow or Paragraph("(No se pudo cargar la imagen)", estilos["caption"]))

    # ============================================================
    # 5) LIBRETO / GUIÓN DEL PACIENTE (página independiente)
    # ============================================================
    guion_paciente = instrucciones.get("guion_paciente", "").strip()
    es_estandarizado = str(info_caso.get("tipo_caso", "")).strip().lower() == "paciente estandarizado"
    libreto = [
        f for f in (instrucciones.get("libreto") or [])
        if isinstance(f, dict) and (str(f.get("medico") or "").strip() or str(f.get("paciente") or "").strip())
    ]
    
    if (guion_paciente or libreto) and es_estandarizado:
        story.append(PageBreak())
        
        # 1. Encabezado: Clave - Circuito
        story.append(Paragraph(
            f"{_texto_pdf(clave_caso)} - {_texto_pdf(circuito_texto)}",
            ParagraphStyle("enc_libreto", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
                           textColor=colors.HexColor("#6B7280"), spaceAfter=6, alignment=TA_RIGHT)
        ))
        
        estilo_centro = ParagraphStyle(
            "libreto_titulo", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=GRIS_TEXTO, alignment=1, spaceAfter=2
        )
        story.append(Paragraph("LIBRETO PARA EL PACIENTE", estilo_centro))
        story.append(Paragraph(_texto_pdf(str(info_caso.get("especialidad", "")).upper()), estilo_centro))

        # 2. Datos del paciente (sin el nombre del caso)
        edad_txt = info_caso.get("edad", "—")
        if str(edad_txt).isdigit():
            edad_txt = f"{edad_txt} años"
        estilo_info = ParagraphStyle(
            "libreto_info", fontName=FUENTE, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=GRIS_SUAVE, alignment=1
        )
        story.append(Spacer(1, 0.1 * cm))
        story.append(Paragraph(
            f'Paciente: <b>{_texto_pdf(info_caso.get("nombre") or "—")}</b> &nbsp;|&nbsp; '
            f'Edad: <b>{_texto_pdf(edad_txt)}</b> &nbsp;|&nbsp; '
            f'Sexo: <b>{_texto_pdf(info_caso.get("sexo") or "—")}</b>', estilo_info
        ))
        story.append(Spacer(1, 0.35 * cm))

        # 3. Indicaciones generales (Guión del paciente), completas
        # 👇 Usamos _parrafos_pdf para que el texto largo se divida y NO se corte
        texto_indicaciones = guion_paciente
        if texto_indicaciones:
            # _parrafos_pdf convierte el texto en varios párrafos para que fluyan a la siguiente hoja
            story.extend(_parrafos_pdf(texto_indicaciones, estilos["cuerpo_grande"]))
            story.append(Spacer(1, 0.3 * cm))

        # 4. Tabla del libreto (Médico / Paciente)
        if libreto:
            columna = str(instrucciones.get("libreto_columna") or "").strip() or "Paciente"
            th_lib = ParagraphStyle("lib_th", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                    leading=LEADING, textColor=GRIS_TEXTO, alignment=1)
            td_lib = ParagraphStyle("lib_td", fontName=FUENTE, fontSize=TAM_TEXTO,
                                    leading=LEADING, textColor=GRIS_TEXTO)
            filas = [[Paragraph("Médico", th_lib), Paragraph(_texto_pdf(columna), th_lib)]]
            for f in libreto:
                filas.append([
                    Paragraph(_texto_pdf(f.get("medico")), td_lib),
                    Paragraph(_texto_pdf(f.get("paciente")), td_lib),
                ])
            
            tabla_libreto = Table(filas, colWidths=[doc.width / 2] * 2, repeatRows=1)
            tabla_libreto.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
                ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
                ("VALIGN", (0, 1), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            
            # El KeepTogether en la tabla evitará que se parta a la mitad entre dos páginas
            story.append(KeepTogether([tabla_libreto]))

    # ============================================================
    # 5b) PREGUNTAS DE EVALUACIÓN (SIEMPRE EN PÁGINA NUEVA)
    # ============================================================
    solucion = info_caso.get("solucion", {}) or {}
    preguntas = solucion.get("preguntas", []) or []
    preguntas_validas = [
        p for p in preguntas
        if p.get("pregunta", "").strip()
    ]

    if preguntas_validas:
        # Forzamos página nueva para que quede separado del libreto
        story.append(PageBreak())
        story.append(_seccion("Preguntas de evaluación", estilos))
        story.append(Paragraph(
            "Las respuestas esperadas se muestran a continuación para uso del docente/evaluador.",
            estilos["caption"]
        ))
        story.append(Spacer(1, 0.2 * cm))

        estilo_pregunta = ParagraphStyle(
            "pregunta_item", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
            textColor=GRIS_TEXTO, leading=LEADING, spaceBefore=8, spaceAfter=3,
            leftIndent=20, firstLineIndent=-20,
        )
        estilo_respuesta = ParagraphStyle(
            "respuesta_item", fontName=FUENTE, fontSize=TAM_TEXTO,
            textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=8, leftIndent=20,
        )
        for i, p in enumerate(preguntas_validas, 1):
            story.append(Paragraph(
                f'{i}. {_texto_pdf(p.get("pregunta", ""))}', estilo_pregunta
            ))
            story.append(Paragraph(
                f'<font color="#70257E"><b>Respuesta esperada:</b></font> '
                f'{_texto_pdf(p.get("respuesta_esperada", "")) or "—"}',
                estilo_respuesta
            ))

    # ============================================================
    # 6) TABLA DE LA RÚBRICA (al final de todo)
    # ============================================================
    story.extend(_seccion_rubricas(info_caso, estilos, doc.width))

    doc.build(story)
    buffer.seek(0)
    return buffer