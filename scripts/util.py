"""Utilidades comunes: descargas con reintento, archivos JSON atómicos y avisos."""
from __future__ import annotations

import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
CONFIG = RAIZ / "config"
AVISOS_PATH = DATA / "avisos.json"
AVISOS_MD = RAIZ / "AVISOS.md"


class DescargaError(Exception):
    """Error de red o HTTP tras agotar los reintentos."""


class LecturaError(Exception):
    """Error al leer o interpretar un archivo descargado."""


def ahora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hoy_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def log(mensaje: str, nivel: str = "INFO") -> None:
    print(f"[{ahora_iso()}] {nivel}: {mensaje}", file=sys.stderr, flush=True)


def asegurar_dir(ruta: Path) -> None:
    ruta.mkdir(parents=True, exist_ok=True)


def leer_json(ruta: Path, defecto=None):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return defecto


def escribir_json(ruta: Path, datos) -> None:
    asegurar_dir(ruta.parent)
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")
    os.replace(tmp, ruta)


def url_con_parametros(base: str, parametros: dict) -> str:
    return base + ("&" if "?" in base else "?") + urllib.parse.urlencode(parametros)


def http_get(
    url: str,
    *,
    intentos: int = 3,
    espera: float = 2.0,
    timeout: int = 45,
    binario: bool = False,
    aceptar: str | None = None,
) -> bytes | str:
    """Descarga con reintentos exponenciales. Lanza DescargaError si todo falla."""
    cabeceras = {
        "User-Agent": "comparador-fic-colombia/1.0 (datos publicos; GitHub Actions)",
        "Accept": aceptar or ("*/*" if binario else "application/json, text/html;q=0.9, */*;q=0.8"),
    }
    ultimo: Exception | None = None
    for n in range(1, intentos + 1):
        try:
            req = urllib.request.Request(url, headers=cabeceras)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                contenido = resp.read()
                if binario:
                    return contenido
                return contenido.decode("utf-8", errors="replace")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
            ultimo = exc
            code = getattr(exc, "code", None)
            if code and 400 <= code < 500 and code not in (408, 429):
                break  # no tiene sentido reintentar un 404/403
            if n < intentos:
                delay = espera * (2 ** (n - 1)) + random.uniform(0, 0.8)
                log(f"Reintento {n}/{intentos-1} en {delay:.1f}s para {url[:120]} ({exc})", "AVISO")
                time.sleep(delay)
    raise DescargaError(f"No se pudo descargar {url}: {ultimo}")


def registrar_aviso(tipo: str, origen: str, detalle: str, accion: str = "se conservó el último dato válido") -> dict:
    """Guarda un aviso legible y estructurado para avisar al dueño del sitio."""
    avisos = leer_json(AVISOS_PATH, [])
    entrada = {
        "fecha": ahora_iso(),
        "tipo": tipo,
        "origen": origen,
        "detalle": detalle,
        "accion": accion,
    }
    avisos.insert(0, entrada)
    escribir_json(AVISOS_PATH, avisos[:100])
    try:
        asegurar_dir(AVISOS_MD.parent)
        lineas = [f"- **{entrada['fecha']}** | `{tipo}` | {origen} | {detalle} | {accion}"]
        previo = AVISOS_MD.read_text(encoding="utf-8") if AVISOS_MD.exists() else "# Avisos de ejecución\n\n"
        if "Registro de fallas y reintentos agotados." not in previo:
            previo = "# Avisos de ejecución\n\nRegistro de fallas y reintentos agotados.\n\n"
        AVISOS_MD.write_text(previo.rstrip() + "\n" + "\n".join(lineas) + "\n", encoding="utf-8")
    except OSError as exc:
        log(f"No se pudo escribir AVISOS.md: {exc}", "AVISO")
    log(f"{tipo} en {origen}: {detalle} -> {accion}", "AVISO")
    return entrada


def limpiar_texto(valor) -> str:
    if valor is None:
        return ""
    return " ".join(str(valor).replace("\xa0", " ").split()).strip()


def a_float(valor):
    """Convierte texto numérico colombiano a float, o None si no es legible."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    s = limpiar_texto(valor)
    if not s or s.lower() in ("sin dato", "n/a", "na", "no aplica", "-", "--"):
        return None
    s = s.replace("%", "").replace("E.A.", "").replace("e.a.", "").strip()
    # 1.234,56 -> 1234.56 ; 12,5 -> 12.5
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None
