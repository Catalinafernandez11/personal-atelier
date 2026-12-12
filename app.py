from datetime import date, timedelta
import streamlit as st
from clima import buscar_ciudades, obtener_pronostico
from placard import (
    cambiar_estado_prenda,
    eliminar_prenda,
    listar_prendas,
    subir_prenda,
)

st.set_page_config(page_title="Personal Atelier", layout="centered")

st.title("Personal Atelier")
st.caption("Tu guardarropa digital y estilista diario")

tab_placard, tab_clima = st.tabs(["Mi Placard", "Prueba de Clima"])

with tab_placard:
    with st.form("form_subir_prenda", clear_on_submit=True):
        archivo = st.file_uploader(
            "Elegí una foto de tu prenda",
            type=["jpg", "jpeg", "png", "webp", "heic"],
        )
        enviar = st.form_submit_button("Subir al placard")

        if enviar:
            if archivo is None:
                st.warning("Primero seleccioná una foto.")
            else:
                with st.spinner("Subiendo prenda..."):
                    subir_prenda(archivo.getvalue())
                st.rerun()

    st.divider()
    prendas = listar_prendas()

    if not prendas:
        st.info("Todavía no cargaste prendas. Subí la primera arriba.")
    else:
        cols = st.columns(3)
        for i, prenda in enumerate(prendas):
            with cols[i % 3]:
                st.image(prenda["foto_url"])
                es_pausada = prenda["estado"] == "pausada"
                st.caption("Pausada" if es_pausada else "Activa")

                col_a, col_b = st.columns(2)
                etiqueta_estado = "Activar" if es_pausada else "Pausar"
                nuevo_estado = "activa" if es_pausada else "pausada"

                if col_a.button(etiqueta_estado, key=f"estado_{prenda['id']}"):
                    cambiar_estado_prenda(prenda["id"], nuevo_estado)
                    st.rerun()

                if col_b.button("Eliminar", key=f"borrar_{prenda['id']}"):
                    eliminar_prenda(prenda["id"], prenda["foto_path"])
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