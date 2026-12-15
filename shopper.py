import io
import json
import os
import re
from PIL import Image

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _obtener_api_key():
    for nombre in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        valor = os.getenv(nombre)
        if valor:
            return valor.strip()

    try:
        import streamlit as st

        for nombre in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            if nombre in st.secrets:
                return str(st.secrets[nombre]).strip()
    except Exception:
        pass

    raise RuntimeError(
        "No se encontró GEMINI_API_KEY ni GOOGLE_API_KEY en el entorno o en secrets."
    )


def _preparar_imagen_jpeg(imagen_bytes):
    if not imagen_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(imagen_bytes))
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail((1024, 1024))
        salida = io.BytesIO()
        img.save(salida, format="JPEG", quality=85)
        return salida.getvalue()
    except Exception:
        return imagen_bytes


def _extraer_json(texto):
    limpio = (texto or "").strip()
    limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"\s*```$", "", limpio)

    try:
        return json.loads(limpio)
    except json.JSONDecodeError:
        inicio = limpio.find("{")
        fin = limpio.rfind("}")
        if inicio != -1 and fin != -1 and fin > inicio:
            return json.loads(limpio[inicio : fin + 1])
        raise ValueError("La IA no devolvió un formato JSON válido.")


MODELOS_GEMINI = (
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
)


def _llamar_gemini(prompt, imagen_bytes=None):
    api_key = _obtener_api_key()
    modelos_candidatos = []
    modelo_env = os.getenv("GEMINI_MODEL")
    if modelo_env:
        modelos_candidatos.append(modelo_env.strip())
    for candidato in MODELOS_GEMINI:
        if candidato not in modelos_candidatos:
            modelos_candidatos.append(candidato)

    imagen_lista = _preparar_imagen_jpeg(imagen_bytes) if imagen_bytes else None
    errores = []

    # Intento 1: SDK nuevo (google-genai)
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        contenidos = [prompt]
        if imagen_lista:
            contenidos.append(
                types.Part.from_bytes(data=imagen_lista, mime_type="image/jpeg")
            )

        for modelo in modelos_candidatos:
            try:
                respuesta = client.models.generate_content(
                    model=modelo,
                    contents=contenidos,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.3,
                    ),
                )
                return respuesta.text
            except Exception as error:
                errores.append(f"{modelo}: {error}")
        raise RuntimeError(" | ".join(errores))
    except ImportError:
        pass

    # Intento 2: SDK clásico (google-generativeai)
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    contenidos = [prompt]
    if imagen_lista:
        contenidos.append(Image.open(io.BytesIO(imagen_lista)))

    for modelo in modelos_candidatos:
        try:
            model = genai_legacy.GenerativeModel(modelo)
            respuesta = model.generate_content(contenidos)
            return respuesta.text
        except Exception as error:
            errores.append(f"{modelo}: {error}")
    raise RuntimeError(" | ".join(errores))

def _formatear_placard(prendas_activas):
    lineas = []
    for p in prendas_activas:
        colores = ", ".join(p.get("colores") or []) or "sin especificar"
        lineas.append(
            f"- ID: {p.get('id')} | Descripción: {p.get('descripcion') or 'sin descripción'} "
            f"| Categoría: {p.get('categoria') or '-'} | Colores: {colores} "
            f"| Abrigo: {p.get('abrigo') or '-'} | Estilo: {p.get('estilo') or '-'}"
        )
    return "\n".join(lineas)


