# escenas/crear_caso/paso_2_competencias.py
import streamlit as st
from escenas.crear_caso.utils import (
    aplicar_css_panel, inicializar_caso, obtener_caso, actualizar_caso,
    ir_a_paso, cancelar_creacion, es_modo_editar,
    COMPETENCIAS
)

# Límites de competencias para la rúbrica del caso
MIN_COMPETENCIAS = 5
MAX_COMPETENCIAS = 12


def mostrar():
    """Paso 2: Selección de competencias del perfil de egreso"""
    
    aplicar_css_panel()
    inicializar_caso()
    
    caso = obtener_caso()
    modo_editar = es_modo_editar()
    
    if not caso.get('nombre_caso'):
        st.warning("Debes completar el Paso 1 primero")
        if st.button("← Volver al Paso 1"):
            ir_a_paso(1)
        return
    
    col_cancelar, col_espacio = st.columns([1, 5])
    with col_cancelar:
        if st.button("← Cancelar", key="btn_cancelar_paso2", use_container_width=True):
            cancelar_creacion()
    
    titulo = "Editar Caso" if modo_editar else "Crear Caso Nuevo"
    st.markdown(f'<h1 class="medico-title">{titulo}</h1>', unsafe_allow_html=True)
    
    st.markdown(f"""
    <div class="info-paso">
        <strong>Paso 2 de 5:</strong> Competencias del Perfil de Egreso — al seleccionar dominios se genera automáticamente el formulario de evaluación docente<br>
        <small>Caso: {caso.get('id_caso', '')} - {caso.get('nombre_caso', '')}</small>
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    <div style="background-color: #FFFFFF; padding: 15px; border-radius: 8px; border-left: 4px solid #70257E; margin-bottom: 1.5rem; color: #303442;">
        <strong>Instrucción:</strong> Selecciona las competencias del perfil de egreso que deseas evaluar en este caso. 
        Toma en cuenta que el escenario tiene una duración máxima de 10 minutos.
    </div>
    """, unsafe_allow_html=True)
    
    # ===== COMPETENCIAS SELECCIONADAS =====
    # La lista guardada en el caso es la ÚNICA fuente de verdad: cada casilla se
    # marca a partir de ella y un clic solo agrega/quita esa competencia. Antes la
    # casilla usaba su propio estado y, si Streamlit conservaba una casilla vieja
    # desmarcada, se interpretaba como "desmarcada" y la competencia se borraba.
    if 'competencias_seleccionadas' not in caso or caso['competencias_seleccionadas'] is None:
        actualizar_caso('competencias_seleccionadas', [])
        caso['competencias_seleccionadas'] = []
    _normalizar_guardadas(caso)
    competencias_actuales = caso['competencias_seleccionadas']

    col_izq, col_der = st.columns([1.15, 1], gap="large")
    with col_izq:
        # Guardadas que ya no existen en el catálogo: se muestran para no perderlas
        fuera = [c for c in competencias_actuales if not _en_catalogo(c)]
        if fuera:
            st.markdown('<div class="section-title">Guardadas en el caso (no están en el catálogo actual)</div>',
                        unsafe_allow_html=True)
            for c in fuera:
                key_fuera = f"chk_fuera_{_clave_comp(c.get('categoria'), c.get('subcategoria'), c.get('texto'))}"
                st.session_state[key_fuera] = True
                st.checkbox(f"{c.get('subcategoria', '')}: {c.get('texto', '')}", key=key_fuera,
                            on_change=_al_cambiar, args=(c.get('categoria'), c.get('subcategoria'), c.get('texto'), key_fuera))

        # ===== RENDERIZAR COMPETENCIAS POR CATEGORÍA =====
        for categoria_principal, subcategorias in COMPETENCIAS.items():
            st.markdown(f'<div class="section-title">{categoria_principal}</div>', unsafe_allow_html=True)
        
            for subcategoria, lista_competencias in subcategorias.items():
                with st.expander(f"📌 {subcategoria}", expanded=False):
                    for comp in lista_competencias:
                        key_checkbox = f"chk_{_clave_comp(categoria_principal, subcategoria, comp)}"
                        # El estado de la casilla SIEMPRE refleja lo guardado en el caso
                        st.session_state[key_checkbox] = _esta_seleccionada(
                            competencias_actuales, categoria_principal, subcategoria, comp)
                        st.checkbox(comp, key=key_checkbox, on_change=_al_cambiar,
                                    args=(categoria_principal, subcategoria, comp, key_checkbox))
    
    competencias_actuales = obtener_caso().get('competencias_seleccionadas', [])

    # ===== VISTA PREVIA DEL FORMULARIO DE EVALUACIÓN DOCENTE =====
    with col_der:
        mostrar_vista_previa_formulario(competencias_actuales)

    st.markdown("---")
    
    # ===== BOTONES =====
    col_btn1, col_btn2, col_btn3 = st.columns([3, 1, 1])
    with col_btn2:
        if st.button("← Atrás", key="btn_atras_paso2", use_container_width=True):
            ir_a_paso(1)
            
    error_competencias = None
    with col_btn3:
        with st.container(key="btn_siguiente_crear_caso"):
            if st.button("Siguiente →", key="btn_siguiente_paso2", use_container_width=True, type="primary"):
                total_competencias = len(competencias_actuales)
                if total_competencias < MIN_COMPETENCIAS or total_competencias > MAX_COMPETENCIAS:
                    error_competencias = (
                        f"Debes seleccionar entre {MIN_COMPETENCIAS} y {MAX_COMPETENCIAS} competencias. "
                        f"Actualmente llevas {total_competencias}."
                    )
                else:
                    ir_a_paso(3)

    if error_competencias:
        st.error(error_competencias)

