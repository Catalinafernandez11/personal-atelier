import streamlit as st 

#frontend
from datetime import date, timedelta
import streamlit as st
from clima import buscar_ciudades, obtener_pronostico

st.set_page_config(page_title="Personal Atelier", layout="centered")

st.title("Personal Atelier")
st.caption("Tu guardarropa digital y estilista diario")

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
            