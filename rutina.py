from datetime import date, datetime, timedelta, timezone
from clima import buscar_ciudades, obtener_pronostico
from estilista import generar_propuesta

DIAS_HABILES = [
    (0, "Lunes"),
    (1, "Martes"),
    (2, "Miércoles"),
    (3, "Jueves"),
    (4, "Viernes"),
]

NOMBRES_DIA = dict(DIAS_HABILES)


def serializar_prendas_look(prendas_look):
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


def obtener_fechas_semana(fecha_base=None, semanas_adelante=0):
    hoy = fecha_base or date.today()
    if hoy.weekday() >= 5:
        lunes = hoy + timedelta(days=7 - hoy.weekday())
    else:
        lunes = hoy - timedelta(days=hoy.weekday())
    lunes = lunes + timedelta(days=7 * semanas_adelante)
    return [lunes + timedelta(days=i) for i in range(5)]


def obtener_rutina(supabase_client, user_id):
    resp = (
        supabase_client.table("rutina_semanal")
        .select("*")
        .eq("user_id", user_id)
        .order("dia_semana")
        .execute()
    )
    por_dia = {row["dia_semana"]: row for row in (resp.data or [])}

    rutina = {}
    for dia_num, _ in DIAS_HABILES:
        row = por_dia.get(dia_num, {})
        rutina[dia_num] = {
            "dia_semana": dia_num,
            "ciudad": row.get("ciudad", "") or "",
            "actividad": row.get("actividad", "") or "",
            "lugar": row.get("lugar", "") or "",
            "activo": row.get("activo", True),
        }
    return rutina


def detectar_ciudad_habitual(rutina_por_dia):
    ciudades = [
        (item.get("ciudad") or "").strip()
        for item in rutina_por_dia.values()
        if (item.get("ciudad") or "").strip()
    ]
    if not ciudades:
        return ""
    return max(set(ciudades), key=ciudades.count)


def guardar_rutina(supabase_client, user_id, filas_dias):
    ahora = datetime.now(timezone.utc).isoformat()
    payload = []
    for item in filas_dias:
        payload.append(
            {
                "user_id": user_id,
                "dia_semana": int(item["dia_semana"]),
                "ciudad": (item.get("ciudad") or "").strip(),
                "actividad": (item.get("actividad") or "").strip(),
                "lugar": (item.get("lugar") or "").strip(),
                "activo": bool(item.get("activo", True)),
                "updated_at": ahora,
            }
        )
    supabase_client.table("rutina_semanal").upsert(
        payload, on_conflict="user_id,dia_semana"
    ).execute()


def listar_looks_programados(supabase_client, user_id, fecha_inicio, fecha_fin):
    inicio_iso = fecha_inicio.isoformat() if isinstance(fecha_inicio, date) else str(fecha_inicio)
    fin_iso = fecha_fin.isoformat() if isinstance(fecha_fin, date) else str(fecha_fin)
    resp = (
        supabase_client.table("looks_programados")
        .select("*")
        .eq("user_id", user_id)
        .gte("fecha", inicio_iso)
        .lte("fecha", fin_iso)
        .order("fecha")
        .execute()
    )
    return resp.data or []


def guardar_look_programado(
    supabase_client, user_id, fecha, ciudad, actividad, lugar, titulo, nota, prendas
):
    fecha_iso = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
    payload = {
        "user_id": user_id,
        "fecha": fecha_iso,
        "ciudad": ciudad or "",
        "actividad": actividad or "",
        "lugar": lugar or "",
        "titulo": titulo or f"Look del {fecha_iso}",
        "nota": nota or "",
        "prendas": serializar_prendas_look(prendas),
    }
    supabase_client.table("looks_programados").upsert(
        payload, on_conflict="user_id,fecha"
    ).execute()
    return payload


def eliminar_look_programado(supabase_client, user_id, fecha):
    fecha_iso = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
    (
        supabase_client.table("looks_programados")
        .delete()
        .eq("user_id", user_id)
        .eq("fecha", fecha_iso)
        .execute()
    )


def _resolver_ciudad(ciudad_texto, cache_ciudades):
    clave = ciudad_texto.strip().lower()
    if clave in cache_ciudades:
        return cache_ciudades[clave]

    resultados = buscar_ciudades(ciudad_texto.strip())
    if not resultados:
        raise ValueError(f"No se encontró la ciudad '{ciudad_texto}'. Revisá cómo está escrita.")

    lugar = resultados[0]
    etiqueta = f"{lugar['name']} ({lugar.get('admin1', '-')}, {lugar.get('country', '-')})"
    resuelto = (etiqueta, lugar["latitude"], lugar["longitude"])
    cache_ciudades[clave] = resuelto
    return resuelto


