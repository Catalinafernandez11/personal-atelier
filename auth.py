import os
from urllib.parse import unquote

import streamlit as st
from dotenv import load_dotenv
from streamlit_cookies_controller import CookieController
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Faltan SUPABASE_URL o SUPABASE_KEY en el archivo .env")

# --- BLOQUE 1: Constantes de la cookie ---
COOKIE_SESION = "pa_sesion"
DURACION_COOKIE = 60 * 60 * 24 * 14  # 14 dias en segundos


def obtener_cliente_sesion():
    if "supabase_client" not in st.session_state:
        st.session_state.supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return st.session_state.supabase_client


# --- BLOQUE 2: Escritura y borrado diferido de la cookie ---
def _procesar_accion_cookie():
    accion = st.session_state.pop("_accion_cookie", None)
    if not accion:
        return

    tipo, valor = accion
    controller = CookieController()

    if tipo == "guardar" and valor:
        controller.set(
            COOKIE_SESION,
            valor,
            max_age=DURACION_COOKIE,
            same_site="lax",
        )
    elif tipo == "borrar":
        controller.set(
            COOKIE_SESION,
            "",
            max_age=0,
            same_site="lax",
        )


# --- BLOQUE 3: Lectura y restauracion automatica al refrescar ---
def _leer_tokens_cookie():
    if st.session_state.get("_ignorar_cookie"):
        return None, None

    try:
        crudo = st.context.cookies.get(COOKIE_SESION)
    except Exception:
        return None, None

    if not crudo:
        return None, None

    limpio = unquote(str(crudo)).strip('"')
    if "~" not in limpio:
        return None, None

    access_token, refresh_token = limpio.split("~", 1)
    if not access_token or not refresh_token:
        return None, None

    return access_token, refresh_token


def _intentar_restaurar_sesion(cliente):
    access_token, refresh_token = _leer_tokens_cookie()
    if not access_token or not refresh_token:
        return False

    try:
        res = cliente.auth.set_session(access_token, refresh_token)
        if res and res.user:
            st.session_state.usuario = res.user
            if res.session:
                nuevo_valor = f"{res.session.access_token}~{res.session.refresh_token}"
                if nuevo_valor != f"{access_token}~{refresh_token}":
                    st.session_state._accion_cookie = ("guardar", nuevo_valor)
            return True
    except Exception:
        st.session_state._ignorar_cookie = True
        st.session_state._accion_cookie = ("borrar", None)

    return False


# --- BLOQUE 4: Cierre de sesion, login y registro ---
def cerrar_sesion():
    cliente = obtener_cliente_sesion()
    try:
        cliente.auth.sign_out()
    except Exception:
        pass
    for clave in ("supabase_client", "usuario", "pendientes", "aviso_placard"):
        st.session_state.pop(clave, None)
    st.session_state._ignorar_cookie = True
    st.session_state._accion_cookie = ("borrar", None)
    st.rerun()


def requerir_login():
    cliente = obtener_cliente_sesion()

    if "usuario" not in st.session_state or st.session_state.usuario is None:
        _intentar_restaurar_sesion(cliente)

    _procesar_accion_cookie()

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
                    st.session_state.pop("_ignorar_cookie", None)
                    if res.session:
                        st.session_state._accion_cookie = (
                            "guardar",
                            f"{res.session.access_token}~{res.session.refresh_token}",
                        )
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
                        st.session_state.pop("_ignorar_cookie", None)
                        st.session_state._accion_cookie = (
                            "guardar",
                            f"{res.session.access_token}~{res.session.refresh_token}",
                        )
                        st.rerun()
                    else:
                        st.success(
                            "Cuenta creada. Revisá tu casilla para confirmar el email y después iniciá sesión."
                        )
                except Exception as e:
                    st.error(f"No se pudo crear la cuenta: {e}")

    st.stop()
    