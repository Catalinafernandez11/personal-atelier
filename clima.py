from datetime import date
import requests

#funcion para acceder a la API y locacion
def buscar_ciudades(nombre): #parametro de entrada: String 
    url = "https://geocoding-api.open-meteo.com/v1/search" #API para acceder a la informacion en la web de OPEN-METEO
    parametros = {
        "name": nombre,
        "count": 5,
        "language": "es",
        "format": "json",
    } 

    respuesta = requests.get(url, params=parametros, timeout=10)
    respuesta.raise_for_status()
    datos = respuesta.json()
    return datos.get("results", [])   

#Accediendo al pronostico
def obtener_pronostico(latitud, longitud, fecha_inicio=None, fecha_fin=None):
    hoy = date.today().isoformat()
    inicio = fecha_inicio.isoformat() if hasattr(fecha_inicio, "isoformat") else (fecha_inicio or hoy)
    fin = fecha_fin.isoformat() if hasattr(fecha_fin, "isoformat") else (fecha_fin or inicio)

    url = "https://api.open-meteo.com/v1/forecast"
    parametros = {
        "latitude": latitud,
        "longitude": longitud,
        "hourly": "temperature_2m,apparent_temperature",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "start_date": inicio,
        "end_date": fin,
    }
    respuesta = requests.get(url, params=parametros, timeout=10)
    respuesta.raise_for_status()
    datos = respuesta.json()

    horas = datos["hourly"]
    diario = datos["daily"]
    pronostico = []

    for i, fecha in enumerate(diario["time"]):
        base = i * 24
        pronostico.append({
            "fecha": fecha,
            "manana": horas["temperature_2m"][base + 9],
            "tarde": horas["temperature_2m"][base + 15],
            "noche": horas["temperature_2m"][base + 21],
            "sensacion_tarde": horas["apparent_temperature"][base + 15],
            "temp_min": diario["temperature_2m_min"][i],
            "temp_max": diario["temperature_2m_max"][i],
            "prob_lluvia": diario["precipitation_probability_max"][i],
        })

    return pronostico

    