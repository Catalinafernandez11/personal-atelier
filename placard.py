from io import BytesIO
import os
import uuid

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from supabase import create_client

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Faltan SUPABASE_URL o SUPABASE_KEY en el archivo .env")
if not GEMINI_API_KEY:
    raise ValueError("Falta GEMINI_API_KEY en el archivo .env")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
gemini_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=45000),
)

BUCKET = "placard"
USER_ID_TEMP = "usuario_local"
MODELO_VISION = "gemini-3.5-flash-lite"
TAMANO_SALIDA = (900, 1200)
PROPORCION_3_4 = TAMANO_SALIDA[0] / TAMANO_SALIDA[1]
FONDO_NEUTRO = (242, 241, 238)


class PrendaDetectada(BaseModel):
    categoria: str = Field(
        description="Una de: parte_superior, parte_inferior, cuerpo_entero, abrigo, calzado, accesorio"
    )
    descripcion: str = Field(
        description="Descripcion breve y especifica en espanol (ej: pollera mini negra a cuadros con botones, cardigan negro con flecos)"
    )
    colores: list[str] = Field(
        description="Lista de 1 a 3 colores principales en espanol en minuscula"
    )
    abrigo: str = Field(
        description="Nivel termico exacto: ligero, medio o abrigado"
    )
    estilo: str = Field(
        description="Estilo principal: casual, formal, deportivo, elegante o fiesta"
    )
    box_2d: list[int] = Field(
        description="Coordenadas de la prenda [y_min, x_min, y_max, x_max] normalizadas de 0 a 1000"
    )


class AnalisisFoto(BaseModel):
    prendas: list[PrendaDetectada]


def _abrir_imagen(archivo_bytes):
    imagen = Image.open(BytesIO(archivo_bytes))
    imagen = ImageOps.exif_transpose(imagen)
    if imagen.mode == "RGBA":
        fondo = Image.new("RGB", imagen.size, FONDO_NEUTRO)
        fondo.paste(imagen, mask=imagen.split()[3])
        imagen = fondo
    elif imagen.mode != "RGB":
        imagen = imagen.convert("RGB")
    imagen.thumbnail((1600, 1600))
    return imagen


def _imagen_a_webp(imagen):
    salida = BytesIO()
    imagen.save(salida, format="WEBP", quality=82)
    return salida.getvalue()


def _recortar_en_3_4(imagen, box_2d, forzar_recorte=True):
    ancho, alto = imagen.size

    if not box_2d or len(box_2d) != 4:
        return ImageOps.pad(
            imagen, TAMANO_SALIDA, method=Image.Resampling.LANCZOS, color=FONDO_NEUTRO
        )

    y_min, x_min, y_max, x_max = box_2d
    area_relativa = max(0, y_max - y_min) * max(0, x_max - x_min)

    if not forzar_recorte and area_relativa >= 650000:
        return ImageOps.pad(
            imagen, TAMANO_SALIDA, method=Image.Resampling.LANCZOS, color=FONDO_NEUTRO
        )

    margen = 25
    y_min = max(0, min(1000, y_min - margen))
    x_min = max(0, min(1000, x_min - margen))
    y_max = max(0, min(1000, y_max + margen))
    x_max = max(0, min(1000, x_max + margen))

    x1 = x_min / 1000 * ancho
    y1 = y_min / 1000 * alto
    x2 = x_max / 1000 * ancho
    y2 = y_max / 1000 * alto

    bw = x2 - x1
    bh = y2 - y1
    if bw <= 20 or bh <= 20:
        return ImageOps.pad(
            imagen, TAMANO_SALIDA, method=Image.Resampling.LANCZOS, color=FONDO_NEUTRO
        )

    cx = (x1 + x2) / 2
    cy = (y1 + y2) / 2

    if bw / bh < PROPORCION_3_4:
        objetivo_w = bh * PROPORCION_3_4
        objetivo_h = bh
    else:
        objetivo_w = bw
        objetivo_h = bw / PROPORCION_3_4

    nx1 = cx - objetivo_w / 2
    nx2 = cx + objetivo_w / 2
    ny1 = cy - objetivo_h / 2
    ny2 = cy + objetivo_h / 2

    if objetivo_w <= ancho:
        if nx1 < 0:
            nx2 -= nx1
            nx1 = 0
        elif nx2 > ancho:
            nx1 -= nx2 - ancho
            nx2 = ancho

    if objetivo_h <= alto:
        if ny1 < 0:
            ny2 -= ny1
            ny1 = 0
        elif ny2 > alto:
            ny1 -= ny2 - alto
            ny2 = alto

    recorte = imagen.crop((
        max(0, int(round(nx1))),
        max(0, int(round(ny1))),
        min(ancho, int(round(nx2))),
        min(alto, int(round(ny2))),
    ))

    return ImageOps.pad(
        recorte, TAMANO_SALIDA, method=Image.Resampling.LANCZOS, color=FONDO_NEUTRO
    )



