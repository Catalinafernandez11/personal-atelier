from datetime import date, timedelta
import streamlit as st
from auth import cerrar_sesion, requerir_login
from clima import buscar_ciudades, obtener_pronostico
from placard import (
    analizar_foto,
    cambiar_estado_prenda,
    eliminar_prenda,
    listar_prendas,
    subir_prenda,
)

st.set_page_config(page_title="Personal Atelier", layout="centered")

supabase_client, usuario = requerir_login()
user_id = usuario.id

with st.sidebar:
    st.caption("Sesión activa")
    st.write(usuario.email)
    if st.button("Cerrar sesión"):
        cerrar_sesion()

if "pendientes" not in st.session_state:
    st.session_state.pendientes = None
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "aviso_placard" not in st.session_state:
    st.session_state.aviso_placard = None

st.title("Personal Atelier")
st.caption("Tu guardarropa digital y estilista diario")

tab_placard, tab_clima = st.tabs(["Mi Placard", "Prueba de Clima"])

with tab_placard:
    if st.session_state.aviso_placard:
        st.success(st.session_state.aviso_placard)
        st.session_state.aviso_placard = None

    archivo = st.file_uploader(
        "Subí una foto (una prenda suelta o un look completo)",
        type=["jpg", "jpeg", "png", "webp", "heic"],
        key=f"uploader_{st.session_state.uploader_key}",
    )

    if archivo is not None and st.session_state.pendientes is None:
        if st.button("Analizar foto"):
            with st.spinner("Identificando prendas con IA..."):
                detectadas = analizar_foto(archivo.getvalue())

            if not detectadas:
                st.warning("No se detectaron prendas claras en la foto. Probá con otra imagen.")
            elif len(detectadas) == 1:
                unica = detectadas[0]
                with st.spinner("Guardando prenda..."):
                    subir_prenda(
                        supabase_client,
                        user_id,
                        unica["foto_bytes"],
                        metadata=unica,
                        ya_procesada=True,
                    )
                st.session_state.aviso_placard = f"Prenda guardada: {unica['descripcion']}"
                st.session_state.uploader_key += 1
                st.rerun()
            else:
                st.session_state.pendientes = detectadas
                st.rerun()

    if st.session_state.pendientes:
        st.subheader("Se detectaron varias prendas")
        st.caption("Tildá cuáles querés sumar a tu placard:")

        cols_sel = st.columns(3)
        seleccionadas = []
        for idx, item in enumerate(st.session_state.pendientes):
            with cols_sel[idx % 3]:
                st.image(item["foto_bytes"])
                marcar = st.checkbox(item["descripcion"], key=f"sel_{idx}")
                st.caption(f"{item['categoria']} | {item['abrigo']} | {item['estilo']}")
                if marcar:
                    seleccionadas.append(item)

        col_ok, col_cancel = st.columns(2)
        if col_ok.button("Guardar seleccionadas"):
            if not seleccionadas:
                st.warning("Tildá al menos una prenda para guardar.")
            else:
                with st.spinner("Subiendo prendas seleccionadas..."):
                    for item in seleccionadas:
                        subir_prenda(
                            supabase_client,
                            user_id,
                            item["foto_bytes"],
                            metadata=item,
                            ya_procesada=True,
                        )
                st.session_state.pendientes = None
                st.session_state.aviso_placard = f"Se guardaron {len(seleccionadas)} prendas."
                st.session_state.uploader_key += 1
                st.rerun()

        if col_cancel.button("Cancelar"):
            st.session_state.pendientes = None
            st.session_state.uploader_key += 1
            st.rerun()

    st.divider()
    prendas = listar_prendas(supabase_client, user_id)

    if not prendas:
        st.info("Todavía no cargaste prendas. Subí la primera arriba.")
    else:
        cols = st.columns(3)
        for i, prenda in enumerate(prendas):
            with cols[i % 3]:
                st.image(prenda["foto_url"])
                es_pausada = prenda["estado"] == "pausada"
                titulo = prenda.get("descripcion") or "Sin etiqueta"
                st.markdown(f"**{titulo}**")

                colores = ", ".join(prenda.get("colores") or [])
                detalles = [
                    prenda.get("categoria"),
                    prenda.get("abrigo"),
                    prenda.get("estilo"),
                    colores or None,
                    "Pausada" if es_pausada else "Activa",
                ]
                st.caption(" | ".join([d for d in detalles if d]))

                col_a, col_b = st.columns(2)
                etiqueta_estado = "Activar" if es_pausada else "Pausar"
                nuevo_estado = "activa" if es_pausada else "pausada"

                if col_a.button(etiqueta_estado, key=f"estado_{prenda['id']}"):
                    cambiar_estado_prenda(supabase_client, user_id, prenda["id"], nuevo_estado)
                    st.rerun()

                if col_b.button("Eliminar", key=f"borrar_{prenda['id']}"):
                    eliminar_prenda(supabase_client, user_id, prenda["id"], prenda["foto_path"])
                    st.rerun()

with tab_clima:
    ciudad = st.text_input("Ciudad", placeholder="Ej: Buenos Aires, Rosario, Carlos Paz")

    hoy = date.today()
    fechas = st.date_input(
        "Fecha (un día o rango de viaje)",
        value=(hoy, hoy),
        min_value=hoy,
        max_value=hoy + timedelta(days=14),
    )

    if ciudad:
        resultados = buscar_ciudades(ciudad)

        if not resultados:
            st.warning("No encontramos esa ciudad. Probá con otro nombre.")
        else:
            opciones = {}
            for item in resultados:
                etiqueta = f"{item['name']} ({item.get('admin1', '-')}, {item.get('country', '-')})"
                opciones[etiqueta] = item

            elegida = st.selectbox("Confirmá tu ubicación", list(opciones.keys()))
            lugar = opciones[elegida]

            if isinstance(fechas, tuple) and len(fechas) == 2:
                inicio, fin = fechas
            elif isinstance(fechas, tuple) and len(fechas) == 1:
                inicio = fin = fechas[0]
            else:
                inicio = fin = fechas

            dias = obtener_pronostico(lugar["latitude"], lugar["longitude"], inicio, fin)

            for dia in dias:
                st.subheader(dia["fecha"])
                lluvia = f"{dia['prob_lluvia']}%" if dia["prob_lluvia"] is not None else "Sin dato"
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Mañana (9 hs)", f"{dia['manana']} °C")
                col2.metric("Tarde (15 hs)", f"{dia['tarde']} °C")
                col3.metric("Noche (21 hs)", f"{dia['noche']} °C")
                col4.metric("Lluvia", lluvia)
            