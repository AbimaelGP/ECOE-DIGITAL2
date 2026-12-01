# escenas/crear_caso/libreto_tarjetas.py
"""
Editor del libreto (Paciente Estandarizado) en forma de TARJETAS, una por
pregunta, más la opción de pegar un texto con formato.

Se usa dentro del st.form del paso 3, por eso todos los botones son
form_submit_button: al presionarlos se conserva lo escrito en el resto del paso.

Formatos que acepta "Pegar texto con formato":
  1) Líneas con prefijo:   M: ¿Cuál es su nombre?
                           P: Madre: María López.
     (también "Médico:", "Doctor:" y "Paciente:"). Una línea sin prefijo se
     agrega a la línea anterior (respuestas de varios renglones).
  2) Tabla copiada de Word/Excel: cada fila trae "pregunta<TAB>respuesta".
     El encabezado (Médico / Paciente) se ignora.
"""
import re
import unicodedata
import uuid

import streamlit as st

_CLAVE_FILAS = "libreto_ui"
_PREFIJO_MEDICO = re.compile(r"^\s*(m|m[eé]dico|doctor|dra?)\s*:\s*", re.IGNORECASE)
_PREFIJO_PACIENTE = re.compile(r"^\s*(p|paciente)\s*:\s*", re.IGNORECASE)


# ==================== ESTADO ====================

def limpiar_estado_libreto():
    """Borra el estado del editor (al empezar a crear o editar otro caso)."""
    for k in [k for k in st.session_state.keys()
              if k == _CLAVE_FILAS or str(k).startswith(("lib_m_", "lib_p_", "lib_pegar", "lib_msg"))]:
        del st.session_state[k]


def _nueva_fila(medico="", paciente=""):
    return {"id": uuid.uuid4().hex[:10], "medico": medico or "", "paciente": paciente or ""}


def _filas():
    return st.session_state[_CLAVE_FILAS]


# ==================== TEXTO CON FORMATO → FILAS ====================

def _normalizar(texto):
    t = unicodedata.normalize("NFD", str(texto or "")).lower()
    return "".join(c for c in t if c.isalnum() and unicodedata.category(c) != "Mn")


def convertir_texto_a_libreto(texto):
    """Convierte el texto pegado en [{"medico", "paciente"}]. Devuelve (filas, avisos)."""
    filas, avisos = [], []
    ultimo = None   # "m" o "p": a qué lado se agregan las líneas sin prefijo
    for n, linea in enumerate(str(texto or "").splitlines(), start=1):
        if not linea.strip():
            continue

        # Tabla copiada de Word/Excel: columnas separadas por tabulador
        if "\t" in linea:
            partes = [p.strip() for p in linea.split("\t")]
            medico, paciente = partes[0], " ".join(p for p in partes[1:] if p)
            if _normalizar(medico) in ("medico", "doctor", "pregunta") and \
                    _normalizar(paciente).startswith(("paciente", "madre", "padre", "respuesta", "actor")):
                continue   # fila de encabezados
            filas.append({"medico": medico, "paciente": paciente})
            ultimo = "p"
            continue

        m, p = _PREFIJO_MEDICO.match(linea), _PREFIJO_PACIENTE.match(linea)
        if m:
            filas.append({"medico": linea[m.end():].strip(), "paciente": ""})
            ultimo = "m"
        elif p:
            respuesta = linea[p.end():].strip()
            if filas and ultimo == "m" and not filas[-1]["paciente"]:
                filas[-1]["paciente"] = respuesta
            else:
                filas.append({"medico": "", "paciente": respuesta})
            ultimo = "p"
        elif filas:
            campo = "medico" if ultimo == "m" else "paciente"
            filas[-1][campo] = (filas[-1][campo] + "\n" + linea.strip()).strip()
        else:
            avisos.append(f"Línea {n}: no empieza con «M:» ni «P:»; se omitió.")
    return filas, avisos


# ==================== EDITOR ====================