def _armar_instruccion_dia(fecha, actividad, lugar, resumen_semana=None, instruccion_extra=""):
    nombre_dia = NOMBRES_DIA.get(fecha.weekday(), "")
    partes = [f"Armá un outfit adaptado para el {nombre_dia} {fecha.strftime('%d/%m')}."]

    if actividad and lugar:
        partes.append(f"Actividad del día: {actividad}. Lugar: {lugar}.")
    elif actividad:
        partes.append(f"Actividad del día: {actividad}.")
    elif lugar:
        partes.append(f"Lugar: {lugar}.")
    else:
        partes.append("Jornada habitual de semana.")

    if resumen_semana:
        previos = "; ".join(resumen_semana)
        partes.append(
            f"Para dar variedad a la semana, evitá repetir exactamente estas combinaciones ya programadas: {previos}."
        )

    if instruccion_extra:
        partes.append(instruccion_extra)

    return " ".join(partes)


def programar_dia(
    supabase_client,
    user_id,
    fecha,
    item_rutina,
    prendas_activas,
    ciudad_habitual="",
    cache_ciudades=None,
    resumen_semana=None,
    look_anterior=None,
    instruccion_extra="",
):
    if not prendas_activas:
        raise ValueError("Necesitás al menos una prenda activa en Mi Placard para programar looks.")

    ciudad_texto = (item_rutina.get("ciudad") or "").strip() or ciudad_habitual.strip()
    if not ciudad_texto:
        raise ValueError("Indicá una ciudad habitual o una ciudad para ese día antes de programar.")

    cache = cache_ciudades if cache_ciudades is not None else {}
    ciudad_label, lat, lon = _resolver_ciudad(ciudad_texto, cache)
    dias_clima = obtener_pronostico(lat, lon, fecha, fecha)

    actividad = (item_rutina.get("actividad") or "").strip()
    lugar = (item_rutina.get("lugar") or "").strip()

    instruccion = _armar_instruccion_dia(
        fecha=fecha,
        actividad=actividad,
        lugar=lugar,
        resumen_semana=resumen_semana,
        instruccion_extra=instruccion_extra,
    )

    looks_actuales = None
    if look_anterior:
        prendas_ant = look_anterior.get("prendas") or []
        looks_actuales = [
            {
                "titulo": look_anterior.get("titulo") or "",
                "tipo": "dia",
                "fecha": look_anterior.get("fecha") or fecha.isoformat(),
                "prenda_ids": [
                    str(p["id"]) for p in prendas_ant if p.get("id") is not None
                ],
                "prendas": prendas_ant,
            }
        ]

    resultado = generar_propuesta(
        prendas_activas=prendas_activas,
        ciudad=ciudad_label,
        dias_clima=dias_clima,
        instruccion_usuario=instruccion,
        looks_actuales=looks_actuales,
        historial_chat=[],
    )

    looks_devueltos = resultado.get("looks") or []
    if not looks_devueltos:
        raise ValueError("El estilista no devolvió una combinación válida para este día.")

    look = looks_devueltos[0]
    nombre_dia = NOMBRES_DIA.get(fecha.weekday(), "")
    titulo_default = f"{nombre_dia} {fecha.strftime('%d/%m')}"
    if actividad:
        titulo_default = f"{titulo_default} · {actividad}"

    return guardar_look_programado(
        supabase_client=supabase_client,
        user_id=user_id,
        fecha=fecha,
        ciudad=ciudad_label,
        actividad=actividad,
        lugar=lugar,
        titulo=titulo_default,
        nota=resultado.get("mensaje_chat") or "",
        prendas=look.get("prendas") or [],
    )


def programar_semana(
    supabase_client,
    user_id,
    fechas_semana,
    rutina_por_dia,
    prendas_activas,
    ciudad_habitual="",
):
    hoy = date.today()
    cache_ciudades = {}
    resumen_semana = []
    generados = []
    errores = []

    for fecha in fechas_semana:
        if fecha < hoy:
            continue

        item = rutina_por_dia.get(fecha.weekday(), {})
        if not item.get("activo", True):
            continue

        try:
            guardado = programar_dia(
                supabase_client=supabase_client,
                user_id=user_id,
                fecha=fecha,
                item_rutina=item,
                prendas_activas=prendas_activas,
                ciudad_habitual=ciudad_habitual,
                cache_ciudades=cache_ciudades,
                resumen_semana=resumen_semana,
            )
            generados.append(guardado)
            descripciones = [
                p.get("descripcion")
                for p in guardado.get("prendas", [])
                if p.get("descripcion")
            ]
            if descripciones:
                nombre_dia = NOMBRES_DIA.get(fecha.weekday(), "")
                resumen_semana.append(f"{nombre_dia} ({', '.join(descripciones)})")
        except Exception as error:
            nombre_dia = NOMBRES_DIA.get(fecha.weekday(), str(fecha))
            errores.append(f"{nombre_dia} {fecha.strftime('%d/%m')}: {error}")

    return generados, errores

