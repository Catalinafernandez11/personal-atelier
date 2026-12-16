from io import BytesIO
import os
import time
import uuid

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
import gc

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("Falta GEMINI_API_KEY en el archivo .env")

gemini_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=30000),
)

BUCKET = "placard"
MODELOS_VISION = [
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
CODIGOS_REINTENTO = (403, 404, 429, 500, 503, 504)
TAMANO_SALIDA = (900, 1200)
PROPORCION_3_4 = TAMANO_SALIDA[0] / TAMANO_SALIDA[1]
FONDO_NEUTRO = (242, 241, 238)

# --- BLOQUE 1 y 2: Recorte de fondo bajo demanda con u2netp ---
def _quitar_fondo_png(imagen_bytes):
    from rembg import new_session, remove

    sesion = new_session("u2netp")
    sin_fondo = remove(imagen_bytes, session=sesion)
    del sesion
    gc.collect()

    img = Image.open(BytesIO(sin_fondo)).convert("RGBA")
    salida = BytesIO()
    img.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


# --- BLOQUE 3: Guardar PNG transparente en Supabase ---
def subir_prenda(supabase_client, user_id, archivo_bytes, metadata=None, ya_procesada=False):
    metadata = metadata or {}

    if ya_procesada:
        imagen_base = archivo_bytes
    else:
        imagen = _abrir_imagen(archivo_bytes)
        imagen_base = _recortar_3_4(imagen)

    imagen_final = _quitar_fondo_png(imagen_base)
    foto_path = f"{user_id}/{uuid.uuid4()}.png"

    supabase_client.storage.from_(BUCKET).upload(
        path=foto_path,
        file=imagen_final,
        file_options={"content-type": "image/png"},
    )

    foto_url = supabase_client.storage.from_(BUCKET).get_public_url(foto_path)

    registro = {
        "user_id": user_id,
        "foto_url": foto_url,
        "foto_path": foto_path,
        "descripcion": metadata.get("descripcion", "Prenda sin descripcion"),
        "categoria": metadata.get("categoria", "parte_superior"),
        "colores": metadata.get("colores", []),
        "abrigo": metadata.get("abrigo", "ninguno"),
        "estilo": metadata.get("estilo", "casual"),
        "estado": "activa",
    }

    respuesta = supabase_client.table("prendas").insert(registro).execute()
    return respuesta.data[0] if respuesta.data else registro


def listar_prendas(supabase_client, user_id):
    respuesta = (
        supabase_client.table("prendas")
        .select("*")
        .eq("user_id", user_id)
        .execute()
    )
    return respuesta.data or []


def cambiar_estado_prenda(supabase_client, user_id, prenda_id, nuevo_estado):
    supabase_client.table("prendas").update({"estado": nuevo_estado}).eq(
        "id", prenda_id
    ).eq("user_id", user_id).execute()


def eliminar_prenda(supabase_client, user_id, prenda_id, foto_path):
    if foto_path:
        try:
            supabase_client.storage.from_(BUCKET).remove([foto_path])
        except Exception:
            pass

    supabase_client.table("prendas").delete().eq("id", prenda_id).eq(
        "user_id", user_id
    ).execute()