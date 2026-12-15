from datetime import date, timedelta
from html import escape
import json
import streamlit as st
from auth import cerrar_sesion, requerir_login
from clima import buscar_ciudades, obtener_pronostico
from collage import generar_collage
from estilista import generar_propuesta
from placard import (
    analizar_foto,
    cambiar_estado_prenda,
    eliminar_prenda,
    listar_prendas,
    subir_prenda,
)

st.set_page_config(
    page_title="Personal Atelier",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _aplicar_estilos():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@400;500;600&family=DM+Sans:wght@400;500&display=swap');

        html, body, [class*="css"] {
            font-family: 'DM Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            color: #1C1917;
        }

        [data-testid="stHeader"] {
            background: transparent;
        }
        [data-testid="stDecoration"], #MainMenu, footer {
            display: none;
        }

        .block-container {
            padding-top: 1.6rem;
            padding-bottom: 3rem;
            max-width: 1180px;
        }

        .pa-title {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 2.35rem;
            font-weight: 500;
            letter-spacing: 0.16em;
            color: #1C1917;
            line-height: 1.05;
            margin: 0;
        }
        .pa-subtitle {
            font-size: 0.76rem;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            color: #78716C;
            margin-top: 0.35rem;
        }
        .pa-user-email {
            text-align: right;
            font-size: 0.8rem;
            color: #78716C;
            margin-bottom: 0.35rem;
        }

        .pa-card-heading {
            font-family: 'Cormorant Garamond', Georgia, serif;
            font-size: 1.45rem;
            font-weight: 500;
            color: #1C1917;
            margin: 0 0 0.75rem 0;
        }
        .pa-section-label {
            font-size: 0.72rem;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: #78716C;
            margin-bottom: 0.45rem;
        }
        .pa-note-box {
            background-color: #FAF8F5;
            border: 1px solid #E5E0D8;
            border-radius: 8px;
            padding: 1rem 1.15rem;
            font-size: 0.92rem;
            line-height: 1.6;
            color: #292524;
            margin-top: 0.6rem;
        }
        .pa-weather-strip {
            background-color: #FFFFFF;
            border: 1px solid #E5E0D8;
            border-radius: 8px;
            padding: 0.75rem 1.1rem;
            margin: 0.5rem 0 1.1rem 0;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.8rem;
        }
        .pa-weather-city {
            font-weight: 500;
            font-size: 0.95rem;
            color: #1C1917;
        }
        .pa-weather-meta {
            font-size: 0.82rem;
            color: #57534E;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 1.8rem;
            border-bottom: 1px solid #E5E0D8;
            margin-bottom: 1.35rem;
        }
        .stTabs [data-baseweb="tab"] {
            padding: 0.55rem 0.15rem;
            font-size: 0.88rem;
            letter-spacing: 0.04em;
            color: #78716C;
            background: transparent;
        }
        .stTabs [aria-selected="true"] {
            color: #1C1917 !important;
            font-weight: 500;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 8px;
            font-size: 0.82rem;
            letter-spacing: 0.05em;
            padding: 0.5rem 0.95rem;
            transition: all 0.15s ease;
        }
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {
            background-color: #1C1917;
            color: #FAF8F5;
            border: 1px solid #1C1917;
        }
        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover {
            background-color: #38332E;
            border-color: #38332E;
        }
        .stButton > button[kind="secondary"],
        .stFormSubmitButton > button[kind="secondary"] {
            background-color: #FFFFFF;
            color: #1C1917;
            border: 1px solid #D6D0C4;
        }
        .stButton > button[kind="secondary"]:hover,
        .stFormSubmitButton > button[kind="secondary"]:hover {
            background-color: #F3F0EB;
            border-color: #1C1917;
        }

        .stImage img {
            border-radius: 8px;
            background-color: #F3F0EB;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            border-color: #E5E0D8 !important;
            border-radius: 10px !important;
            background-color: #FFFFFF;
        }

        [data-testid="stMetric"] {
            background-color: #FFFFFF;
            padding: 0.75rem 0.95rem;
            border-radius: 8px;
            border: 1px solid #E5E0D8;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #78716C;
        }

        [data-testid="stExpander"] {
            border: 1px solid #E5E0D8;
            border-radius: 8px;
            background-color: #FFFFFF;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


_aplicar_estilos()

supabase_client, usuario = requerir_login()
user_id = usuario.id

ETIQUETAS_CATEGORIA = {
    "todas": "Todas las categorías",
    "parte_superior": "Partes superiores",
    "parte_inferior": "Partes inferiores",
    "cuerpo_entero": "Cuerpo entero",
    "abrigo": "Abrigos",
    "calzado": "Calzado",
    "accesorio": "Accesorios",
}

AJUSTES_RAPIDOS = [
    ("Más formal", "Hacé el look más formal y pulido manteniendo coherencia con el clima."),
    ("Más casual", "Hacé el look más casual y relajado manteniendo coherencia con el clima."),
    ("Para lluvia", "Adaptá el look para lluvia, priorizando abrigo y calzado adecuados."),
    ("Cambiar calzado", "Mantené la base del look pero cambiá el calzado por otra opción del placard."),
    ("Añadir abrigo", "Sumá o ajustá una prenda de abrigo acorde a este conjunto."),
    ("Ver accesorios", "Sumá o cambiá los accesorios para completar el conjunto."),
]


@st.cache_data(ttl=1800)
def _buscar_ciudades_cache(texto):
    return buscar_ciudades(texto)


@st.cache_data(ttl=1800)
def _obtener_pronostico_cache(lat, lon, inicio, fin):
    return obtener_pronostico(lat, lon, inicio, fin)


@st.cache_data(ttl=300)
def _listar_prendas_cache(_supabase_client, user_id):
    return listar_prendas(_supabase_client, user_id)


@st.cache_data(ttl=300)
def _listar_favoritos_cache(_supabase_client, user_id):
    resp = (
        _supabase_client.table("favoritos")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return resp.data or []


@st.cache_data(ttl=1800)
def _generar_collage_cache(prendas_json):
    prendas_lista = json.loads(prendas_json)
    return generar_collage(prendas_lista)


def _serializar_prendas_look(prendas_look):
    limpias = []
    for p in prendas_look or []:
        limpias.append(
            {
                "id": p.get("id"),
                "foto_url": p.get("foto_url"),
                "descripcion": p.get("descripcion"),
                "categoria": p.get("categoria"),
                "colores": p.get("colores") or [],
                "abrigo": p.get("abrigo"),
                "estilo": p.get("estilo"),
            }
        )
    return limpias


def _guardar_favorito(supabase_client, user_id, look, ciudad_label, nota):
    payload = {
        "user_id": user_id,
        "titulo": look.get("titulo") or f"Look en {ciudad_label}",
        "ciudad": ciudad_label,
        "nota": nota or "",
        "prendas": _serializar_prendas_look(look.get("prendas", [])),
    }
    supabase_client.table("favoritos").insert(payload).execute()
    _listar_favoritos_cache.clear()


def _eliminar_favorito(supabase_client, user_id, favorito_id):
    (
        supabase_client.table("favoritos")
        .delete()
        .eq("id", favorito_id)
        .eq("user_id", user_id)
        .execute()
    )
    _listar_favoritos_cache.clear()


if "pendientes" not in st.session_state:
    st.session_state.pendientes = None
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "aviso_placard" not in st.session_state:
    st.session_state.aviso_placard = None
if "aviso_favoritos" not in st.session_state:
    st.session_state.aviso_favoritos = None
if "estilista_looks" not in st.session_state:
    st.session_state.estilista_looks = []
if "estilista_valija" not in st.session_state:
    st.session_state.estilista_valija = []
if "estilista_chat" not in st.session_state:
    st.session_state.estilista_chat = []
if "estilista_contexto" not in st.session_state:
    st.session_state.estilista_contexto = None


def _ejecutar_estilista(prendas_activas, ciudad_label, dias_clima, instruccion, etiqueta_usuario):
    try:
        with st.spinner("Armando propuesta y componiendo collage..."):
            resultado = generar_propuesta(
                prendas_activas=prendas_activas,
                ciudad=ciudad_label,
                dias_clima=dias_clima,
                instruccion_usuario=instruccion,
                looks_actuales=st.session_state.estilista_looks or None,
                historial_chat=st.session_state.estilista_chat,
            )

            looks_con_imagen = []
            for look in resultado["looks"]:
                look_copy = dict(look)
                look_copy["collage_bytes"] = generar_collage(look["prendas"])
                looks_con_imagen.append(look_copy)

        st.session_state.estilista_looks = looks_con_imagen
        st.session_state.estilista_valija = resultado["valija"]
        if etiqueta_usuario:
            st.session_state.estilista_chat.append({"role": "user", "content": etiqueta_usuario})
        st.session_state.estilista_chat.append(
            {"role": "assistant", "content": resultado["mensaje_chat"]}
        )
        return True
    except Exception as error:
        st.error(f"No se pudo generar el look: {error}")
        return False


def _mostrar_tira_clima(ciudad_label, info_dia):
    if not info_dia:
        return
    lluvia = f"{info_dia['prob_lluvia']}%" if info_dia["prob_lluvia"] is not None else "Sin dato"
    st.markdown(
        f"""
        <div class="pa-weather-strip">
            <div class="pa-weather-city">{escape(str(ciudad_label))} · {escape(str(info_dia['fecha']))}</div>
            <div class="pa-weather-meta">
                Mañana {info_dia['manana']} °C &nbsp;·&nbsp;
                Tarde {info_dia['tarde']} °C &nbsp;·&nbsp;
                Noche {info_dia['noche']} °C &nbsp;·&nbsp;
                Lluvia {escape(lluvia)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _mostrar_collage_look(look, ciudad_label, clima_por_fecha, mostrar_clima=False):
    if mostrar_clima:
        _mostrar_tira_clima(ciudad_label, clima_por_fecha.get(look.get("fecha")))
    with st.container(border=True):
        st.image(look["collage_bytes"])


# --- Encabezado editorial ---
col_marca, col_cuenta = st.columns([3.2, 1.2])
with col_marca:
    st.markdown(
        """
        <div class="pa-title">PERSONAL ATELIER</div>
        <div class="pa-subtitle">Guardarropa digital y estilista diario</div>
        """,
        unsafe_allow_html=True,
    )
with col_cuenta:
    st.markdown(
        f'<div class="pa-user-email">{escape(str(usuario.email))}</div>',
        unsafe_allow_html=True,
    )
    if st.button("Cerrar sesión", use_container_width=True):
        cerrar_sesion()

st.write("")

prendas = _listar_prendas_cache(supabase_client, user_id)
prendas_activas = [p for p in prendas if p.get("estado") == "activa"]

tab_estilista, tab_placard, tab_favoritos, tab_shopper = st.tabs(
    ["Estilista", "Mi Placard", "Favoritos", "Personal Shopper"]
)

# --- 1. ESTILISTA ---
with tab_estilista:
    if not prendas_activas:
        st.info("Necesitás al menos una prenda activa en Mi Placard para armar looks.")
    else:
        col_ciudad, col_fechas = st.columns([1.4, 1])
        with col_ciudad:
            ciudad = st.text_input(
                "Ciudad",
                placeholder="Ej: Rosario, Buenos Aires, Carlos Paz",
            )

        hoy = date.today()
        with col_fechas:
            fechas = st.date_input(
                "Fecha (un día o rango de viaje)",
                value=(hoy, hoy),
                min_value=hoy,
                max_value=hoy + timedelta(days=14),
            )

        if ciudad:
            resultados = _buscar_ciudades_cache(ciudad)

            if not resultados:
                st.warning("No encontramos esa ciudad. Probá con otro nombre.")
            else:
                opciones = {}
                for item in resultados:
                    etiqueta = f"{item['name']} ({item.get('admin1', '-')}, {item.get('country', '-')})"
                    opciones[etiqueta] = item

                elegida = st.selectbox("Ubicación", list(opciones.keys()))
                lugar = opciones[elegida]

                if isinstance(fechas, tuple) and len(fechas) == 2:
                    inicio, fin = fechas
                elif isinstance(fechas, tuple) and len(fechas) == 1:
                    inicio = fin = fechas[0]
                else:
                    inicio = fin = fechas

                contexto_actual = (elegida, str(inicio), str(fin))
                if st.session_state.estilista_contexto != contexto_actual:
                    st.session_state.estilista_looks = []
                    st.session_state.estilista_valija = []
                    st.session_state.estilista_chat = []
                    st.session_state.aviso_favoritos = None
                    st.session_state.estilista_contexto = contexto_actual

                dias_clima = _obtener_pronostico_cache(
                    lugar["latitude"], lugar["longitude"], inicio, fin
                )
                clima_por_fecha = {d["fecha"]: d for d in dias_clima}

                if len(dias_clima) == 1:
                    _mostrar_tira_clima(elegida, dias_clima[0])

                if not st.session_state.estilista_looks:
                    with st.container(border=True):
                        st.markdown(
                            '<div class="pa-card-heading">Preparar propuesta</div>',
                            unsafe_allow_html=True,
                        )
                        plan_inicial = st.text_input(
                            "Contexto o planes del día (opcional)",
                            placeholder="Ej: oficina, almuerzo al aire libre, cena con amigas",
                        )
                        if st.button("ARMAR PROPUESTA", type="primary"):
                            ok = _ejecutar_estilista(
                                prendas_activas,
                                elegida,
                                dias_clima,
                                instruccion=plan_inicial.strip(),
                                etiqueta_usuario=plan_inicial.strip(),
                            )
                            if ok:
                                st.rerun()
                else:
                    looks = st.session_state.estilista_looks
                    valija = st.session_state.estilista_valija
                    ultima_nota = next(
                        (
                            m["content"]
                            for m in reversed(st.session_state.estilista_chat)
                            if m["role"] == "assistant"
                        ),
                        "",
                    )

                    col_look, col_panel = st.columns([1.2, 1], gap="large")

                    with col_look:
                        if len(looks) == 1 and not valija:
                            _mostrar_collage_look(looks[0], elegida, clima_por_fecha, mostrar_clima=False)
                        else:
                            titulos = [l["titulo"] for l in looks]
                            if valija:
                                titulos.append(f"Valija ({len(valija)})")

                            pestanas = st.tabs(titulos)
                            for idx, look in enumerate(looks):
                                with pestanas[idx]:
                                    _mostrar_collage_look(
                                        look, elegida, clima_por_fecha, mostrar_clima=True
                                    )

                            if valija:
                                with pestanas[-1]:
                                    cols_valija = st.columns(3)
                                    for idx, prenda in enumerate(valija):
                                        with cols_valija[idx % 3]:
                                            with st.container(border=True):
                                                st.image(prenda["foto_url"])
                                                st.caption(prenda.get("descripcion") or "")

                        st.write("")
                        col_otro, col_reset = st.columns(2)
                        if col_otro.button(
                            "PROBAR OTRO",
                            type="primary",
                            use_container_width=True,
                            key="btn_probar_otro",
                        ):
                            ok = _ejecutar_estilista(
                                prendas_activas,
                                elegida,
                                dias_clima,
                                instruccion="Probar otro: arma una alternativa diferente sin repetir la combinacion anterior.",
                                etiqueta_usuario="Probar otro",
                            )
                            if ok:
                                st.rerun()

                        if col_reset.button(
                            "EMPEZAR DE CERO",
                            use_container_width=True,
                            key="btn_empezar_cero",
                        ):
                            st.session_state.estilista_looks = []
                            st.session_state.estilista_valija = []
                            st.session_state.estilista_chat = []
                            st.session_state.aviso_favoritos = None
                            st.rerun()

                    with col_panel:
                        with st.container(border=True):
                            st.markdown(
                                '<div class="pa-card-heading">Ajustar propuesta</div>',
                                unsafe_allow_html=True,
                            )

                            for fila in (AJUSTES_RAPIDOS[:3], AJUSTES_RAPIDOS[3:]):
                                cols_aj = st.columns(3)
                                for idx_col, (etiqueta_btn, prompt_btn) in enumerate(fila):
                                    if cols_aj[idx_col].button(
                                        etiqueta_btn,
                                        use_container_width=True,
                                        key=f"ajuste_{etiqueta_btn}",
                                    ):
                                        ok = _ejecutar_estilista(
                                            prendas_activas,
                                            elegida,
                                            dias_clima,
                                            instruccion=prompt_btn,
                                            etiqueta_usuario=etiqueta_btn,
                                        )
                                        if ok:
                                            st.rerun()

                            st.write("")
                            with st.form("form_ajuste_estilista", clear_on_submit=True, border=False):
                                col_txt, col_send = st.columns([3.8, 1.2])
                                ajuste_libre = col_txt.text_input(
                                    "Ajuste personalizado",
                                    placeholder="Ej: hacerlo más formal, cambiar calzado...",
                                    label_visibility="collapsed",
                                )
                                enviado = col_send.form_submit_button(
                                    "Aplicar",
                                    type="primary",
                                    use_container_width=True,
                                )
                                if enviado and ajuste_libre.strip():
                                    ok = _ejecutar_estilista(
                                        prendas_activas,
                                        elegida,
                                        dias_clima,
                                        instruccion=ajuste_libre.strip(),
                                        etiqueta_usuario=ajuste_libre.strip(),
                                    )
                                    if ok:
                                        st.rerun()

                        st.write("")

                        look_a_guardar = looks[0]
                        if len(looks) > 1:
                            indices = list(range(len(looks)))
                            idx_elegido = st.selectbox(
                                "Look a guardar en favoritos",
                                options=indices,
                                format_func=lambda i: looks[i].get("titulo") or f"Día {i + 1}",
                                key="sel_look_fav",
                            )
                            look_a_guardar = looks[idx_elegido]

                        if st.button(
                            "GUARDAR EN FAVORITOS",
                            type="primary",
                            use_container_width=True,
                            key="btn_guardar_fav",
                        ):
                            try:
                                _guardar_favorito(
                                    supabase_client,
                                    user_id,
                                    look_a_guardar,
                                    elegida,
                                    ultima_nota,
                                )
                                st.session_state.aviso_favoritos = "Look guardado en Favoritos."
                                st.rerun()
                            except Exception as error:
                                st.error(f"No se pudo guardar en favoritos: {error}")

                        if st.session_state.aviso_favoritos:
                            st.success(st.session_state.aviso_favoritos)
                            st.session_state.aviso_favoritos = None

                        if ultima_nota:
                            st.write("")
                            st.markdown(
                                '<div class="pa-section-label">Nota del estilista</div>',
                                unsafe_allow_html=True,
                            )
                            nota_html = escape(ultima_nota).replace("\n", "<br>")
                            st.markdown(
                                f'<div class="pa-note-box">{nota_html}</div>',
                                unsafe_allow_html=True,
                            )

# --- 2. MI PLACARD ---
with tab_placard:
    if st.session_state.aviso_placard:
        st.success(st.session_state.aviso_placard)
        st.session_state.aviso_placard = None

    with st.expander(
        "Agregar prenda al placard",
        expanded=(not prendas and st.session_state.pendientes is None),
    ):
        archivo = st.file_uploader(
            "Subí una foto (una prenda suelta o un look completo)",
            type=["jpg", "jpeg", "png", "webp", "heic"],
            key=f"uploader_{st.session_state.uploader_key}",
        )

        if archivo is not None and st.session_state.pendientes is None:
            if st.button("Analizar foto", type="primary"):
                with st.spinner("Identificando prendas con IA..."):
                    detectadas = analizar_foto(archivo.getvalue())

                if not detectadas:
                    st.warning("No se detectaron prendas claras en la foto. Probá con otra imagen.")
                elif len(detectadas) == 1:
                    unica = detectadas[0]
                    with st.spinner("Recortando y guardando prenda..."):
                        subir_prenda(
                            supabase_client,
                            user_id,
                            unica["foto_bytes"],
                            metadata=unica,
                            ya_procesada=True,
                        )
                    _listar_prendas_cache.clear()
                    st.session_state.aviso_placard = f"Prenda guardada: {unica['descripcion']}"
                    st.session_state.uploader_key += 1
                    st.rerun()
                else:
                    st.session_state.pendientes = detectadas
                    st.rerun()

    if st.session_state.pendientes:
        st.subheader("Se detectaron varias prendas")
        st.caption("Tildá cuáles querés sumar a tu placard:")

        cols_sel = st.columns(4)
        seleccionadas = []
        for idx, item in enumerate(st.session_state.pendientes):
            with cols_sel[idx % 4]:
                with st.container(border=True):
                    st.image(item["foto_bytes"])
                    marcar = st.checkbox(item["descripcion"], key=f"sel_{idx}")
                    st.caption(f"{item['categoria']} · {item['abrigo']} · {item['estilo']}")
                    if marcar:
                        seleccionadas.append(item)

        col_ok, col_cancel = st.columns(2)
        if col_ok.button("Guardar seleccionadas", type="primary", use_container_width=True):
            if not seleccionadas:
                st.warning("Tildá al menos una prenda para guardar.")
            else:
                with st.spinner("Recortando y subiendo prendas seleccionadas..."):
                    for item in seleccionadas:
                        subir_prenda(
                            supabase_client,
                            user_id,
                            item["foto_bytes"],
                            metadata=item,
                            ya_procesada=True,
                        )
                _listar_prendas_cache.clear()
                st.session_state.pendientes = None
                st.session_state.aviso_placard = f"Se guardaron {len(seleccionadas)} prendas."
                st.session_state.uploader_key += 1
                st.rerun()

        if col_cancel.button("Cancelar", use_container_width=True):
            st.session_state.pendientes = None
            st.session_state.uploader_key += 1
            st.rerun()

    st.write("")

    if not prendas:
        st.info("Todavía no cargaste prendas. Subí la primera arriba.")
    else:
        col_cat, col_est, col_cnt = st.columns([2, 1.5, 1.5])
        with col_cat:
            filtro_cat = st.selectbox(
                "Categoría",
                options=list(ETIQUETAS_CATEGORIA.keys()),
                format_func=lambda k: ETIQUETAS_CATEGORIA[k],
                label_visibility="collapsed",
            )
        with col_est:
            filtro_estado = st.selectbox(
                "Estado",
                options=["todas", "activa", "pausada"],
                format_func=lambda e: {
                    "todas": "Activas y pausadas",
                    "activa": "Solo activas",
                    "pausada": "Solo pausadas",
                }[e],
                label_visibility="collapsed",
            )

        filtradas = [
            p
            for p in prendas
            if (filtro_cat == "todas" or p.get("categoria") == filtro_cat)
            and (filtro_estado == "todas" or p.get("estado") == filtro_estado)
        ]

        with col_cnt:
            st.markdown(
                f'<div style="text-align:right; padding-top:0.55rem; font-size:0.82rem; color:#78716C;">'
                f"{len(filtradas)} de {len(prendas)} prendas</div>",
                unsafe_allow_html=True,
            )

        st.write("")

        if not filtradas:
            st.caption("No hay prendas que coincidan con ese filtro.")
        else:
            cols = st.columns(4)
            for i, prenda in enumerate(filtradas):
                with cols[i % 4]:
                    with st.container(border=True):
                        st.image(prenda["foto_url"])
                        es_pausada = prenda["estado"] == "pausada"
                        titulo = prenda.get("descripcion") or "Sin etiqueta"
                        st.markdown(f"**{titulo}**")

                        colores = ", ".join(prenda.get("colores") or [])
                        detalles = [
                            ETIQUETAS_CATEGORIA.get(prenda.get("categoria"), prenda.get("categoria")),
                            prenda.get("estilo"),
                            colores or None,
                            "Pausada" if es_pausada else None,
                        ]
                        st.caption(" · ".join([d for d in detalles if d]))

                        col_a, col_b = st.columns(2)
                        etiqueta_estado = "Activar" if es_pausada else "Pausar"
                        nuevo_estado = "activa" if es_pausada else "pausada"

                        if col_a.button(
                            etiqueta_estado,
                            key=f"estado_{prenda['id']}",
                            use_container_width=True,
                        ):
                            cambiar_estado_prenda(
                                supabase_client, user_id, prenda["id"], nuevo_estado
                            )
                            _listar_prendas_cache.clear()
                            st.rerun()

                        if col_b.button(
                            "Eliminar",
                            key=f"borrar_{prenda['id']}",
                            use_container_width=True,
                        ):
                            eliminar_prenda(
                                supabase_client, user_id, prenda["id"], prenda["foto_path"]
                            )
                            _listar_prendas_cache.clear()
                            st.rerun()

# --- 3. FAVORITOS ---
with tab_favoritos:
    try:
        favoritos = _listar_favoritos_cache(supabase_client, user_id)
    except Exception as error:
        favoritos = []
        st.error(f"No se pudieron cargar tus favoritos: {error}")

    if not favoritos:
        st.info(
            "Todavía no guardaste looks. Cuando el estilista arme una combinación que quieras repetir, tocá GUARDAR EN FAVORITOS."
        )
    else:
        cols_fav = st.columns(2, gap="large")
        for idx, fav in enumerate(favoritos):
            with cols_fav[idx % 2]:
                with st.container(border=True):
                    prendas_fav = fav.get("prendas") or []
                    if prendas_fav:
                        try:
                            collage_fav = _generar_collage_cache(
                                json.dumps(prendas_fav, sort_keys=True)
                            )
                            st.image(collage_fav)
                        except Exception:
                            st.caption("No se pudo recomponer la imagen (alguna prenda fue eliminada).")

                    st.markdown(f"**{fav.get('titulo') or 'Look guardado'}**")
                    if fav.get("ciudad"):
                        st.caption(fav["ciudad"])

                    if fav.get("nota"):
                        nota_fav_html = escape(fav["nota"]).replace("\n", "<br>")
                        st.markdown(
                            f'<div class="pa-note-box">{nota_fav_html}</div>',
                            unsafe_allow_html=True,
                        )

                    st.write("")
                    if st.button(
                        "Quitar de favoritos",
                        key=f"borrar_fav_{fav['id']}",
                        use_container_width=True,
                    ):
                        _eliminar_favorito(supabase_client, user_id, fav["id"])
                        st.rerun()

# --- 4. PERSONAL SHOPPER (Base estructural) ---
with tab_shopper:
    with st.container(border=True):
        st.markdown(
            '<div class="pa-card-heading">Personal Shopper</div>',
            unsafe_allow_html=True,
        )
        st.write(
            "Esta sección analizará los huecos de tu guardarropa y evaluará nuevas compras contra tus prendas activas. "
            "La tabla wishlist ya está lista en Supabase para conectar el módulo shopper.py en la siguiente etapa."
        )

        st.write("")
        st.markdown(
            '<div class="pa-section-label">Resumen actual de tu placard activo</div>',
            unsafe_allow_html=True,
        )
        categorias_base = [k for k in ETIQUETAS_CATEGORIA if k != "todas"]
        conteo = {
            cat: sum(1 for p in prendas_activas if p.get("categoria") == cat)
            for cat in categorias_base
        }

        cols_res = st.columns(3)
        for idx, cat in enumerate(categorias_base):
            cols_res[idx % 3].metric(ETIQUETAS_CATEGORIA[cat], conteo[cat])
            