def mostrar_vista_previa_formulario(competencias):
    """Vista previa del formulario que llenará el médico evaluador."""
    from components import ui_evaluacion as ui
    from utils.evaluacion_dual import competencias_de_caso
    ui.css()
    criterios = competencias_de_caso(competencias)
    st.markdown(
        '<div class="ev-tarjeta" style="border:2px solid #70257E">'
        '<span style="font-weight:700;color:#70257E;font-size:17px">Vista previa · Formulario de evaluación docente</span> '
        '<span class="ev-badge" style="background:#FDE68A;color:#78350F">NUEVO</span><br>'
        f'<span style="font-size:12px;color:#626779">Generado con la Rúbrica General (5 niveles · escala 1–10) '
        f'para {len(criterios)} dominio(s) seleccionado(s)</span></div>', unsafe_allow_html=True)
    if not criterios:
        st.info("Marca al menos una competencia para generar el formulario.")
        return
    for c in criterios:
        st.markdown(
            f'<div class="ev-tarjeta"><span class="ev-dom">{ui.e(c["dominio"])}</span>'
            f'<span class="ev-crit" style="font-size:13px">{ui.e(c["texto"])}</span>'
            f'{ui.niveles_html(c["niveles"], mostrar_desc=False)}'
            '<div style="border:1px dashed #D1D5DB;border-radius:6px;padding:4px 8px;font-size:12px;color:#8A8FA0">'
            '💬 Comentario del médico sobre este criterio</div></div>', unsafe_allow_html=True)
    st.markdown('<div class="ev-tarjeta"><b style="font-size:13px">Comentarios generales</b>'
                '<div style="border:1px dashed #D1D5DB;border-radius:6px;padding:4px 8px;font-size:12px;color:#8A8FA0;margin-top:4px">'
                '💬 Retroalimentación general para el estudiante</div></div>', unsafe_allow_html=True)


# ==================== COMPETENCIAS: COMPARACIÓN Y CAMBIOS ====================

def _norm_comp(texto):
    """Texto comparable: sin número inicial ("1. "), mayúsculas, acentos ni espacios de más."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", str(texto or "")).lower()
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"^\s*\d+\s*[.)-]\s*", "", t)
    return " ".join(t.split())


def _clave_comp(categoria, subcategoria, texto):
    import hashlib
    base = f"{_norm_comp(categoria)}|{_norm_comp(subcategoria)}|{_norm_comp(texto)}"
    return hashlib.md5(base.encode("utf-8")).hexdigest()[:16]


def _misma(c, categoria, subcategoria, texto):
    return (_norm_comp(c.get("texto")) == _norm_comp(texto)
            and _norm_comp(c.get("categoria")) == _norm_comp(categoria)
            and _norm_comp(c.get("subcategoria")) == _norm_comp(subcategoria))


def _esta_seleccionada(lista, categoria, subcategoria, texto):
    return any(_misma(c, categoria, subcategoria, texto) for c in lista)


def _en_catalogo(c):
    return any(_misma(c, cat, sub, txt)
               for cat, subs in COMPETENCIAS.items() for sub, lst in subs.items() for txt in lst)


def _normalizar_guardadas(caso):
    """Ajusta las competencias guardadas al texto exacto del catálogo cuando solo
    difieren en espacios, acentos, mayúsculas o numeración; quita duplicados y
    descarta entradas que no son competencias (p. ej. texto suelto)."""
    resultado = []
    for c in caso.get('competencias_seleccionadas') or []:
        if not isinstance(c, dict):
            continue
        for cat, subs in COMPETENCIAS.items():
            for sub, lst in subs.items():
                for txt in lst:
                    if _misma(c, cat, sub, txt):
                        c = {**c, "categoria": cat, "subcategoria": sub, "texto": txt}
        if not _esta_seleccionada(resultado, c.get("categoria"), c.get("subcategoria"), c.get("texto")):
            resultado.append(c)
    if resultado != caso.get('competencias_seleccionadas'):
        actualizar_caso('competencias_seleccionadas', resultado)
        caso['competencias_seleccionadas'] = resultado


def _al_cambiar(categoria, subcategoria, texto, key_checkbox):
    """Se ejecuta SOLO cuando el usuario hace clic en la casilla."""
    lista = list(obtener_caso().get('competencias_seleccionadas') or [])
    if st.session_state.get(key_checkbox):
        if not _esta_seleccionada(lista, categoria, subcategoria, texto):
            lista.append({"categoria": categoria, "subcategoria": subcategoria, "texto": texto})
    else:
        lista = [c for c in lista if not _misma(c, categoria, subcategoria, texto)]
    actualizar_caso('competencias_seleccionadas', lista)
