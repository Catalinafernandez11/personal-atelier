
from io import BytesIO
import os
import uuid

from dotenv import load_dotenv
from PIL import Image, ImageOps
from supabase import create_client

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Faltan SUPABASE_URL o SUPABASE_KEY en el archivo .env")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

BUCKET = "placard"
USER_ID_TEMP = "usuario_local"


def _convertir_a_webp(archivo_bytes):
    imagen = Image.open(BytesIO(archivo_bytes))
    imagen = ImageOps.exif_transpose(imagen)
    imagen.thumbnail((1200, 1200))
    if imagen.mode not in ("RGB", "RGBA"):
        imagen = imagen.convert("RGB")

    salida = BytesIO()
    imagen.save(salida, format="WEBP", quality=82)
    return salida.getvalue()


def subir_prenda(archivo_bytes, user_id=USER_ID_TEMP):
    imagen_webp = _convertir_a_webp(archivo_bytes)
    foto_path = f"{user_id}/{uuid.uuid4().hex}.webp"

    supabase.storage.from_(BUCKET).upload(
        path=foto_path,
        file=imagen_webp,
        file_options={"content-type": "image/webp"},
    )

    foto_url = supabase.storage.from_(BUCKET).get_public_url(foto_path)

    registro = {
        "user_id": user_id,
        "foto_url": foto_url,
        "foto_path": foto_path,
        "estado": "activa",
    }
    respuesta = supabase.table("prendas").insert(registro).execute()
    return respuesta.data[0]


def listar_prendas(user_id=USER_ID_TEMP):
    respuesta = (
        supabase.table("prendas")
        .select("*")
        .eq("user_id", user_id)
        .order("creado_en", desc=True)
        .execute()
    )
    return respuesta.data


def cambiar_estado_prenda(prenda_id, nuevo_estado, user_id=USER_ID_TEMP):
    (
        supabase.table("prendas")
        .update({"estado": nuevo_estado})
        .eq("id", prenda_id)
        .eq("user_id", user_id)
        .execute()
    )


def eliminar_prenda(prenda_id, foto_path, user_id=USER_ID_TEMP):
    supabase.storage.from_(BUCKET).remove([foto_path])
    (
        supabase.table("prendas")
        .delete()
        .eq("id", prenda_id)
        .eq("user_id", user_id)
        .execute()
    )