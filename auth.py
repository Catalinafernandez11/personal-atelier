import os
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Faltan SUPABASE_URL o SUPABASE_KEY en el archivo .env")


def obtener_cliente_sesion():
    if "supabase_client" not in st.session_state:
        st.session_state.supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return st.session_state.supabase_client


def cerrar_sesion():
    cliente = obtener_cliente_sesion()
    try:
        cliente.auth.sign_out()
    except Exception:
        pass
    for clave in ("supabase_client", "usuario", "pendientes", "aviso_placard"):
        st.session_state.pop(clave, None)
    st.rerun()


def requerir_login():
    cliente = obtener_cliente_sesion()

    if "usuario" in st.session_state and st.session_state.usuario is not None:
        return cliente, st.session_state.usuario

    st.title("Personal Atelier")
    st.caption("Iniciá sesión o creá tu cuenta para acceder a tu guardarropa")

    tab_login, tab_registro = st.tabs(["Iniciar sesión", "Crear cuenta"])

    with tab_login:
        with st.form("form_login"):
            email = st.text_input("Email")
            password = st.text_input("Contraseña", type="password")
            enviar = st.form_submit_button("Entrar")

        if enviar:
            if not email or not password:
                st.warning("Completá email y contraseña.")
            else:
                try:
                    res = cliente.auth.sign_in_with_password(
                        {"email": email.strip(), "password": password}
                    )
                    st.session_state.usuario = res.user
                    st.rerun()
                except Exception:
                    st.error("Email o contraseña incorrectos, o falta confirmar el correo.")

    with tab_registro:
        with st.form("form_registro"):
            nuevo_email = st.text_input("Email", key="reg_email")
            nueva_pass = st.text_input(
                "Contraseña (mínimo 6 caracteres)",
                type="password",
                key="reg_pass",
            )
            crear = st.form_submit_button("Crear cuenta")

        if crear:
            if not nuevo_email or len(nueva_pass) < 6:
                st.warning("Ingresá un email válido y una contraseña de al menos 6 caracteres.")
            else:
                try:
                    res = cliente.auth.sign_up(
                        {"email": nuevo_email.strip(), "password": nueva_pass}
                    )
                    if res.session and res.user:
                        st.session_state.usuario = res.user
                        st.rerun()
                    else:
                        st.success(
                            "Cuenta creada. Revisá tu casilla para confirmar el email y después iniciá sesión."
                        )
                except Exception as e:
                    st.error(f"No se pudo crear la cuenta: {e}")

    st.stop()
    