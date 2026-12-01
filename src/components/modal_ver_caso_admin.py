# components/modal_ver_caso_admin.py
"""
Modal del administrador para ver un caso clínico completo y descargar su PDF.
Mismo patrón que modal_ver_circuito: se abre con st.session_state['caso_admin_a_ver']
y solo se cierra con el botón "Cerrar" (limpia el estado y recarga la página).
"""
import inspect

import streamlit as st

from utils.casos import cargar_info_caso

_KWARGS_DIALOG = (
    {"dismissible": False}
    if "dismissible" in inspect.signature(st.dialog).parameters else {}
)


def abrir_caso_admin(clave_caso):
    st.session_state['caso_admin_a_ver'] = clave_caso


def _cerrar(clave_caso):
    st.session_state.pop('caso_admin_a_ver', None)
    st.session_state.pop(f"pdf_admin_caso_{clave_caso}", None)


def mostrar_modal_ver_caso_admin():
    """Llamar en cada ejecución de la pestaña; solo dibuja algo si hay un caso abierto."""
    clave_caso = st.session_state.get('caso_admin_a_ver')
    if not clave_caso:
        return

    @st.dialog(f"Caso: {clave_caso}", width="large", **_KWARGS_DIALOG)
    def _dialogo():
        # El caso se carga solo cuando el modal está abierto
        info_caso = cargar_info_caso(clave_caso)
        if not info_caso:
            st.error(f"No se pudo cargar el caso {clave_caso}.")
        else:
            st.markdown(f"**{info_caso.get('nombre_caso') or 'Sin nombre'}** · "
                        f"{info_caso.get('especialidad', '')} · {info_caso.get('tipo_caso', '')}")

            # ===== PDF del caso (se genera solo al pedirlo) =====
            clave_pdf = f"pdf_admin_caso_{clave_caso}"
            col_gen, col_desc = st.columns(2)
            with col_gen:
                if st.button("Generar PDF", key=f"gen_pdf_admin_{clave_caso}", use_container_width=True,
                             disabled=bool(st.session_state.get(clave_pdf))):
                    with st.spinner("Generando PDF..."):
                        try:
                            from utils.pdf_caso import generar_pdf_caso
                            st.session_state[clave_pdf] = generar_pdf_caso(clave_caso, info_caso).getvalue()
                        except Exception as e:
                            st.error(f"Error generando PDF: {e}")
            with col_desc:
                if st.session_state.get(clave_pdf):
                    nombre = (info_caso.get('nombre_caso') or 'caso').replace(' ', '_')
                    st.download_button("Descargar PDF", data=st.session_state[clave_pdf],
                                       file_name=f"{clave_caso}_{nombre}.pdf", mime="application/pdf",
                                       use_container_width=True, key=f"desc_pdf_admin_{clave_caso}")
                else:
                    st.button("Descargar PDF", disabled=True, use_container_width=True,
                              key=f"desc_pdf_admin_off_{clave_caso}", help="Primero presiona Generar PDF")

            st.markdown("---")
            # Vista completa del caso (misma que usa el administrador en circuitos)
            from components.modal_historial import _renderizar_contenido_historial
            _renderizar_contenido_historial(info_caso, clave_caso, incluir_clave=True, modo_admin=True)

        st.markdown("---")
        if st.button("Cerrar", key=f"cerrar_caso_admin_{clave_caso}", use_container_width=True):
            _cerrar(clave_caso)
            st.rerun(scope="app")

    _dialogo()