def analizar_foto(archivo_bytes):
    imagen = _abrir_imagen(archivo_bytes)

    imagen_ia = imagen.copy()
    imagen_ia.thumbnail((800, 800))
    buffer_jpg = BytesIO()
    imagen_ia.save(buffer_jpg, format="JPEG", quality=80)

    parte_imagen = types.Part.from_bytes(
        data=buffer_jpg.getvalue(),
        mime_type="image/jpeg",
    )

    prompt = (
        "Analiza esta foto de ropa y detecta cada prenda de vestir, calzado o accesorio "
        "principal claramente visible (por ejemplo: remera, top, camisa, sweater, cardigan, "
        "blazer, campera, jean, pantalon, pollera, vestido, zapatillas, botas, cartera). "
        "Ignora el fondo, muebles, celular o partes del cuerpo. "
        "Para cada prenda devolve sus atributos en espanol y su cuadro delimitador exacto "
        "box_2d en formato [y_min, x_min, y_max, x_max] normalizado de 0 a 1000."
    )

    respuesta = gemini_client.models.generate_content(
        model=MODELO_VISION,
        contents=[parte_imagen, prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AnalisisFoto,
        ),
    )

    analisis = respuesta.parsed or AnalisisFoto.model_validate_json(respuesta.text)
    es_multiple = len(analisis.prendas) > 1
    resultados = []

    for prenda in analisis.prendas:
        recorte = _recortar_en_3_4(imagen, prenda.box_2d, forzar_recorte=es_multiple)
        resultados.append({
            "categoria": prenda.categoria,
            "descripcion": prenda.descripcion,
            "colores": prenda.colores,
            "abrigo": prenda.abrigo,
            "estilo": prenda.estilo,
            "foto_bytes": _imagen_a_webp(recorte),
        })

    return resultados

def subir_prenda(archivo_bytes, metadata=None, user_id=USER_ID_TEMP, ya_procesada=False):
    if ya_procesada:
        imagen_webp = archivo_bytes
    else:
        imagen = _abrir_imagen(archivo_bytes)
        imagen = ImageOps.pad(
            imagen, TAMANO_SALIDA, method=Image.Resampling.LANCZOS, color=FONDO_NEUTRO
        )
        imagen_webp = _imagen_a_webp(imagen)

    foto_path = f"{user_id}/{uuid.uuid4().hex}.webp"

    supabase.storage.from_(BUCKET).upload(
        path=foto_path,
        file=imagen_webp,
        file_options={"content-type": "image/webp"},
    )

    foto_url = supabase.storage.from_(BUCKET).get_public_url(foto_path)
    meta = metadata or {}

    registro = {
        "user_id": user_id,
        "foto_url": foto_url,
        "foto_path": foto_path,
        "categoria": meta.get("categoria"),
        "descripcion": meta.get("descripcion"),
        "colores": meta.get("colores", []),
        "abrigo": meta.get("abrigo"),
        "estilo": meta.get("estilo"),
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