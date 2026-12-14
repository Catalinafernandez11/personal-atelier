from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image, ImageFilter
from rembg import new_session, remove

ANCHO_LIENZO = 1080
ALTO_LIENZO = 1440
COLOR_FONDO = (243, 240, 235, 255)
CARPETA_CACHE = Path(".cache_recortes")

_SESION_REMBG = None


def _obtener_sesion():
    global _SESION_REMBG
    if _SESION_REMBG is None:
        _SESION_REMBG = new_session()
    return _SESION_REMBG


def _descargar_imagen(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=20) as respuesta:
        return respuesta.read()


def obtener_recorte_transparente(prenda):
    CARPETA_CACHE.mkdir(exist_ok=True)
    prenda_id = str(prenda.get("id") or "temp")
    ruta_cache = CARPETA_CACHE / f"{prenda_id}.png"

    if ruta_cache.exists():
        return Image.open(ruta_cache).convert("RGBA")

    imagen_bytes = _descargar_imagen(prenda["foto_url"])
    recorte_bytes = remove(imagen_bytes, session=_obtener_sesion())
    recorte = Image.open(BytesIO(recorte_bytes)).convert("RGBA")

    bbox = recorte.getbbox()
    if bbox:
        recorte = recorte.crop(bbox)
    else:
        recorte = Image.open(BytesIO(imagen_bytes)).convert("RGBA")

    recorte.save(ruta_cache, format="PNG")
    return recorte


def _ajustar_a_caja(imagen, max_w, max_h):
    copia = imagen.copy()
    copia.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    return copia


def _agregar_sombra(imagen, offset=(8, 12), radio=14, opacidad=42):
    margen = radio * 2 + max(abs(offset[0]), abs(offset[1]))
    w, h = imagen.size
    capa = Image.new("RGBA", (w + margen * 2, h + margen * 2), (0, 0, 0, 0))

    alfa = imagen.getchannel("A")
    alfa_suave = alfa.point(lambda p: int(p * opacidad / 255))
    sombra = Image.new("RGBA", (w, h), (35, 30, 25, 0))
    sombra.putalpha(alfa_suave)

    capa_sombra = Image.new("RGBA", capa.size, (0, 0, 0, 0))
    capa_sombra.paste(sombra, (margen + offset[0], margen + offset[1]))
    capa_sombra = capa_sombra.filter(ImageFilter.GaussianBlur(radio))

    capa.alpha_composite(capa_sombra)
    capa.alpha_composite(imagen, dest=(margen, margen))
    return capa


def _definir_plantilla(prendas):
    categorias = {p.get("categoria") for p in prendas}
    tiene_entero = "cuerpo_entero" in categorias
    tiene_abrigo = "abrigo" in categorias

    if tiene_entero:
        return {
            "cuerpo_entero": [(490, 120, 530, 960)],
            "abrigo": [(60, 90, 470, 560)],
            "parte_superior": [(70, 100, 430, 460)],
            "parte_inferior": [(490, 520, 530, 840)],
            "calzado": [(80, 790, 420, 540)],
            "accesorio": [
                (370, 540, 270, 270),
                (760, 110, 250, 250),
                (620, 1020, 360, 340),
            ],
        }

    if tiene_abrigo:
        return {
            "abrigo": [(55, 70, 480, 490)],
            "parte_superior": [(560, 75, 445, 455)],
            "parte_inferior": [(495, 525, 535, 855)],
            "calzado": [(70, 915, 420, 455)],
            "accesorio": [
                (85, 555, 370, 345),
                (405, 435, 235, 235),
                (800, 250, 215, 215),
            ],
        }

    return {
        "parte_superior": [(60, 80, 455, 470)],
        "parte_inferior": [(500, 265, 530, 1105)],
        "calzado": [(70, 945, 430, 435)],
        "accesorio": [
            (75, 565, 385, 360),
            (535, 70, 380, 220),
            (410, 470, 235, 250),
        ],
    }


def _pegar_en_caja(lienzo, imagen, caja):
    x, y, max_w, max_h = caja
    ajustada = _ajustar_a_caja(imagen, max_w, max_h)
    con_sombra = _agregar_sombra(ajustada)

    px = x + (max_w - con_sombra.width) // 2
    py = y + (max_h - con_sombra.height) // 2

    px = max(0, min(ANCHO_LIENZO - con_sombra.width, px))
    py = max(0, min(ALTO_LIENZO - con_sombra.height, py))

    lienzo.alpha_composite(con_sombra, dest=(px, py))


def generar_collage(prendas):
    lienzo = Image.new("RGBA", (ANCHO_LIENZO, ALTO_LIENZO), COLOR_FONDO)
    if not prendas:
        salida = BytesIO()
        lienzo.convert("RGB").save(salida, format="PNG")
        return salida.getvalue()

    plantilla = _definir_plantilla(prendas)
    orden_capas = [
        "cuerpo_entero",
        "parte_inferior",
        "abrigo",
        "parte_superior",
        "calzado",
        "accesorio",
    ]
    cajas_extra = [
        (360, 620, 320, 320),
        (100, 600, 340, 340),
        (640, 980, 340, 340),
    ]

    indices_usados = {}
    extra_idx = 0

    prendas_ordenadas = sorted(
        prendas,
        key=lambda p: orden_capas.index(p.get("categoria"))
        if p.get("categoria") in orden_capas
        else len(orden_capas),
    )

    for prenda in prendas_ordenadas:
        categoria = prenda.get("categoria") or "accesorio"
        cajas = plantilla.get(categoria, [])
        usado = indices_usados.get(categoria, 0)

        if usado < len(cajas):
            caja = cajas[usado]
            indices_usados[categoria] = usado + 1
        else:
            caja = cajas_extra[extra_idx % len(cajas_extra)]
            extra_idx += 1

        try:
            recorte = obtener_recorte_transparente(prenda)
            _pegar_en_caja(lienzo, recorte, caja)
        except Exception:
            continue

    salida = BytesIO()
    lienzo.convert("RGB").save(salida, format="PNG")
    return salida.getvalue()
    
