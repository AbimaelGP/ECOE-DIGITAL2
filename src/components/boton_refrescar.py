# components/boton_refrescar.py
import streamlit as st


def boton_refrescar(key="btn_refrescar_global"):
    """Vuelve a cargar los datos de la página sin cerrar la sesión."""
    if st.button("Refrescar", key=key, use_container_width=True):
        st.cache_data.clear()
        st.rerun()
