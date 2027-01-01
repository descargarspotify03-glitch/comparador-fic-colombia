#!/usr/bin/env python3
"""Descarga diaria de rentabilidades y valor de los FIC desde datos.gov.co (qhpu-8ixx).

Sin llamadas a IA: solo consultas SoQL, reintentos y archivos JSON.
Conserva el último dato válido si la API falla y deja un aviso en AVISOS.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from util import (  # noqa: E402
    CONFIG,
    DATA,
    DescargaError,
    asegurar_dir,
    escribir_json,
    http_get,
    leer_json,
    limpiar_texto,
    log,
    registrar_aviso,
    url_con_parametros,
)

API = "https://www.datos.gov.co/resource/qhpu-8ixx.json"
RENDIMIENTOS = DATA / "rendimientos"
ULTIMO = DATA / "ultimo.json"
ESTADO = DATA / "estado_diario.json"
CATALOGO = DATA / "catalogo.json"
CAMPOS = CONFIG / "campos.json"


def consulta(params: dict, timeout: int = 120) -> list:
    url = url_con_parametros(API, params)
    texto = http_get(url, timeout=timeout, intentos=3, espera=2.0, aceptar="application/json")
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise DescargaError(f"Respuesta JSON inválida de {url}: {exc}") from exc
    if not isinstance(datos, list):
        raise DescargaError(f"Formato inesperado de {url}")
    return datos


def fecha_max() -> str:
    filas = consulta({"$select": "max(fecha_corte) as max_fecha"}, timeout=60)
    valor = (filas[0].get("max_fecha") if filas else None) or ""
    if not valor:
        raise DescargaError("La API no devolvió fecha_corte máxima")
    return valor[:10]


def filas_por_fecha(fecha: str) -> list:
    """Descarga todas las filas de una fecha con paginación."""
    todas: list = []
    offset = 0
    limite = 1000
    while True:
        filas = consulta({
            "$where": f"fecha_corte='{fecha}T00:00:00.000'",
            "$order": "codigo_negocio,tipo_participacion",
            "$limit": str(limite),
            "$offset": str(offset),
        }, timeout=120)
        todas.extend(filas)
        if len(filas) < limite:
            break
        offset += limite
        if offset > 20000:
            raise DescargaError(f"Demasiadas filas para {fecha}")
    if not todas:
        raise DescargaError(f"La fecha {fecha} no tiene filas")
    return todas


def normalize(row: dict) -> dict:
    """Conserva todos los campos originales y elimina espacios dobles en textos."""
    out = {}
    for k, v in row.items():
        if k == "fecha_corte":
            out[k] = str(v)[:10]
        elif isinstance(v, str):
            out[k] = limpiar_texto(v)
        else:
            out[k] = v
    return out


def conteos_recientes(fecha_maxima: str, dias: int = 10) -> dict:
    desde = (fromisoformat(fecha_maxima) - timedelta(days=dias)).isoformat()
    filas = consulta({
        "$select": "fecha_corte,count(*) as filas",
        "$where": f"fecha_corte>='{desde}T00:00:00.000'",
        "$group": "fecha_corte",
        "$order": "fecha_corte",
        "$limit": "100",
    }, timeout=120)
    return {r["fecha_corte"][:10]: int(r["filas"]) for r in filas if r.get("fecha_corte")}


def fromisoformat(s: str):
    from datetime import date
    return date.fromisoformat(s)


def actualizar_catalogo(fecha_referencia: str) -> bool:
    """Actualiza el catálogo de entidades (todo el histórico) y fondos (últimos 12 meses)."""
    desde = (fromisoformat(fecha_referencia) - timedelta(days=365)).isoformat()
    try:
        entidades = consulta({
            "$select": "codigo_entidad,nombre_entidad,min(fecha_corte) as desde,max(fecha_corte) as hasta,count(*) as filas",
            "$group": "codigo_entidad,nombre_entidad",
            "$order": "nombre_entidad",
            "$limit": "1000",
        }, timeout=180)
        fondos = consulta({
            "$select": "codigo_entidad,nombre_entidad,codigo_negocio,nombre_patrimonio,min(fecha_corte) as desde,max(fecha_corte) as hasta",
            "$where": f"fecha_corte>='{desde}T00:00:00.000'",
            "$group": "codigo_entidad,nombre_entidad,codigo_negocio,nombre_patrimonio",
            "$order": "nombre_entidad,codigo_negocio",
            "$limit": "50000",
        }, timeout=120)
        catalogo = {
            "actualizado": __import__("util").ahora_iso(),
            "fuente": API,
            "ventana_fondos_desde": desde,
            "entidades": [normalize(e) for e in entidades],
            "fondos": [normalize(f) for f in fondos],
        }
        escribir_json(CATALOGO, catalogo)
        return True
    except (DescargaError, KeyError, ValueError) as exc:
        registrar_aviso("catalogo", API, f"No se pudo actualizar el catálogo: {exc}")
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--solo-ultima", action="store_true", help="Solo descarga la fecha más reciente")
    ap.add_argument("--dias-revision", type=int, default=10, help="Días hacia atrás a revisar por datos tardíos")
    args = ap.parse_args()

    asegurar_dir(RENDIMIENTOS)
    campos = leer_json(CAMPOS, {})
    esperados = {c["campo"] for c in campos.get("columnas", [])}
    estado_previo = leer_json(ESTADO, {})
    ultimo_valido = leer_json(ULTIMO, [])

    try:
        max_fecha = fecha_max()
        log(f"Fecha más reciente en la API: {max_fecha}")

        if args.solo_ultima:
            objetivos = {max_fecha: None}
        else:
            conteos = conteos_recientes(max_fecha, args.dias_revision)
            objetivos = {f: n for f, n in conteos.items() if f <= max_fecha}
            log(f"Fechas revisadas en los últimos {args.dias_revision} días: {len(objetivos)}")

        actualizadas = []
        for fecha, esperado in objetivos.items():
            archivo = RENDIMIENTOS / f"{fecha}.json"
            previo = leer_json(archivo, [])
            if previo and (esperado is None or len(previo) == esperado):
                continue
            filas = [normalize(r) for r in filas_por_fecha(fecha)]
            if esperados:
                desconocidas = set().union(*(set(r.keys()) for r in filas)) - esperados
                if desconocidas:
                    log(f"La API agregó columnas nuevas: {sorted(desconocidas)}", "AVISO")
            escribir_json(archivo, filas)
            actualizadas.append({"fecha": fecha, "filas": len(filas)})
            log(f"Guardado {archivo.name} con {len(filas)} filas")

        if not actualizadas and not ultimo_valido:
            raise DescargaError("No hay ningún dato válido descargado todavía")

        if actualizadas:
            fecha_publicar = max(a["fecha"] for a in actualizadas)
            snapshot = leer_json(RENDIMIENTOS / f"{fecha_publicar}.json", [])
            if snapshot:
                escribir_json(ULTIMO, snapshot)
        elif not ultimo_valido:
            snapshot = leer_json(RENDIMIENTOS / f"{max_fecha}.json", [])
            if not snapshot:
                raise DescargaError(f"Falta el archivo de {max_fecha} y no hay dato válido previo")
            escribir_json(ULTIMO, snapshot)

        actualizar_catalogo(max_fecha)

        estado = {
            "actualizado": __import__("util").ahora_iso(),
            "fecha_api": max_fecha,
            "fecha_publicada": (leer_json(ESTADO, {}).get("fecha_publicada")
                                if not actualizadas else max(a["fecha"] for a in actualizadas)),
            "filas_publicadas": len(leer_json(ULTIMO, [])),
            "actualizadas": actualizadas,
            "ejecucion_anterior": estado_previo.get("actualizado"),
            "estado": "ok",
        }
        if not estado["fecha_publicada"]:
            estado["fecha_publicada"] = max_fecha
        escribir_json(ESTADO, estado)
        log(f"Descarga diaria OK. Fecha publicada: {estado['fecha_publicada']}, filas: {estado['filas_publicadas']}")
        return 0
    except (DescargaError, OSError, ValueError) as exc:
        registrar_aviso("descarga_diaria", API, str(exc))
        log("Se conserva el último dato válido.", "AVISO")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
