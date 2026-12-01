# utils/pdf_caso.py
"""
Genera un PDF con la información completa de un caso clínico.

Estructura (en este orden):
  1. Listado de competencias seleccionadas al crear el caso
  2. Portada: metadatos (nombre, clave, especialidad, fecha) + circuito
  3. Datos del caso / paciente + indicaciones
  4. Estudios (anexos): laboratorio e imágenes
  5. Libreto / guión del paciente, seguido de las preguntas de evaluación
  6. Tabla de la rúbrica con niveles de desempeño + Observaciones Generales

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
            fontSize=TAM_TEXTO, textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=8
        ),
        "cuerpo_grande": ParagraphStyle(
            "cuerpo_grande", parent=s["BodyText"], fontName=FUENTE,
            fontSize=TAM_TEXTO, textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=8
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


def _agregar_en_pares(story, bloques, encabezado=None):
    """Agrega los bloques de dos en dos con KeepTogether, para que cada
    página tenga al menos 2 estudios juntos (salvo el último si son impares).
    `encabezado` (títulos) se pega al primer par para que no quede solo."""
    encabezado = list(encabezado or [])
    if not bloques:
        story.extend(encabezado)
        return
    for i in range(0, len(bloques), 2):
        par = bloques[i]
        if i + 1 < len(bloques):
            par = par + bloques[i + 1]
        if i == 0:
            par = encabezado + par
        story.append(KeepTogether(par))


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


def _cortar_antes_de_exploracion(texto):
    """Devuelve el texto hasta antes de "Exploración física" (sin importar
    mayúsculas ni acentos). Si no aparece, devuelve el texto completo."""
    import re
    import unicodedata
    texto = str(texto or "")
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    # NFD sin marcas conserva la misma longitud que el original para letras latinas
    if len(sin_acentos) != len(texto):
        return texto.strip()
    m = re.search(r"exploracion\s+fisica", sin_acentos, flags=re.IGNORECASE)
    return (texto[:m.start()] if m else texto).strip()


def _lineas_para_escribir(ancho, renglones=5, alto_renglon=0.8 * cm):
    """Espacio en blanco con renglones para que el docente escriba a mano."""
    t = Table([[""]] * renglones, colWidths=[ancho], rowHeights=[alto_renglon] * renglones)
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFC3CC")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D1D5DB")),
    ]))
    return t


def _seccion_rubricas(info_caso, estilos, ancho):
    """
    Sección final (inicia en página nueva) con la tabla completa de cada
    rúbrica: criterio + 5 niveles de desempeño con su descriptor, igual que
    el formulario del médico evaluador. Al final, un solo recuadro grande de
    "Observaciones Generales" para escribir a mano.
    """
    rubrica = info_caso.get("rubrica_competencias", []) or []
    if not rubrica:
        return []

    # Import local: evaluacion_dual importa streamlit/supabase
    from utils.evaluacion_dual import competencias_de_caso, NIVELES
    criterios = competencias_de_caso(rubrica)
    if not criterios:
        return []

    # Tamaños compactos para que quepan varias rúbricas por página
    th = ParagraphStyle("rub_th", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                        textColor=colors.white, leading=LEADING, alignment=1)
    th_rango = ParagraphStyle("rub_rango", fontName=FUENTE, fontSize=TAM_TEXTO,
                              textColor=colors.white, leading=LEADING, alignment=1)
    td = ParagraphStyle("rub_td", fontName=FUENTE, fontSize=TAM_TEXTO,
                        textColor=GRIS_TEXTO, leading=LEADING)
    estilo_dom = ParagraphStyle("rub_dom", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                textColor=MORADO, leading=LEADING, spaceAfter=1)
    estilo_crit = ParagraphStyle("rub_crit", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                 textColor=GRIS_TEXTO, leading=LEADING, spaceAfter=4)
    estilo_puntaje = ParagraphStyle("rub_puntaje", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                    textColor=GRIS_TEXTO, leading=LEADING, spaceBefore=3)
    estilo_obs = ParagraphStyle("rub_obs", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                textColor=GRIS_TEXTO, leading=LEADING, spaceBefore=6, spaceAfter=4)

    flows = [PageBreak(), _seccion("Rúbricas de evaluación", estilos), Paragraph(
        "Rúbrica General (5 niveles, escala 1–10) aplicada a cada competencia del caso. "
        "Al final hay un espacio para Observaciones Generales.",
        estilos["caption"]
    ), Spacer(1, 0.3 * cm)]

    ancho_col = ancho / len(NIVELES)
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
            Spacer(1, 0.4 * cm),
        ]
        flows.append(KeepTogether(bloque))

    flows.append(KeepTogether([
        Paragraph("Observaciones Generales", estilo_obs),
        _lineas_para_escribir(ancho, renglones=12, alto_renglon=0.9 * cm),
    ]))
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
    # 1) LISTADO DE COMPETENCIAS (formato agrupado: BÁSICAS / ESPECÍFICAS)
    # ============================================================
    rubrica = info_caso.get("rubrica_competencias", []) or []
    if rubrica:
        story.append(_seccion("Competencias evaluadas", estilos))
        # Identificación del caso en la hoja de competencias (va separada del resto)
        story.append(Paragraph(
            f'Caso: <b>{_texto_pdf(info_caso.get("nombre_caso") or "(Sin nombre de caso)")}</b>'
            f' &nbsp;|&nbsp; Clave: <b>{_texto_pdf(clave_caso)}</b>',
            estilos["cuerpo"]
        ))
        story.append(Paragraph(
            "Competencias del perfil de egreso que se evalúan con este caso clínico.",
            estilos["caption"]
        ))
        story.append(Spacer(1, 0.2 * cm))

        # Agrupar por categoría (BÁSICAS / ESPECÍFICAS) → subcategoría
        agrupadas = {}
        for comp in rubrica:
            cat = comp.get("categoria", "SIN CATEGORÍA")
            sub = comp.get("subcategoria", "General")
            agrupadas.setdefault(cat, {}).setdefault(sub, []).append(comp.get("texto", ""))

        for categoria, subcategorias in agrupadas.items():
            cat_parr = Paragraph(
                f'<b>{_texto_pdf(categoria)}</b>',
                ParagraphStyle("cat", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                               textColor=colors.white, leading=LEADING)
            )
            tabla_cat = Table([[cat_parr]], colWidths=[doc.width])
            tabla_cat.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), MORADO),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(tabla_cat)
            story.append(Spacer(1, 0.1 * cm))

            for subcategoria, textos in subcategorias.items():
                story.append(Paragraph(
                    f'<b>{_texto_pdf(subcategoria)}</b>',
                    ParagraphStyle("sub", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
                                   textColor=MORADO, leading=LEADING, spaceBefore=3, spaceAfter=2,
                                   keepWithNext=1)
                ))
                for texto in textos:
                    story.append(Paragraph(
                        f'• {_texto_pdf(texto)}',
                        ParagraphStyle("item", fontName=FUENTE, fontSize=TAM_TEXTO,
                                       textColor=GRIS_TEXTO, leading=LEADING,
                                       leftIndent=12, spaceAfter=1)
                    ))
            story.append(Spacer(1, 0.2 * cm))
        # El listado de competencias va en su propia hoja, separado del resto
        story.append(PageBreak())

    # ============================================================
    # 2) PORTADA DEL CASO: METADATOS + CIRCUITO
    # ============================================================
    nombre_caso = info_caso.get("nombre_caso") or "(Sin nombre de caso)"
    story.append(Paragraph("Caso Clínico", estilos["caption"]))
    story.append(Paragraph(nombre_caso, estilos["titulo"]))

    especialidad = info_caso.get("especialidad", "No especificada")
    story.append(Paragraph(
        f'<font color="#626779">Clave: <b>{clave_caso}</b> &nbsp;|&nbsp; '
        f'Especialidad: <b>{especialidad}</b></font>',
        estilos["cuerpo"]
    ))
    story.append(Spacer(1, 0.3 * cm))

    # ===== TABLA DE METADATOS =====
    tipo_caso = info_caso.get("tipo_caso", "—")
    responsable = info_caso.get("responsable", "—") or "—"
    fecha_formateada = _formatear_fecha(info_caso.get("fecha_actualizacion", ""))
    circuitos_caso = _obtener_circuitos_del_caso(clave_caso)
    if circuitos_caso is None:
        circuito_texto = "No disponible"
    elif circuitos_caso:
        circuito_texto = ", ".join(circuitos_caso)
    else:
        circuito_texto = "No pertenece a ningún circuito"

    meta_label_style = ParagraphStyle(
        "meta_label", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO,
        textColor=colors.white, leading=LEADING
    )
    meta_valor_style = ParagraphStyle(
        "meta_valor", fontName=FUENTE, fontSize=TAM_TEXTO,
        textColor=GRIS_TEXTO, leading=LEADING
    )

    tabla_meta = Table(
        [
            [
                Paragraph("TIPO DE CASO", meta_label_style),
                Paragraph("RESPONSABLE", meta_label_style),
                Paragraph("ÚLTIMA ACTUALIZACIÓN", meta_label_style),
            ],
            [
                Paragraph(str(tipo_caso), meta_valor_style),
                Paragraph(str(responsable), meta_valor_style),
                Paragraph(fecha_formateada, meta_valor_style),
            ],
            [Paragraph("CIRCUITO", meta_label_style), "", ""],
            [Paragraph(_texto_pdf(circuito_texto), meta_valor_style), "", ""],
        ],
        colWidths=[doc.width / 3] * 3,
    )
    tabla_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), MORADO),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8F4F9")),
        ("SPAN", (0, 2), (-1, 2)),
        ("SPAN", (0, 3), (-1, 3)),
        ("BACKGROUND", (0, 2), (-1, 2), MORADO),
        ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#F8F4F9")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
    ]))
    story.append(tabla_meta)
    story.append(Spacer(1, 0.4 * cm))


    # ============================================================
    # 3) DATOS DEL CASO / PACIENTE + INDICACIONES (continúa tras la portada)
    # ============================================================

    story.append(_seccion("Datos del paciente", estilos))

    sprite_flow = _crear_imagen(info_caso.get("sprite_url"), 4 * cm, 5 * cm)

    datos_izq = []
    for lbl, val in [
        ("Nombre", info_caso.get("nombre", "—")),
        ("Edad", f'{info_caso.get("edad", "—")} años'
         if str(info_caso.get("edad", "")).isdigit() else info_caso.get("edad", "—")),
        ("Sexo", info_caso.get("sexo", "—")),
        ("Motivo de consulta", info_caso.get("motivo_consulta", "—")),
    ]:
        datos_izq += _campo(lbl, val, estilos)

    if sprite_flow:
        tabla_paciente = Table(
            [[sprite_flow, datos_izq]],
            colWidths=[5 * cm, doc.width - 5 * cm]
        )
        tabla_paciente.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        story.append(tabla_paciente)
    else:
        story.extend(datos_izq)

    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph("Descripción", estilos["label"]))
    story.append(Paragraph(
        info_caso.get("descripcion", "—").replace("\n", "<br/>"),
        estilos["cuerpo"]
    ))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("Antecedentes", estilos["label"]))
    story.append(Paragraph(
        info_caso.get("antecedentes", "—").replace("\n", "<br/>"),
        estilos["cuerpo"]
    ))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("Medicamentos actuales", estilos["label"]))
    story.append(Paragraph(
        info_caso.get("medicamentos_actuales", "—").replace("\n", "<br/>"),
        estilos["cuerpo"]
    ))

    # ===== INSTRUCCIONES AL ESTUDIANTE (misma hoja del paciente) =====
    instrucciones = info_caso.get("instrucciones", {}) or {}
    instrucciones_caso = instrucciones.get("instrucciones_caso", "").strip()
    if instrucciones_caso:
        story.append(Spacer(1, 0.6 * cm))
        story.append(_seccion("Indicaciones del caso", estilos))
        story.append(Paragraph(
            instrucciones_caso.replace("\n", "<br/>"),
            estilos["cuerpo_grande"]
        ))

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
        story.append(Spacer(1, 0.4 * cm))
        # Títulos del anexo: se pegan al primer par de estudios
        encabezado_anexo = [
            _seccion("Anexo: Estudios del caso", estilos),
            Paragraph("Resultados de laboratorio e imágenes adjuntas al caso.", estilos["caption"]),
        ]

        estilo_titulo_estudio = ParagraphStyle(
            "titulo_estudio", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=GRIS_TEXTO, spaceBefore=4, spaceAfter=4,
        )

        # ===== 1) ESTUDIOS DE VALORES =====
        if estudios_valores:
            encabezado_anexo.append(Paragraph(
                "Estudios de laboratorio",
                ParagraphStyle("anexo_sub", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
                               textColor=MORADO, spaceBefore=4, spaceAfter=4, keepWithNext=1)
            ))

            # Estilos para la tabla sobria (escala de grises)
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

            bloques_valores = []
            for nombre_estudio, datos in estudios_valores.items():
                parametros = datos.get("parametros", {}) or {}
                if not parametros:
                    continue

                # Tabla: Parámetro | Resultado | Unidad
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
                        valor = param_data
                        unidad = "—"

                    tabla_data.append([
                        Paragraph(str(param_nombre), td_style),
                        Paragraph(str(valor), td_style),
                        Paragraph(str(unidad), td_style),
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
                    ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ]))
                bloques_valores.append([
                    Paragraph(_texto_pdf(nombre_estudio), estilo_titulo_estudio),
                    tabla_params,
                    Spacer(1, 0.35 * cm),
                ])
            _agregar_en_pares(story, bloques_valores, encabezado_anexo)
            encabezado_anexo = []

        # ===== 2) ESTUDIOS DE IMAGEN =====
        if estudios_imagen:
            encabezado_anexo.append(Paragraph(
                "Estudios de imagen",
                ParagraphStyle("anexo_sub_img", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
                               textColor=MORADO, spaceBefore=4, spaceAfter=4, keepWithNext=1)
            ))

            bloques_imagen = []
            for nombre_estudio, datos in estudios_imagen.items():
                # Imagen más chica (máx. 9 cm de alto) para que quepan 2 por página
                img_flow = _crear_imagen(datos.get("imagen_url"), 14 * cm, 9 * cm)
                contenido = img_flow or Paragraph("(No se pudo cargar la imagen)", estilos["caption"])
                bloques_imagen.append([
                    Paragraph(_texto_pdf(nombre_estudio), estilo_titulo_estudio),
                    contenido,
                    Spacer(1, 0.4 * cm),
                ])
            _agregar_en_pares(story, bloques_imagen, encabezado_anexo)

    # ============================================================
    # 5) LIBRETO / GUIÓN DEL PACIENTE (página independiente)
    # ============================================================
    guion_paciente = instrucciones.get("guion_paciente", "").strip()
    # El guión solo se imprime para "Paciente Estandarizado" (actor humano).
    # En "Paciente Virtual" lo interpreta la IA y en "Estático" no hay paciente.
    es_estandarizado = str(info_caso.get("tipo_caso", "")).strip().lower() == "paciente estandarizado"
    libreto = [
        f for f in (instrucciones.get("libreto") or [])
        if isinstance(f, dict) and (str(f.get("medico") or "").strip() or str(f.get("paciente") or "").strip())
    ]
    if (guion_paciente or libreto) and es_estandarizado:
        story.append(PageBreak())
        estilo_centro = ParagraphStyle(
            "libreto_titulo", fontName=FUENTE_BOLD, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=GRIS_TEXTO, alignment=1, spaceAfter=2
        )
        story.append(Paragraph("LIBRETO PARA EL PACIENTE", estilo_centro))
        story.append(Paragraph(_texto_pdf(str(info_caso.get("especialidad", "")).upper()), estilo_centro))

        # Encabezado compacto: caso + datos del paciente (2 líneas)
        edad_txt = info_caso.get("edad", "—")
        if str(edad_txt).isdigit():
            edad_txt = f"{edad_txt} años"
        estilo_info = ParagraphStyle(
            "libreto_info", fontName=FUENTE, fontSize=TAM_TEXTO, leading=LEADING,
            textColor=GRIS_SUAVE, alignment=1
        )
        story.append(Spacer(1, 0.1 * cm))
        story.append(Paragraph(
            f'Caso: <b>{_texto_pdf(info_caso.get("nombre_caso") or "—")}</b> &nbsp;|&nbsp; '
            f'Clave: <b>{_texto_pdf(clave_caso)}</b>', estilo_info
        ))
        story.append(Paragraph(
            f'Paciente: <b>{_texto_pdf(info_caso.get("nombre") or "—")}</b> &nbsp;|&nbsp; '
            f'Edad: <b>{_texto_pdf(edad_txt)}</b> &nbsp;|&nbsp; '
            f'Sexo: <b>{_texto_pdf(info_caso.get("sexo") or "—")}</b>', estilo_info
        ))
        story.append(Spacer(1, 0.35 * cm))

        # Indicaciones generales para el actor: texto normal, sin recuadro.
        # Solo la parte inicial: desde "Exploración física" en adelante no se imprime.
        texto_indicaciones = _cortar_antes_de_exploracion(guion_paciente)
        if texto_indicaciones:
            estilo_guion = ParagraphStyle(
                "guion_cuerpo", parent=estilos["cuerpo_grande"], spaceAfter=10,
            )
            story.append(Paragraph(_texto_pdf(texto_indicaciones), estilo_guion))

        # Tabla del libreto: Médico | <columna del paciente>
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
            story.append(tabla_libreto)

    # ============================================================
    # 5b) PREGUNTAS DE EVALUACIÓN (después del guión)
    # ============================================================
    solucion = info_caso.get("solucion", {}) or {}
    preguntas = solucion.get("preguntas", []) or []
    preguntas_validas = [
        p for p in preguntas
        if p.get("pregunta", "").strip()
    ]

    if preguntas_validas:
        story.append(PageBreak())
        story.append(_seccion("Preguntas de evaluación", estilos))
        story.append(Paragraph(
            "Las respuestas esperadas se muestran a continuación para uso del docente/evaluador.",
            estilos["caption"]
        ))
        story.append(Spacer(1, 0.2 * cm))

        # Lista simple (Pregunta / Respuesta esperada) en lugar de tabla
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

    # ============ METADATA AL FINAL ============
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(
        f'<font color="#626779">'
        f'Documento generado el '
        f'{datetime.now(ZoneInfo("America/Mexico_City")).strftime("%d/%m/%Y %H:%M")} '
        f'— Clave del caso: {clave_caso}</font>',
        estilos["caption"]
    ))

    doc.build(story)
    buffer.seek(0)
    return buffer