import gc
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
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
CODIGOS_REINTENTO = (403, 404, 429, 500, 503, 504)
TAMANO_SALIDA = (600, 800)
PROPORCION_3_4 = TAMANO_SALIDA[0] / TAMANO_SALIDA[1]
FONDO_NEUTRO = (242, 241, 238)


def _quitar_fondo_png(imagen_bytes):
    from rembg import new_session, remove

    sesion = new_session("u2netp")
    try:
        sin_fondo = remove(imagen_bytes, session=sesion)
    finally:
        del sesion
        gc.collect()

    img = Image.open(BytesIO(sin_fondo)).convert("RGBA")
    salida = BytesIO()
    img.save(salida, format="PNG", compress_level=1)
    return salida.getvalue()


class PrendaDetectada(BaseModel):
    descripcion: str = Field(
        description="Nombre corto y claro de la prenda en espanol (ej: 'Campera de cuero marron', 'Jean recto azul')."
    )
    categoria: str = Field(
        description="Una de: 'cuerpo_entero', 'parte_superior', 'parte_inferior', 'abrigo', 'calzado', 'accesorio'."
    )
    colores: list[str] = Field(
        description="Lista de 1 a 3 colores principales de la prenda en espanol."
    )
    abrigo: str = Field(
        description="Nivel termico: 'ninguno', 'liviano', 'medio' o 'pesado'."
    )
    estilo: str = Field(
        description="Estilo principal: 'casual', 'urbano', 'clasico', 'formal', 'noche' o 'deportivo'."
    )
    box_2d: list[int] = Field(
        description="Coordenadas normalizadas [ymin, xmin, ymax, xmax] de 0 a 1000 que enmarcan la prenda."
    )


class ResultadoAnalisis(BaseModel):
    prendas: list[PrendaDetectada] = Field(
        default_factory=list,
        description="Lista de prendas visibles y claras detectadas en la imagen.",
    )


def _abrir_imagen(archivo_bytes):
    imagen = Image.open(BytesIO(archivo_bytes))
    imagen = ImageOps.exif_transpose(imagen)
    return imagen.convert("RGB")


def _recortar_3_4(imagen, box_2d=None):
    ancho, alto = imagen.size
    recorte = imagen

    if box_2d and len(box_2d) == 4:
        ymin, xmin, ymax, xmax = box_2d
        if ymax > ymin and xmax > xmin:
            top = max(0, int((ymin / 1000) * alto))
            left = max(0, int((xmin / 1000) * ancho))
            bottom = min(alto, int((ymax / 1000) * alto))
            right = min(ancho, int((xmax / 1000) * ancho))

            margen_x = int((right - left) * 0.04)
            margen_y = int((bottom - top) * 0.04)

            left = max(0, left - margen_x)
            top = max(0, top - margen_y)
            right = min(ancho, right + margen_x)
            bottom = min(alto, bottom + margen_y)

            if right > left and bottom > top:
                recorte = imagen.crop((left, top, right, bottom))

    w, h = recorte.size
    proporcion_actual = w / h

    if proporcion_actual > PROPORCION_3_4:
        nuevo_w = w
        nuevo_h = int(round(w / PROPORCION_3_4))
    else:
        nuevo_h = h
        nuevo_w = int(round(h * PROPORCION_3_4))

    lienzo = Image.new("RGB", (nuevo_w, nuevo_h), FONDO_NEUTRO)
    offset_x = (nuevo_w - w) // 2
    offset_y = (nuevo_h - h) // 2
    lienzo.paste(recorte, (offset_x, offset_y))

    final = lienzo.resize(TAMANO_SALIDA, Image.Resampling.LANCZOS)
    salida = BytesIO()
    final.save(salida, format="WEBP", quality=85)
    return salida.getvalue()


def analizar_foto(archivo_bytes):
    imagen = _abrir_imagen(archivo_bytes)
    imagen_analisis = imagen.copy()
    imagen_analisis.thumbnail((768, 768), Image.Resampling.LANCZOS)
    buf_analisis = BytesIO()
    imagen_analisis.save(buf_analisis, format="JPEG", quality=80)
    parte_imagen = types.Part.from_bytes(
        data=buf_analisis.getvalue(),
        mime_type="image/jpeg",
    )

    prompt = (
        "Analiza esta imagen de ropa (puede ser una prenda suelta o un outfit puesto). "
        "Identifica cada prenda o accesorio relevante visible y devolve sus metadatos junto con su "
        "recuadro 'box_2d' [ymin, xmin, ymax, xmax] en escala de 0 a 1000. "
        "Usa unicamente estas categorias exactas: 'cuerpo_entero', 'parte_superior', "
        "'parte_inferior', 'abrigo', 'calzado', 'accesorio'."
    )

    respuesta = None
    ultimo_error = None

    for modelo in MODELOS_VISION:
        try:
            respuesta = gemini_client.models.generate_content(
                model=modelo,
                contents=[prompt, parte_imagen],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ResultadoAnalisis,
                ),
            )
            print(f"[placard] OK con {modelo}")
            break
        except APIError as err:
            print(f"[placard] {modelo} fallo ({err.code}): {err.message}")
            if err.code in CODIGOS_REINTENTO:
                ultimo_error = err
                time.sleep(1)
                continue
            raise
        except Exception as err:
            if isinstance(err, TimeoutError) or "timeout" in type(err).__name__.lower():
                print(f"[placard] {modelo} timeout")
                ultimo_error = err
                continue
            raise

    if respuesta is None:
        raise RuntimeError(
            f"No respondio ninguno de los {len(MODELOS_VISION)} modelos de Gemini. Ultimo error: {ultimo_error}"
        ) from ultimo_error

    datos = respuesta.parsed or ResultadoAnalisis.model_validate_json(respuesta.text)

    detectadas = []
    for item in datos.prendas:
        foto_bytes = _recortar_3_4(imagen, item.box_2d)
        detectadas.append(
            {
                "foto_bytes": foto_bytes,
                "descripcion": item.descripcion,
                "categoria": item.categoria,
                "colores": item.colores,
                "abrigo": item.abrigo,
                "estilo": item.estilo,
            }
        )

    return detectadas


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