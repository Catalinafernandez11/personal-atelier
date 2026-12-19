import json
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel, Field

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("Falta GEMINI_API_KEY en el archivo .env")

gemini_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=45000),
)

MODELOS_ESTILISTA = [
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
CODIGOS_REINTENTO = (403, 404, 429, 500, 503, 504)

ORDEN_CATEGORIAS = [
    "cuerpo_entero",
    "parte_superior",
    "parte_inferior",
    "abrigo",
    "calzado",
    "accesorio",
]


class LookGenerado(BaseModel):
    titulo: str = Field(
        description="Etiqueta corta de navegacion (ej: 'Look del dia', 'Sabado 14' o 'Opcion noche 1'). Sin explicaciones."
    )
    tipo: str = Field(
        description="Exactamente 'dia' o 'noche'"
    )
    fecha: str | None = Field(
        default=None,
        description="Fecha en formato YYYY-MM-DD si corresponde a un dia puntual, o null si es una opcion general de noche."
    )
    prenda_ids: list[str] = Field(
        description="Lista de IDs exactos de prendas activas seleccionadas para este outfit."
    )


class RespuestaEstilista(BaseModel):
    mensaje_chat: str = Field(
        description="Confirmacion ultra breve de 1 sola oracion (ej: 'Listo, cambie el calzado por las botas negras.'). Sin justificaciones ni listas."
    )
    looks: list[LookGenerado] = Field(
        description="1 look para un solo dia, o 1 look de dia por cada fecha mas opciones de noche para un rango."
    )


def _serializar_inventario(prendas_activas):
    inventario = []
    for p in prendas_activas:
        inventario.append({
            "id": str(p["id"]),
            "categoria": p.get("categoria"),
            "descripcion": p.get("descripcion"),
            "colores": p.get("colores") or [],
            "abrigo": p.get("abrigo"),
            "estilo": p.get("estilo"),
        })
    return inventario


def _hidratar_looks(looks_modelo, mapa_prendas):
    looks_limpios = []
    for look in looks_modelo:
        prendas_validas = []
        vistos = set()
        for pid in look.prenda_ids:
            pid_str = str(pid)
            if pid_str in mapa_prendas and pid_str not in vistos:
                prendas_validas.append(mapa_prendas[pid_str])
                vistos.add(pid_str)

        if prendas_validas:
            looks_limpios.append({
                "titulo": look.titulo,
                "tipo": look.tipo if look.tipo in ("dia", "noche") else "dia",
                "fecha": look.fecha,
                "prenda_ids": [str(p["id"]) for p in prendas_validas],
                "prendas": prendas_validas,
            })
    return looks_limpios


def obtener_valija(looks_hidratados):
    unicas = {}
    for look in looks_hidratados:
        for prenda in look.get("prendas", []):
            pid = str(prenda["id"])
            if pid not in unicas:
                unicas[pid] = prenda

    return sorted(
        unicas.values(),
        key=lambda p: ORDEN_CATEGORIAS.index(p.get("categoria"))
        if p.get("categoria") in ORDEN_CATEGORIAS
        else len(ORDEN_CATEGORIAS),
    )


def generar_propuesta(
    prendas_activas,
    ciudad,
    dias_clima,
    instruccion_usuario="",
    looks_actuales=None,
    historial_chat=None,
):
    if not prendas_activas:
        raise ValueError("No hay prendas activas en tu placard para armar un look.")

    mapa_prendas = {str(p["id"]): p for p in prendas_activas}
    inventario = _serializar_inventario(prendas_activas)
    es_rango = len(dias_clima) > 1

    resumen_actual = None
    if looks_actuales:
        resumen_actual = [
            {
                "titulo": l["titulo"],
                "tipo": l["tipo"],
                "fecha": l.get("fecha"),
                "prenda_ids": l["prenda_ids"],
                "prendas_resumen": [
                    f"{p['id']}: {p.get('descripcion')} ({p.get('categoria')})"
                    for p in l.get("prendas", [])
                ],
            }
            for l in looks_actuales
        ]

    ultimos_mensajes = (historial_chat or [])[-6:]

    contexto = {
        "ciudad": ciudad,
        "es_rango_de_dias": es_rango,
        "pronostico": dias_clima,
        "plan_o_pedido_actual": instruccion_usuario.strip() or "Arma la mejor propuesta para el clima y las fechas indicadas.",
        "looks_actuales": resumen_actual,
        "historial_reciente": ultimos_mensajes,
        "inventario_disponible": inventario,
    }

    prompt_sistema = (
        "Sos el motor de estilismo de Personal Atelier. Tu tarea es armar outfits usando "
        "EXCLUSIVAMENTE los IDs exactos presentes en 'inventario_disponible'.\n\n"
        "REGLAS ESTRICTAS:\n"
        "1. Cantidad de salidas:\n"
        "   - Si 'es_rango_de_dias' es false (1 solo dia): devolve EXACTAMENTE 1 look.\n"
        "   - Si 'es_rango_de_dias' es true (varios dias): devolve 1 look de tipo 'dia' por cada fecha del pronostico, "
        "mas 1 o 2 looks de tipo 'noche' adaptados al plan (si el usuario especifica cuantas noches sale, respeta esa cantidad).\n"
        "   - En rangos de varios dias, prioriza reutilizar calzado, abrigos, carteras y prendas base para que la valija sea practica y compacta.\n"
        "2. Resolucion con inventario real:\n"
        "   - Nunca inventes IDs ni rechaces armar un look porque falte una categoria. Elegi siempre la mejor combinacion posible con lo disponible.\n"
        "   - Estructura logica por look: usa 'cuerpo_entero' O ('parte_superior' + 'parte_inferior'). Suma 'abrigo' si el clima o la noche lo requieren, "
        "'calzado' si hay disponible y hasta 2 o 3 'accesorio' que eleven el conjunto.\n"
        "3. Criterio editorial:\n"
        "   - Balancea proporciones y volumenes, cuida la armonia de colores/texturas y adapta las capas a las temperaturas de manana, tarde y noche (y lluvia).\n"
        "   - Evita caer en el combo mas basico o predecible si hay una combinacion mas interesante y coherente en el inventario.\n"
        "4. Swaps y ajustes desde el chat:\n"
        "   - Si 'looks_actuales' no es null y el usuario pide cambiar una prenda puntual (ej: otro calzado, otro abrigo, cambiar solo el sabado), "
        "mantene intactos los demas looks y el resto de las prendas no mencionadas, reemplazando unicamente lo pedido.\n"
        "   - Si el usuario pide 'probar otro' o una alternativa nueva, cambia las piezas principales para no repetir el mismo look anterior.\n"
        "5. Tono de 'mensaje_chat':\n"
        "   - Una sola oracion corta y directa en espanol rioplatense confirmando lo armado o el cambio hecho. "
        "Sin emojis, sin listas y sin explicar teoria de moda."
    )

    respuesta = None
    ultimo_error = None

    for modelo in MODELOS_ESTILISTA:
        try:
            respuesta = gemini_client.models.generate_content(
                model=modelo,
                contents=[
                    prompt_sistema,
                    "Contexto y datos en JSON:\n" + json.dumps(contexto, ensure_ascii=False),
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=RespuestaEstilista,
                ),
            )
            print(f"[estilista] OK con {modelo}")
            break
        except APIError as err:
            print(f"[estilista] {modelo} fallo ({err.code}): {err.message}")
            if err.code in CODIGOS_REINTENTO:
                ultimo_error = err
                time.sleep(1)
                continue
            raise
        except Exception as err:
            if isinstance(err, TimeoutError) or "timeout" in type(err).__name__.lower():
                print(f"[estilista] {modelo} timeout")
                ultimo_error = err
                continue
            raise

    if respuesta is None:
        raise RuntimeError(
            f"No respondio ninguno de los {len(MODELOS_ESTILISTA)} modelos de Gemini. Ultimo error: {ultimo_error}"
        ) from ultimo_error

    datos = respuesta.parsed or RespuestaEstilista.model_validate_json(respuesta.text)
    looks_hidratados = _hidratar_looks(datos.looks, mapa_prendas)

    return {
        "mensaje_chat": datos.mensaje_chat,
        "looks": looks_hidratados,
        "valija": obtener_valija(looks_hidratados) if es_rango else [],
    }