def mostrar_editor_libreto(libreto_guardado, etiqueta_paciente="Paciente"):
    """
    Dibuja las tarjetas (dentro del st.form del paso 3) y devuelve el libreto
    actual como [{"medico", "paciente"}] (con filas vacías; se limpian al guardar).
    """
    ss = st.session_state

    # Primera vez en este caso: cargar lo guardado (o una tarjeta vacía)
    if _CLAVE_FILAS not in ss:
        ss[_CLAVE_FILAS] = [_nueva_fila(f.get("medico"), f.get("paciente"))
                            for f in (libreto_guardado or []) if isinstance(f, dict)] or [_nueva_fila()]
    filas = _filas()

    # Sincronizar con lo escrito en las tarjetas (y restaurar lo que Streamlit
    # olvida cuando se sale del paso 3 y se vuelve)
    for f in filas:
        for lado, clave in (("medico", f"lib_m_{f['id']}"), ("paciente", f"lib_p_{f['id']}")):
            if clave in ss:
                f[lado] = ss[clave]
            else:
                ss[clave] = f[lado]

    if ss.pop("lib_pegar_limpiar", False):
        ss["lib_pegar"] = ""
    mensaje = ss.pop("lib_msg", None)
    if mensaje:
        tipo, texto, avisos = mensaje
        (st.success if tipo == "ok" else st.warning)(texto)
        for a in avisos:
            st.caption(a)

    accion = None
    for i, f in enumerate(filas):
        with st.container(border=True):
            c_tit, c_sub, c_baj, c_eli = st.columns([6, 1, 1, 1.4])
            c_tit.markdown(f"**Pregunta {i + 1}**")
            if c_sub.form_submit_button("↑", key=f"lib_sub_{f['id']}", disabled=(i == 0),
                                        use_container_width=True, help="Subir"):
                accion = ("subir", i)
            if c_baj.form_submit_button("↓", key=f"lib_baj_{f['id']}", disabled=(i == len(filas) - 1),
                                        use_container_width=True, help="Bajar"):
                accion = ("bajar", i)
            if c_eli.form_submit_button("Eliminar", key=f"lib_eli_{f['id']}", use_container_width=True):
                accion = ("eliminar", i)
            st.text_area("Médico", key=f"lib_m_{f['id']}", height=68,
                         placeholder="Pregunta del médico")
            st.text_area(etiqueta_paciente or "Paciente", key=f"lib_p_{f['id']}", height=68,
                         placeholder="Respuesta del paciente")

    if st.form_submit_button("+ Agregar pregunta", key="lib_agregar"):
        accion = ("agregar", None)

    with st.expander("Pegar texto con formato"):
        st.caption("Escribe «M:» antes de cada pregunta del médico y «P:» antes de cada respuesta del paciente. "
                   "También puedes pegar una tabla copiada de Word (columna Médico y columna Paciente).")
        st.text_area("Texto a convertir", key="lib_pegar", height=160, label_visibility="collapsed",
                     placeholder="M: ¿Cuál es su nombre?\nP: Madre: María López.\nM: ¿Y tú cómo te llamas?\nP: Paciente: Daniel.")
        st.radio("¿Qué hacer con las preguntas?", ["Agregar al final", "Reemplazar todo el libreto"],
                 key="lib_pegar_modo", horizontal=True)
        if st.form_submit_button("Convertir", key="lib_convertir"):
            accion = ("pegar", None)

    if accion:
        _aplicar_accion(accion)
        st.rerun()

    return [{"medico": f["medico"], "paciente": f["paciente"]} for f in filas]


def _aplicar_accion(accion):
    ss = st.session_state
    filas = _filas()
    tipo, i = accion
    if tipo == "subir" and i > 0:
        filas[i - 1], filas[i] = filas[i], filas[i - 1]
    elif tipo == "bajar" and i < len(filas) - 1:
        filas[i + 1], filas[i] = filas[i], filas[i + 1]
    elif tipo == "eliminar":
        filas.pop(i)
        if not filas:
            filas.append(_nueva_fila())
    elif tipo == "agregar":
        filas.append(_nueva_fila())
    elif tipo == "pegar":
        nuevas, avisos = convertir_texto_a_libreto(ss.get("lib_pegar", ""))
        if not nuevas:
            ss["lib_msg"] = ("aviso", "No se encontraron preguntas. Revisa que cada línea empiece con «M:» o «P:».", avisos)
            return
        if ss.get("lib_pegar_modo") == "Reemplazar todo el libreto":
            filas.clear()
        else:
            # quitar la tarjeta vacía inicial para no dejar un hueco arriba
            filas[:] = [f for f in filas if f["medico"].strip() or f["paciente"].strip()]
        filas.extend(_nueva_fila(f["medico"], f["paciente"]) for f in nuevas)
        ss["lib_pegar_limpiar"] = True
        ss["lib_msg"] = ("ok", f"Se agregaron {len(nuevas)} preguntas al libreto.", avisos)
