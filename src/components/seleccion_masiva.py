# components/seleccion_masiva.py
"""
Piezas comunes para trabajar con varios registros a la vez (estudiantes y creadores):
- Columna de selección en la tabla (st.data_editor).
- Código de confirmación de 6 dígitos que hay que escribir antes de eliminar.
"""
import random

import streamlit as st

COLUMNA_SEL = "sel"


def agregar_columna_seleccion(df, prefijo):
    """Agrega la columna de casillas al inicio. Devuelve (df, key_del_editor, config_columna).
    El checkbox "Seleccionar todos" y el contador `{prefijo}_n` cambian la key del
    editor, así la tabla se reinicia (sin selección ni ediciones pendientes)."""
    todos = st.checkbox("Seleccionar todos", key=f"{prefijo}_todos")
    df = df.copy()
    df.insert(0, COLUMNA_SEL, bool(todos))
    n = st.session_state.get(f"{prefijo}_n", 0)
    config = st.column_config.CheckboxColumn("✓", width="small", help="Selecciona para editar o eliminar en grupo")
    return df, f"{prefijo}_tabla_{n}_{int(bool(todos))}", config


def reiniciar_tabla(prefijo):
    """Quita la selección y las ediciones pendientes de la tabla (en el siguiente dibujo)."""
    st.session_state[f"{prefijo}_n"] = st.session_state.get(f"{prefijo}_n", 0) + 1
    st.session_state.pop(f"{prefijo}_todos", None)


def seleccionados(df_editado, columna_id):
    """Ids marcados en la tabla, en el mismo orden en que aparecen."""
    if COLUMNA_SEL not in df_editado:
        return []
    return [str(v) for v in df_editado.loc[df_editado[COLUMNA_SEL] == True, columna_id].tolist()]  # noqa: E712


def codigo_confirmado(prefijo, ids):
    """Muestra un código aleatorio de 6 dígitos y un campo para escribirlo.
    El código cambia cada vez que cambia la selección. Devuelve True si coincide."""
    firma = tuple(sorted(ids))
    guardado = st.session_state.get(f"{prefijo}_codigo")
    if not guardado or guardado[0] != firma:
        guardado = (firma, "".join(str(random.randint(0, 9)) for _ in range(6)))
        st.session_state[f"{prefijo}_codigo"] = guardado
    codigo = guardado[1]
    st.markdown(
        '<div style="font-size:14px;color:#303442;margin-bottom:4px">Para confirmar, escribe este código:</div>'
        f'<div style="display:inline-block;font-family:monospace;font-size:26px;font-weight:700;'
        f'letter-spacing:8px;padding:6px 16px;background:#F3E8F5;color:#70257E;border-radius:8px;'
        f'user-select:none;margin-bottom:8px">{codigo}</div>',
        unsafe_allow_html=True,
    )
    col_codigo, _ = st.columns([1, 3])
    escrito = col_codigo.text_input("Código de confirmación", max_chars=6, key=f"{prefijo}_codigo_txt_{codigo}",
                            placeholder="6 dígitos", label_visibility="collapsed")
    return escrito.strip() == codigo