def evaluar_compra(prendas_activas, imagen_bytes=None, descripcion_usuario=""):
    if not prendas_activas:
        raise ValueError(
            "Necesitás al menos una prenda activa en Mi Placard para evaluar una compra."
        )

    descripcion_limpia = (descripcion_usuario or "").strip()
    if not imagen_bytes and not descripcion_limpia:
        raise ValueError("Subí una foto o escribí una descripción de la prenda a evaluar.")

    catalogo_texto = _formatear_placard(prendas_activas)
    nota_usuario = (
        descripcion_limpia
        if descripcion_limpia
        else "No se agregó texto; analizá la prenda principal visible en la imagen."
    )

    prompt = f"""Sos una personal shopper y estilista honesta, directa y práctica. Hablás en español rioplatense (vos), sin emoticones y sin adornos innecesarios.

Tu tarea es evaluar si a la usuaria le conviene comprar una prenda nueva mirando ÚNICAMENTE su placard actual.

REGLA OBLIGATORIA DE LOS 3 OUTFITS:
- Para que una prenda sirva, tiene que poder armar AL MENOS 3 outfits completos, genuinamente usables y distintos entre sí combinándola con prendas de su placard actual.
- Cada outfit debe variar realmente (no vale repetir el mismo conjunto cambiando solo un detalle menor o un accesorio).
- NO fuerces ni inventes combinaciones malas para llegar a 3. Si con el placard actual solo salen 0, 1 o 2 looks reales que cierren bien, entonces la prenda NO sirve y el veredicto DEBE ser "NO_CONVIENE".
- Si logra armar 3 o más looks reales, incluí al menos 3 (máximo 4) en "looks_posibles". En ese caso puede ser "SI_CONVIENE", o "CON_RESERVAS" / "NO_CONVIENE" si tiene una contra importante (por ejemplo, repite algo casi igual que ya tiene).

PRENDA QUE ESTÁ EVALUANDO COMPRAR:
{nota_usuario}
{"(Se adjunta foto de la prenda a evaluar.)" if imagen_bytes else ""}

PLACARD ACTUAL ACTIVO DE LA USUARIA:
{catalogo_texto}

Respondé EXCLUSIVAMENTE con un objeto JSON válido con esta estructura exacta:
{{
  "veredicto": "SI_CONVIENE" | "CON_RESERVAS" | "NO_CONVIENE",
  "titular": "Frase corta y directa (ej: 'Sí, la vas a usar: armás al menos 3 looks' o 'No te sirve: no llegás a armar 3 looks reales').",
  "resumen": "Explicación clara de 2 a 4 oraciones evaluando compatibilidad de colores, estilo, versatilidad y si suma algo nuevo o repite prendas.",
  "alertas": ["Lista corta de advertencias puntuales si las hay; lista vacía si no hay contras relevantes."],
  "looks_posibles": [
    {{
      "titulo": "Nombre corto del look (ej: 'Facultad relajado')",
      "descripcion": "Una oración explicando cómo combinar la prenda nueva con esas prendas del placard.",
      "ids_prendas": ["ID exacto de prenda del placard", "otro ID exacto"]
    }}
  ],
  "similares_en_placard_ids": ["IDs exactos de prendas que ya tiene y cumplen una función muy parecida a la nueva, o lista vacía."]
}}

Reglas estrictas:
- Usá ÚNICAMENTE IDs exactos presentes en el PLACARD ACTUAL ACTIVO. Nunca inventes IDs.
- Incluí en cada look todas las prendas necesarias del placard para completar el outfit (parte superior/inferior, calzado, abrigo si corresponde).
- Si no llega a 3 looks reales, devolvé "veredicto": "NO_CONVIENE", explicalo directo y dejá en "looks_posibles" solo los 0, 1 o 2 looks que sí cierren.
- No uses emojis ni emoticones en ningún campo.
"""

    texto_respuesta = _llamar_gemini(prompt, imagen_bytes=imagen_bytes)
    datos = _extraer_json(texto_respuesta)

    por_id = {str(p.get("id")): p for p in prendas_activas}

    veredicto = str(datos.get("veredicto") or "CON_RESERVAS").strip().upper()
    if veredicto not in ("SI_CONVIENE", "CON_RESERVAS", "NO_CONVIENE"):
        veredicto = "CON_RESERVAS"

    looks_validos = []
    combinaciones_vistas = set()
    for look in datos.get("looks_posibles") or []:
        ids = look.get("ids_prendas") or []
        prendas_match = []
        vistos = set()
        for pid in ids:
            clave = str(pid)
            if clave in por_id and clave not in vistos:
                prendas_match.append(por_id[clave])
                vistos.add(clave)

        if not prendas_match:
            continue

        firma = frozenset(vistos)
        if firma in combinaciones_vistas:
            continue
        combinaciones_vistas.add(firma)

        looks_validos.append(
            {
                "titulo": (look.get("titulo") or "Combinación posible").strip(),
                "descripcion": (look.get("descripcion") or "").strip(),
                "prendas": prendas_match,
            }
        )

    similares = []
    vistos_sim = set()
    for pid in datos.get("similares_en_placard_ids") or []:
        clave = str(pid)
        if clave in por_id and clave not in vistos_sim:
            similares.append(por_id[clave])
            vistos_sim.add(clave)

    alertas = [
        str(a).strip() for a in (datos.get("alertas") or []) if str(a).strip()
    ]
    titular = (datos.get("titular") or "Evaluación lista").strip()

    # Candado de seguridad: si no llega a 3 looks reales y distintos, no conviene
    if len(looks_validos) < 3:
        veredicto_previo = veredicto
        veredicto = "NO_CONVIENE"
        if veredicto_previo != "NO_CONVIENE":
            palabra = "look" if len(looks_validos) == 1 else "looks"
            titular = f"No te sirve: solo arma {len(looks_validos)} {palabra} con tu placard"
        alerta_regla = (
            f"No cumple el mínimo de 3 outfits distintos "
            f"(se pudieron armar {len(looks_validos)} con tus prendas activas)."
        )
        if alerta_regla not in alertas:
            alertas.insert(0, alerta_regla)

    return {
        "veredicto": veredicto,
        "titular": titular,
        "resumen": (datos.get("resumen") or "").strip(),
        "alertas": alertas,
        "looks_posibles": looks_validos,
        "similares_en_placard": similares,
    }
