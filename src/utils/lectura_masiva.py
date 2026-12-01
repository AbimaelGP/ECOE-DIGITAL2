# utils/lectura_masiva.py
"""
Lectura de tablas completas de Supabase, para no hacer una consulta por
estudiante (problema "N+1"), y memoria por clic del administrador.

- leer_tabla(): lee todas las filas (paginando de 1000 en 1000, que es el
  límite por defecto de Supabase) con filtros de igualdad opcionales.
- iniciar_memo() / terminar_memo(): mientras la memoria está activa, la misma
  lectura hecha dos veces en el MISMO clic se toma de la primera. Solo la activa
  escena_admin.mostrar() y se borra al terminar cada clic, así que nunca se
  muestran datos de un clic anterior.
"""
import copy

import streamlit as st

from utils.supabase_client import supabase

_CLAVE_MEMO = "_memo_lecturas_admin"
_TAM_PAGINA = 1000


def iniciar_memo():
    st.session_state[_CLAVE_MEMO] = {}


def terminar_memo():
    st.session_state.pop(_CLAVE_MEMO, None)


def vaciar_memo():
    """Después de guardar algo SIN recargar la página: lo que se lea después
    en el mismo clic vuelve a consultar Supabase."""
    if _CLAVE_MEMO in st.session_state:
        st.session_state[_CLAVE_MEMO] = {}


def leer_tabla(nombre, columnas="*", filtros=None, orden=None, desc=False):
    """
    Lee todas las filas de `nombre`.
    filtros: dict {columna: valor} → .eq(columna, valor)
    orden:   columna para .order(); desc=True para descendente.
    Lanza la excepción de Supabase si la consulta falla (igual que antes).
    """
    if not supabase:
        return []

    clave = (nombre, columnas, tuple(sorted((filtros or {}).items())), orden, desc)
    memo = st.session_state.get(_CLAVE_MEMO)
    if memo is not None and clave in memo:
        return copy.deepcopy(memo[clave])

    filas = []
    inicio = 0
    while True:
        consulta = supabase.table(nombre).select(columnas)
        for col, val in (filtros or {}).items():
            consulta = consulta.eq(col, val)
        if orden:
            consulta = consulta.order(orden, desc=desc)
        pagina = consulta.range(inicio, inicio + _TAM_PAGINA - 1).execute().data or []
        filas.extend(pagina)
        if len(pagina) < _TAM_PAGINA:
            break
        inicio += _TAM_PAGINA

    if memo is not None:
        memo[clave] = copy.deepcopy(filas)
    return filas
