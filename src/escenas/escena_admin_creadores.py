# escenas/escena_admin_creadores.py
import streamlit as st
from datetime import datetime
import pandas as pd
import hashlib
import io
from utils.supabase_client import supabase

# ==================== FUNCIONES DE CREADORES (MÉDICOS) ====================

def obtener_lista_modulos():
    return [
        "Medicina Familiar",
        "Medicina Interna",
        "Pediatría",
        "Ginecología y Obstetricia",
        "Cirugía",
        "Urgencias"
    ]

def _celda(valor):
    """Texto limpio de una celda de Excel (vacías → '', 380264.0 → '380264')."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).strip()

def crear_medico_supabase(identificador, nombre_completo, modulo_asignado, contraseña, creado_por):
    if not supabase: return False, "Supabase no conectado"
    p_hash = hashlib.sha256(contraseña.encode()).hexdigest()
    try:
        supabase.table("usuarios").insert({
            "identificador": identificador, "nombre": nombre_completo, 
            "tipo_usuario": "medico", "password_hash": p_hash
        }).execute()
        supabase.table("perfiles_medicos").insert({
            "identificador": identificador, "nombre_completo": nombre_completo, "modulo_asignado": modulo_asignado
        }).execute()
        return True, "Creador de casos creado exitosamente"
    except Exception as e:
        return False, f"Error: {str(e)}"

def restablecer_contrasena_medico(identificador, nueva_contrasena):
    """Cambia la contraseña de un creador: guarda SOLO el hash SHA-256 en
    usuarios.password_hash (no se guarda la contraseña en texto plano). Devuelve (ok, mensaje)."""
    if not supabase: return False, "Supabase no conectado"
    if not identificador or not nueva_contrasena: return False, "Faltan datos"
    p_hash = hashlib.sha256(nueva_contrasena.encode()).hexdigest()
    try:
        r = (supabase.table("usuarios").update({"password_hash": p_hash})
             .eq("identificador", identificador).eq("tipo_usuario", "medico").execute())
    except Exception as e:
        return False, f"Error: {e}"
    if not r.data:
        return False, f"No se encontró el usuario {identificador} (o RLS no permitió actualizarlo)"
    return True, f"Contraseña de {identificador} actualizada"


def obtener_medicos_supabase():
    if not supabase: return []
    try:
        response = supabase.table("perfiles_medicos").select("*").order("nombre_completo").execute()
        return [{"identificador": p.get("identificador"), "nombre": p.get("nombre_completo"), "modulo_asignado": p.get("modulo_asignado"), "circuito_asignado": p.get("circuito_asignado") or "Todos"} for p in response.data]
    except Exception as e:
        print(f"Error al obtener creadores: {e}")
        return []

def obtener_lista_circuitos():
    """Circuitos existentes para ligar al médico evaluador ('Todos' = sin restricción)."""
    if not supabase: return ["Todos"]
    try:
        r = supabase.table("circuitos").select("nombre").order("nombre").execute()
        return ["Todos"] + [c["nombre"] for c in (r.data or []) if c.get("nombre")]
    except Exception:
        return ["Todos"]

def columna_circuito_disponible():
    """True si ya existe la columna circuito_asignado (migración 002)."""
    try:
        supabase.table("perfiles_medicos").select("circuito_asignado").limit(1).execute()
        return True
    except Exception:
        return False

def actualizar_campo_medico_supabase(identificador, campo, valor):
    if not supabase: return False, "Supabase no conectado"
    try:
        supabase.table("perfiles_medicos").update({campo: valor}).eq("identificador", identificador).execute()
        if campo == 'nombre_completo':
            supabase.table("usuarios").update({"nombre": valor}).eq("identificador", identificador).execute()
        return True, "Actualizado correctamente"
    except Exception as e:
        return False, f"Error: {str(e)}"

def eliminar_medico_supabase(identificador):
    if not supabase: return False, "Supabase no conectado"
    try:
        supabase.table("perfiles_medicos").delete().eq("identificador", identificador).execute()
        supabase.table("usuarios").delete().eq("identificador", identificador).execute()
        return True, "Creador de casos eliminado correctamente"
    except Exception as e:
        return False, f"Error: {str(e)}"

def actualizar_medicos_en_grupo(identificadores, cambios):
    """Pone los mismos datos (`cambios`: {campo: valor}) a varios creadores. Devuelve (ok, mensaje)."""
    if not supabase: return False, "Supabase no conectado"
    invalidos = [c for c in cambios if c not in ("modulo_asignado", "circuito_asignado")]
    if invalidos: return False, f"Campo no válido: {', '.join(invalidos)}"
    if not identificadores or not cambios: return False, "No hay nada que cambiar"
    actualizados = 0
    try:
        lista = list(identificadores)
        for i in range(0, len(lista), 100):
            r = supabase.table("perfiles_medicos").update(cambios).in_("identificador", lista[i:i + 100]).execute()
            actualizados += len(r.data or [])
    except Exception as e:
        return False, f"Error: {e}"
    if actualizados < len(identificadores):
        return False, (f"Solo se actualizaron {actualizados} de {len(identificadores)} creadores "
                       "(revisa las políticas RLS de perfiles_medicos).")
    return True, f"Se actualizaron {actualizados} creadores"


def _acciones_medicos_seleccionados(marcados, meds, hay_circuito, reiniciar_tabla):
    """Panel que aparece al seleccionar creadores: cambiar datos en grupo o eliminarlos."""
    from components.seleccion_masiva import codigo_confirmado
    nombres = {str(m["identificador"]): m.get("nombre") or "" for m in meds}
    st.markdown("---")
    st.markdown(f"**{len(marcados)} creador(es) seleccionado(s)**")
    tab_editar, tab_eliminar = st.tabs(["Cambiar datos", "Eliminar"])

    with tab_editar:
        st.caption("Marca los datos que quieres cambiar; los demás se quedan como están.")
        cambios = {}
        c1, c2 = st.columns([1, 3])
        if c1.checkbox("Área asignada", key="grp_med_chk_area"):
            cambios["modulo_asignado"] = c2.selectbox("Área asignada", obtener_lista_modulos(),
                                                      key="grp_med_area", label_visibility="collapsed")
        if hay_circuito:
            c1, c2 = st.columns([1, 3])
            if c1.checkbox("Circuito (evaluador)", key="grp_med_chk_circuito"):
                circ = c2.selectbox("Circuito (evaluador)", obtener_lista_circuitos(),
                                    key="grp_med_circuito", label_visibility="collapsed")
                cambios["circuito_asignado"] = None if circ in (None, "", "Todos") else circ
        if st.button(f"Aplicar a {len(marcados)} creador(es)", key="grp_med_aplicar", type="primary",
                     disabled=not cambios):
            ok, msg = actualizar_medicos_en_grupo(marcados, cambios)
            if ok:
                st.session_state["msg_tabla_medicos"] = ("success", msg)
                reiniciar_tabla("med")
                st.rerun()
            else:
                st.error(msg)

    with tab_eliminar:
        st.markdown("Se eliminarán estos creadores (su perfil y su usuario). "
                    "**Los casos que crearon no se borran.** No se puede deshacer.")
        st.dataframe(
            pd.DataFrame({"ID": marcados, "Nombre": [nombres.get(m, "") for m in marcados]}),
            hide_index=True, use_container_width=True, height=min(38 + 35 * len(marcados), 300),
        )
        codigo_ok = codigo_confirmado("grp_med", marcados)
        if st.button(f"Eliminar {len(marcados)} creador(es)", key="grp_med_eliminar", type="primary",
                     disabled=not codigo_ok):
            eliminados, errores = [], []
            for ident in marcados:
                ok, msg = eliminar_medico_supabase(ident)
                (eliminados.append(ident) if ok else errores.append(f"{ident}: {msg}"))
            partes = []
            if eliminados:
                partes.append(f"Se eliminaron {len(eliminados)} creador(es): {', '.join(eliminados)}.")
            if errores:
                partes.append(f"No se pudieron eliminar {len(errores)}: " + " | ".join(errores))
            st.session_state["msg_tabla_medicos"] = ("warning" if errores else "success", " ".join(partes))
            reiniciar_tabla("med")
            st.rerun()


def generar_nombre_archivo_medicos():
    ahora = datetime.now()
    sufijo = "a" if 1 <= ahora.month <= 6 else "b"
    return f"creadores-ecoe-{ahora.year}-{sufijo}.xlsx"

# ==================== RENDERIZADO ====================

def obtener_casos_para_admin():
    """Todos los casos clínicos (una sola consulta), solo con las columnas del listado."""
    from utils.lectura_masiva import leer_tabla
    columnas = "clave_caso, especialidad, tipo_caso, responsable, fecha_actualizacion"
    try:
        # Solo el nombre del caso dentro de `data` (evita traer todo el JSON del caso)
        casos = leer_tabla("casos_clinicos", columnas + ", nombre_caso:data->>nombre_caso")
    except Exception:
        casos = []
        for c in leer_tabla("casos_clinicos", columnas + ", data"):
            c["nombre_caso"] = (c.pop("data", None) or {}).get("nombre_caso", "")
            casos.append(c)
    return sorted(casos, key=lambda c: str(c.get("clave_caso") or ""))


def _mostrar_tab_casos(meds):
    from components.abrir_pdf_pestana import (
        instalar_apertura_en_clic, mostrar_pdf_en_pestana, mostrar_error_en_pestana
    )
    from utils.casos import formatear_fecha_inteligente

    if st.session_state.get("aviso_admin_casos"):
        st.success(st.session_state.pop("aviso_admin_casos"))
    st.markdown("**Casos subidos por los creadores:**")
    try:
        casos = obtener_casos_para_admin()
    except Exception as e:
        st.error(f"No se pudieron cargar los casos: {e}")
        return
    if not casos:
        st.info("Todavía no hay casos registrados.")
        return

    nombres_medicos = {m.get("identificador"): m.get("nombre") for m in (meds or [])}

    c_busq, c_esp = st.columns([2, 1])
    busqueda = c_busq.text_input("Buscar por clave, nombre del caso o creador", key="admin_casos_busqueda",
                                 placeholder="Ej: GO0001, cefalea, Dr. Pérez").strip().lower()
    especialidades = sorted({c.get("especialidad") for c in casos if c.get("especialidad")})
    esp = c_esp.selectbox("Especialidad", ["Todas"] + especialidades, key="admin_casos_especialidad")

    def _coincide(c):
        creador = nombres_medicos.get(c.get("responsable"), c.get("responsable") or "")
        texto = " ".join(str(x or "") for x in (c.get("clave_caso"), c.get("nombre_caso"), creador)).lower()
        return (not busqueda or busqueda in texto) and (esp == "Todas" or c.get("especialidad") == esp)

    filtrados = [c for c in casos if _coincide(c)]
    # "Ver caso" abre una pestaña nueva en el mismo clic; ahí se carga el PDF al terminar
    instalar_apertura_en_clic("admin_ver_caso_")
    st.caption(f"{len(filtrados)} de {len(casos)} casos")

    pesos = [1, 3, 1.6, 1.4, 1.6, 1.1, 1, 1]
    enc = st.columns(pesos)
    for col, titulo in zip(enc, ["Clave", "Nombre del caso", "Especialidad", "Tipo", "Creador", "Actualizado", "", ""]):
        if titulo:
            col.markdown(f'<span style="font-size: 14px; font-weight: bold;">{titulo}</span>', unsafe_allow_html=True)
    caso_pdf = None
    for c in filtrados:
        clave = c.get("clave_caso", "")
        cols = st.columns(pesos)
        cols[0].markdown(clave)
        cols[1].markdown(c.get("nombre_caso") or "Sin nombre")
        cols[2].markdown(c.get("especialidad") or "—")
        cols[3].markdown(c.get("tipo_caso") or "—")
        cols[4].markdown(nombres_medicos.get(c.get("responsable"), c.get("responsable") or "—"))
        cols[5].markdown(formatear_fecha_inteligente(c.get("fecha_actualizacion")) if c.get("fecha_actualizacion") else "—")
        if cols[6].button("Ver caso", key=f"admin_ver_caso_{clave}", use_container_width=True):
            caso_pdf = clave
        if cols[7].button("Editar", key=f"admin_editar_caso_{clave}", use_container_width=True):
            # Mismo flujo de 5 pasos que usa el médico; el caso sigue siendo de su autor
            from escenas.crear_caso.utils import iniciar_modo_editar
            if iniciar_modo_editar(clave):
                st.session_state['pagina'] = 'editar_caso_paso_1'
                st.rerun()
            else:
                st.error(f"No se pudo cargar el caso {clave} para editar")

    if caso_pdf:
        with st.spinner(f"Generando PDF del caso {caso_pdf}..."):
            try:
                from utils.casos import cargar_info_caso
                from utils.pdf_caso import generar_pdf_caso
                info_caso = cargar_info_caso(caso_pdf)
                if not info_caso:
                    raise ValueError(f"No se pudo cargar el caso {caso_pdf}.")
                pdf = generar_pdf_caso(caso_pdf, info_caso).getvalue()
            except Exception as e:
                pdf = None
                st.error(f"Error generando el PDF de {caso_pdf}: {e}")
                mostrar_error_en_pestana(f"No se pudo generar el PDF de {caso_pdf}: {e}")
        if pdf:
            mostrar_pdf_en_pestana(pdf, f"{caso_pdf} - {info_caso.get('nombre_caso') or 'Caso clínico'}")


def mostrar():
    st.markdown("""
    <style>
        .section-title { color: #252A38; font-family: 'Poppins'; font-size: 24px; font-weight: 600; margin-top: 1.5rem; margin-bottom: 1rem; border-left: 4px solid #70257E; padding-left: 1rem; }
        
        /* Botones específicos de creadores */
        .stButton button[key="btn_guardar_cambios_medicos"], 
        .stButton button[key="btn_descargar_excel_medicos"], 
        .stButton button[key="btn_confirmar_descarga_medicos"] { 
            background-color: #70257E !important; 
            color: #FFFFFF !important; 
            border-radius: 8px !important;
            font-weight: 500 !important;
        }
        
        /* Inputs */
        .stTextInput input, .stSelectbox select { border: 2px solid #70257E !important; border-radius: 8px !important; background-color: #FFFFFF !important; color: #303442 !important; }
        .stTextInput input:focus, .stSelectbox select:focus { border-color: #70257E !important; box-shadow: 0 0 0 2px rgba(112, 37, 126, 0.3) !important; outline: none !important; }
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<div class="section-title">Gestión de Creadores de Casos</div>', unsafe_allow_html=True)
    import inspect
    # Con clave, al volver de editar un caso se abre directamente la subpestaña "Casos"
    _extra = {"key": "creadores_subtabs", "on_change": "rerun"} \
        if "on_change" in inspect.signature(st.tabs).parameters else {}
    tab_lista_med, tab_crear_med, tab_importar_med, tab_casos = st.tabs(
        ["Lista de Creadores", "Crear Creador", "Importar y Exportar", "Casos"], **_extra)
    
    meds = obtener_medicos_supabase()
    
    # --- PESTAÑA LISTA ---
    with tab_lista_med:
        st.markdown("**Listado de Creadores Registrados:**")
        if meds:
            hay_circuito = columna_circuito_disponible()
            columnas_lista = ["identificador", "nombre", "modulo_asignado"] + (["circuito_asignado"] if hay_circuito else [])
            df_m = pd.DataFrame(meds)[columnas_lista]
            from components.seleccion_masiva import (
                agregar_columna_seleccion, reiniciar_tabla, seleccionados, COLUMNA_SEL
            )
            st.caption("Marca la casilla ✓ de uno o varios creadores para cambiarles datos a la vez o eliminarlos.")
            df_m_tabla, key_tabla_med, config_sel = agregar_columna_seleccion(df_m, "med")
            df_m_ed = st.data_editor(
                df_m_tabla, 
                use_container_width=True, 
                hide_index=True, 
                key=key_tabla_med,
                column_config={
                    COLUMNA_SEL: config_sel,
                    "identificador": st.column_config.TextColumn("ID", width="small", disabled=True),
                    "nombre": st.column_config.TextColumn("Nombre", width="large"),
                    "modulo_asignado": st.column_config.SelectboxColumn("Área Asignada", width="medium", options=obtener_lista_modulos()),
                    "circuito_asignado": st.column_config.SelectboxColumn("Circuito (evaluador)", width="medium", options=obtener_lista_circuitos()),
                }
            )
            
            col_guardar, col_msg_med = st.columns([1, 3])
            if st.session_state.get("msg_tabla_medicos"):
                tipo_msg, texto_msg = st.session_state.pop("msg_tabla_medicos")
                (col_msg_med.success if tipo_msg == "success" else col_msg_med.warning)(texto_msg)
            with col_guardar:
                if st.button("Guardar cambios", use_container_width=True, key="btn_guardar_cambios_medicos"):
                    cambios = False
                    for idx, row in df_m_ed.iterrows():
                        original = df_m[df_m['identificador'] == row['identificador']]
                        if not original.empty:
                            if str(row['nombre']) != str(original.iloc[0]['nombre']): actualizar_campo_medico_supabase(row['identificador'], 'nombre_completo', row['nombre']); cambios = True
                            if str(row['modulo_asignado']) != str(original.iloc[0]['modulo_asignado']): actualizar_campo_medico_supabase(row['identificador'], 'modulo_asignado', row['modulo_asignado']); cambios = True
                            if hay_circuito and str(row['circuito_asignado']) != str(original.iloc[0]['circuito_asignado']):
                                valor_circ = None if row['circuito_asignado'] in (None, "", "Todos") else row['circuito_asignado']
                                actualizar_campo_medico_supabase(row['identificador'], 'circuito_asignado', valor_circ); cambios = True
                    if cambios: st.success("Guardado"); st.rerun()
                    else: st.info("No hay cambios")
            
            # ===== Restablecer contraseña de un creador =====
            msg_pass = st.session_state.pop("msg_restablecer_pass", None)
            with st.expander("Restablecer contraseña de un creador", expanded=bool(msg_pass)):
                if msg_pass:
                    st.success(msg_pass)
                n_pass = st.session_state.get("form_restablecer_pass_n", 0)
                with st.form(f"form_restablecer_pass_{n_pass}"):
                    col_id, col_pass = st.columns(2)
                    nombres_pass = {m["identificador"]: m.get("nombre") or "" for m in meds}
                    id_pass = col_id.selectbox("Creador", list(nombres_pass), index=None,
                                               placeholder="Selecciona un creador",
                                               format_func=lambda i: f"{nombres_pass[i]} ({i})")
                    nueva_pass = col_pass.text_input("Nueva Contraseña", type="password")
                    if st.form_submit_button("Actualizar Contraseña"):
                        if not id_pass:
                            st.error("Selecciona un creador")
                        elif not (nueva_pass or "").strip():
                            st.error("Escribe la nueva contraseña")
                        else:
                            ok, msg = restablecer_contrasena_medico(id_pass, nueva_pass)
                            if ok:
                                st.session_state["msg_restablecer_pass"] = (
                                    f"La contraseña de {nombres_pass[id_pass]} ({id_pass}) se actualizó correctamente. "
                                    "Guárdala en un lugar seguro: no se puede volver a consultar.")
                                st.session_state["form_restablecer_pass_n"] = n_pass + 1   # limpia el formulario
                                st.rerun()
                            else:
                                st.error(msg)
            
            # ===== Acciones con los seleccionados =====
            marcados_med = seleccionados(df_m_ed, "identificador")
            if marcados_med:
                _acciones_medicos_seleccionados(marcados_med, meds, hay_circuito, reiniciar_tabla)
        else: 
            st.info("No hay creadores registrados")
    
    # --- PESTAÑA CREAR ---
    with tab_crear_med:
        st.markdown("**Crear Creador de Casos Individual**")
        
        # Mensaje de éxito del alta anterior (sobrevive al rerun)
        msg_ok = st.session_state.pop("medico_creado_msg", None)
        if msg_ok:
            st.success(msg_ok)
        
        # Cambiar este número genera widgets nuevos → todos los campos vuelven a quedar vacíos
        n_form = st.session_state.setdefault("form_crear_medico_n", 0)
        
        with st.form(f"form_crear_medico_{n_form}"):
            c1, c2 = st.columns(2)
            with c1: 
                id_n = st.text_input("ID (Identificador) *", placeholder="Ej: creador3", key=f"med_id_{n_form}")
                nom_n = st.text_input("Nombre completo *", placeholder="Ej: Dr. Juan Pérez", key=f"med_nom_{n_form}")
            with c2: 
                mod_n = st.selectbox("Área Asignada *", options=obtener_lista_modulos(), key=f"med_mod_{n_form}")
                p_n = st.text_input("Contraseña *", type="password", placeholder="Mínimo 6 caracteres", key=f"med_pass_{n_form}")
            
            if st.form_submit_button("Crear Creador", use_container_width=True):
                id_n, nom_n = (id_n or "").strip(), (nom_n or "").strip()
                if id_n and nom_n and p_n:
                    ex, msg = crear_medico_supabase(id_n, nom_n, mod_n, p_n, st.session_state.get('identificador', 'admin'))
                    if ex:
                        st.session_state["medico_creado_msg"] = f"✅ Perfil de médico creado: {nom_n} ({id_n}) — Área: {mod_n}"
                        st.session_state["form_crear_medico_n"] = n_form + 1
                        st.rerun()
                    else: st.error(msg)
                else: 
                    st.error("Datos incompletos")
    
    # --- PESTAÑA IMPORTAR Y EXPORTAR ---
    with tab_importar_med:
        st.markdown("### Importar Creadores desde Excel")
        st.caption("Formato requerido: Columnas 'identificador', 'nombre_completo', 'modulo_asignado', 'contraseña'")
        
        archivo_excel_med = st.file_uploader("Subir archivo Excel", type=['xlsx', 'xls'], key="upload_medicos_masivo")
        
        if archivo_excel_med:
            try:
                df_import_med = pd.read_excel(archivo_excel_med, dtype=str)
                st.write("Vista previa de los datos a importar:")
                st.dataframe(df_import_med.head(), use_container_width=True)
                
                if st.button("Confirmar Importación", key="btn_confirmar_importacion_medicos"):
                    creado_por = st.session_state.get('identificador', 'admin')
                    exitos, errores = 0, 0
                    for _, row in df_import_med.iterrows():
                        identificador = _celda(row.get('identificador'))
                        nombre = _celda(row.get('nombre_completo'))
                        modulo = _celda(row.get('modulo_asignado'))
                        contraseña = _celda(row.get('contraseña'))
                        if not (identificador or nombre or modulo or contraseña):
                            continue  # fila vacía
                        
                        if identificador and nombre and modulo and contraseña:
                            exito, _ = crear_medico_supabase(identificador, nombre, modulo, contraseña, creado_por)
                            if exito: exitos += 1
                            else: errores += 1
                        else: errores += 1
                    st.success(f"Importación completada: {exitos} exitosos, {errores} errores")
                    st.rerun()
            except Exception as e: 
                st.error(f"Error al leer el archivo: {e}")
        
        st.markdown("---")
        
        # --- EXPORTAR (Diseño recuperado) ---
        st.markdown("### Exportar Lista de Creadores")
        st.caption("Descarga la lista completa de creadores registrados en formato Excel")
        
        if meds:
            df_exportar_med = pd.DataFrame(meds)
            
            # Renombrar columnas para el Excel
            columnas_exp = ["identificador", "nombre", "modulo_asignado"]
            df_exportar_med = df_exportar_med[[col for col in columnas_exp if col in df_exportar_med.columns]]
            df_exportar_med.columns = ["ID", "Nombre Completo", "Área Asignada"]
            
            st.caption(f"Total de creadores a exportar: {len(df_exportar_med)}")
            
            col_exportar_med, _ = st.columns([1, 4])
            with col_exportar_med:
                if st.button("Descargar Excel", use_container_width=True, key="btn_descargar_excel_medicos"):
                    nombre_archivo = generar_nombre_archivo_medicos()
                    buffer = io.BytesIO()
                    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                        df_exportar_med.to_excel(writer, index=False, sheet_name='Creadores')
                    
                    st.download_button(
                        label="Confirmar descarga",
                        data=buffer.getvalue(),
                        file_name=nombre_archivo,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="btn_confirmar_descarga_medicos"
                    )
        else:
            st.info("No hay creadores registrados para exportar")


    # --- PESTAÑA CASOS ---
    with tab_casos:
        _mostrar_tab_casos(meds)
