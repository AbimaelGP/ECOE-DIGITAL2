# escenas/escena_admin.py
import ast
import inspect
import streamlit as st

# IMPORTACIONES RELATIVAS (con el punto) para evitar el circular import
from . import escena_admin_areas
from . import escena_admin_creadores
from . import escena_admin_resultados
from . import escena_admin_evaluacion
from . import escena_admin_dual
from . import escena_admin_confiabilidad

# Streamlit reciente permite saber qué pestaña está abierta (st.tabs con on_change)
# y ejecutar solo esa. En versiones anteriores se ejecutan todas, como antes.
_TABS_PEREZOSAS = "on_change" in inspect.signature(st.tabs).parameters


def _pestana_abierta(tab):
    if not _TABS_PEREZOSAS:
        return True
    abierta = getattr(tab, "open", None)
    return True if abierta is None else bool(abierta)


def _css_inicial(modulo):
    """El bloque <style> fijo con el que empieza modulo.mostrar().
    Algunas pestañas aplicaban estilos generales (p. ej. botones compactos) a TODO
    el administrador; para que se vea igual, ese CSS se sigue inyectando aunque la
    pestaña esté cerrada (sin ejecutar su contenido ni consultar Supabase)."""
    try:
        arbol = ast.parse(inspect.getsource(modulo.mostrar).replace("\r\n", "\n").lstrip())
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and "<style>" in nodo.value:
                return nodo.value
    except Exception as e:
        print(f"⚠️ No se pudo leer el CSS de {modulo.__name__}: {e}")
    return ""


_CSS_PESTANAS = {}


def _inyectar_css_pestana_cerrada(modulo):
    if modulo.__name__ not in _CSS_PESTANAS:
        _CSS_PESTANAS[modulo.__name__] = _css_inicial(modulo)
    if _CSS_PESTANAS[modulo.__name__]:
        st.markdown(_CSS_PESTANAS[modulo.__name__], unsafe_allow_html=True)


def _css_evaluacion_cerrada():
    """Mismo CSS que dejaba la pestaña Evaluación: el de la evaluación dual y,
    si no se está viendo el detalle de una fila, el de escena_admin_evaluacion."""
    from components import ui_evaluacion as ui
    from utils import evaluacion_dual as ed
    ui.css()
    try:
        en_detalle = (ed.tablas_dual_disponibles()
                      and st.session_state.get("adm_dual_vista") in ("comparativo", "completa")
                      and bool(st.session_state.get("adm_dual_fila")))
    except Exception:
        en_detalle = False
    if not en_detalle:
        _inyectar_css_pestana_cerrada(escena_admin_evaluacion)


def mostrar():
    # Streamlit ejecuta TODAS las pestañas en cada clic. La memoria por clic evita
    # leer la misma tabla de Supabase varias veces dentro del mismo clic; se borra
    # al terminar, así que cada clic vuelve a leer datos frescos.
    from utils.lectura_masiva import iniciar_memo, terminar_memo
    iniciar_memo()
    try:
        _mostrar()
    finally:
        terminar_memo()


def _mostrar():
    # CSS Global del Administrador
    st.markdown("""
    <style>
        .stApp { background-color: #F1F2F5 !important; }
        .stApp > div:first-child { background-color: #F1F2F5 !important; }
        [data-testid="stSidebar"] { background-color: #70257E !important; }
        [data-testid="stSidebar"] * { color: #FFFFFF !important; }
        .admin-title {
            text-align: center; color: #252A38; font-family: 'Poppins', sans-serif;
            font-size: 42px; font-weight: 700; margin-top: 1rem; margin-bottom: 2rem;
        }
        .stTabs [data-baseweb="tab-list"] { gap: 1rem; background-color: #FFFFFF; border-radius: 10px; padding: 0.5rem; }
        .stTabs [data-baseweb="tab"] { color: #626779; font-size: 18px !important; font-weight: 600 !important; padding: 0.5rem 2rem !important; }
        .stTabs [aria-selected="true"] { background-color: #70257E !important; color: #FFFFFF !important; border-radius: 8px; }
        .stButton button { border-radius: 8px !important; font-weight: 500 !important; }
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown('<h1 class="admin-title">Perfil de Administrador</h1>', unsafe_allow_html=True)
    
    # Pestañas principales
    nombres_tabs = [
        "Estudiantes",
        "Examen y Circuitos",
        "Creadores de Casos", 
        "Resultados y Estadísticas", 
        "Evaluación",
        "Confiabilidad IA"
    ]
    if _TABS_PEREZOSAS:
        # Solo se ejecuta la pestaña abierta: cada clic (p. ej. "Cerrar" del modal
        # de circuitos) ya no recalcula todas las pestañas.
        tabs = st.tabs(nombres_tabs, key="admin_tabs", on_change="rerun")
    else:
        tabs = st.tabs(nombres_tabs)
    (tab_estudiantes, tab_examen, tab_creadores, tab_resultados,
     tab_evaluacion, tab_confiabilidad) = tabs

    # (Antes era una sola pestaña "Áreas"; ahora se divide en dos)
    with tab_estudiantes:
        if _pestana_abierta(tab_estudiantes):
            escena_admin_areas.mostrar_estudiantes()
        else:
            escena_admin_areas.css()

    with tab_examen:
        if _pestana_abierta(tab_examen):
            escena_admin_areas.mostrar_examen_circuitos()
        else:
            escena_admin_areas.css()
        
    with tab_creadores:
        if _pestana_abierta(tab_creadores):
            escena_admin_creadores.mostrar()
        else:
            _inyectar_css_pestana_cerrada(escena_admin_creadores)
        
    with tab_resultados:
        if _pestana_abierta(tab_resultados):
            escena_admin_resultados.mostrar()
        else:
            _inyectar_css_pestana_cerrada(escena_admin_resultados)
        
    with tab_evaluacion:
        if _pestana_abierta(tab_evaluacion):
            en_detalle = escena_admin_dual.mostrar()
            if not en_detalle:
                st.markdown("---")
                escena_admin_evaluacion.mostrar()
        else:
            _css_evaluacion_cerrada()

    with tab_confiabilidad:
        if _pestana_abierta(tab_confiabilidad):
            escena_admin_confiabilidad.mostrar()
        else:
            # Confiabilidad también inyectaba el CSS de evaluación (ui.css())
            from components import ui_evaluacion as ui
            ui.css()
    
    # Sidebar
    with st.sidebar:
        st.markdown("---")
        st.markdown(f"**Administrador:** {st.session_state.get('nombre', 'Admin')}")
        st.markdown(f"**ID:** {st.session_state.get('identificador', '')}")
        st.markdown("---")
        
        if st.button("Cerrar sesión", use_container_width=True):
            for key in ['autenticado', 'tipo_usuario', 'identificador', 'nombre', 'permisos', 'pagina']:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()