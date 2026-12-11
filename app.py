import streamlit as st 

#frontend
st.set_page_config(page_title="Personal Atelier", layout="centered")

st.title("Personal Atelier")

#definimos locacion
ciudad = st.text_input("Ciudad", placeholder="Ej: Buenos Aires")

if ciudad: 
    st.write(f"Listo para consultar el clima en {ciudad}.")

    