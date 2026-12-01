# utils/sesion_admin.py
"""
Sesión del ADMINISTRADOR que sobrevive a F5 y a pestañas nuevas.

Cómo funciona:
- Al iniciar sesión como administrador se crea un código aleatorio (token) que
  se guarda en la memoria del servidor y en la URL (?s=...).
- Si la página se recarga (F5) o se abre una pestaña nueva con ese enlace, la
  sesión se restaura sin pedir contraseña, siempre que el token siga vigente y
  el usuario siga siendo administrador en Supabase.
- El token vence tras 8 horas sin uso y se invalida al cerrar sesión: las otras
  pestañas que lo usaban se cierran en su siguiente clic.
- Si el servidor se reinicia, todos los tokens se borran (hay que volver a entrar).
Solo aplica a administradores: médicos y estudiantes siguen como siempre.
"""
import secrets
import threading
import time
import uuid
from urllib.parse import urlencode

import streamlit as st

PARAM_TOKEN = "s"
DURACION_SEG = 8 * 60 * 60          # 8 horas desde el último uso
_CLAVE_SESION = "token_admin"


@st.cache_resource
def _almacen():
    """Tokens vigentes en este servidor: {token: {"identificador": ..., "expira": ...}}."""
    return {"tokens": {}, "candado": threading.Lock()}


def _limpiar_vencidos(tokens):
    ahora = time.time()
    for t in [t for t, d in tokens.items() if d["expira"] < ahora]:
        tokens.pop(t, None)


def iniciar_sesion_admin(identificador):
    """Llamar justo después de un login correcto de administrador."""
    alm = _almacen()
    token = secrets.token_urlsafe(32)
    with alm["candado"]:
        _limpiar_vencidos(alm["tokens"])
        alm["tokens"][token] = {"identificador": identificador, "expira": time.time() + DURACION_SEG}
    st.session_state[_CLAVE_SESION] = token
    st.query_params[PARAM_TOKEN] = token
    return token


def _token_vigente(token):
    """Datos del token si existe y no ha vencido; renueva su vencimiento."""
    if not token:
        return None
    alm = _almacen()
    with alm["candado"]:
        datos = alm["tokens"].get(token)
        if not datos:
            return None
        if datos["expira"] < time.time():
            alm["tokens"].pop(token, None)
            return None
        datos["expira"] = time.time() + DURACION_SEG
        return dict(datos)


def cerrar_sesion_admin():
    """Invalida el token del administrador y lo quita de la URL."""
    token = st.session_state.get(_CLAVE_SESION) or st.query_params.get(PARAM_TOKEN)
    if token:
        alm = _almacen()
        with alm["candado"]:
            alm["tokens"].pop(token, None)
    st.session_state.pop(_CLAVE_SESION, None)
    if PARAM_TOKEN in st.query_params:
        del st.query_params[PARAM_TOKEN]


def _usuario_admin_en_bd(identificador):
    """(nombre, permisos) si el usuario sigue existiendo como administrador."""
    from utils.supabase_client import supabase
    if not supabase:
        return None
    try:
        r = supabase.table("usuarios").select("nombre, tipo_usuario, permisos") \
            .eq("identificador", identificador).execute().data
    except Exception as e:
        print(f"⚠️ No se pudo verificar al administrador {identificador}: {e}")
        return None
    if not r or r[0].get("tipo_usuario") != "administrador":
        return None
    return r[0].get("nombre"), r[0].get("permisos")


def restaurar_o_validar():
    """
    Llamar al inicio de app.py, antes de decidir qué pantalla mostrar.
    - Sin sesión y con ?s=token válido → restaura la sesión del administrador.
    - Con sesión de administrador → comprueba que su token siga vigente
      (si se cerró sesión en otra pestaña o venció, cierra esta también).
    """
    ss = st.session_state
    token_url = st.query_params.get(PARAM_TOKEN)

    if ss.get("autenticado"):
        if ss.get("tipo_usuario") != "administrador":
            # Médicos y estudiantes: no usan token; si alguien pegó uno en la URL, se quita
            if token_url:
                del st.query_params[PARAM_TOKEN]
            return
        token = ss.get(_CLAVE_SESION)
        if not _token_vigente(token):
            # Token revocado (cerró sesión en otra pestaña) o vencido
            ss.clear()
            if PARAM_TOKEN in st.query_params:
                del st.query_params[PARAM_TOKEN]
            ss["autenticado"] = False
            ss["aviso_login"] = "Tu sesión de administrador terminó. Vuelve a iniciar sesión."
            return
        if token_url != token:
            st.query_params[PARAM_TOKEN] = token   # mantenerlo en la URL para F5
        return

    if not token_url:
        return
    datos = _token_vigente(token_url)
    usuario = _usuario_admin_en_bd(datos["identificador"]) if datos else None
    if not usuario:
        del st.query_params[PARAM_TOKEN]
        return
    nombre, permisos = usuario
    ss["autenticado"] = True
    ss["tipo_usuario"] = "administrador"
    ss["identificador"] = datos["identificador"]
    ss["nombre"] = nombre
    ss["permisos"] = permisos
    ss["session_id"] = str(uuid.uuid4())
    ss["pagina"] = "admin"
    ss[_CLAVE_SESION] = token_url

    # ?caso=CLAVE → abrir ese caso en la pestaña "Creadores de Casos"
    caso = st.query_params.get("caso")
    if caso:
        ss["caso_admin_a_ver"] = caso
        del st.query_params["caso"]


def enlace_nueva_pestana(**params):
    """
    URL relativa para abrir una sección o un caso en otra pestaña, ya con la sesión.
    Solo devuelve algo para administradores con token; si no, None.
      enlace_nueva_pestana(admin_tabs="Resultados y Estadísticas")
      enlace_nueva_pestana(caso="GO0001")
    """
    ss = st.session_state
    token = ss.get(_CLAVE_SESION)
    if ss.get("tipo_usuario") != "administrador" or not token:
        return None
    if "caso" in params:
        params.setdefault("admin_tabs", "Creadores de Casos")
    consulta = {PARAM_TOKEN: token, **{k: v for k, v in params.items() if v}}
    return "?" + urlencode(consulta)


def boton_refrescar(key="btn_refrescar_global"):
    """Botón que vuelve a cargar los datos sin cerrar la sesión (para todos los roles)."""
    if st.button("Refrescar", key=key, use_container_width=True,
                 help="Vuelve a cargar la información sin cerrar tu sesión"):
        st.cache_data.clear()
        st.rerun()
