#!/usr/bin/env python3
"""Descarga mensual de fichas técnicas oficiales y extracción de campos.

Avanza por tandas de 5 administradoras (--tanda N) para poder probar cada
tanda antes de continuar. Sin IA: HTTP + extracción determinista de texto.
Guarda SIEMPRE el enlace y la fecha de cada dato; si algo no se puede leer,
marca 'sin dato' y, si falla la descarga/lectura, conserva el último dato válido.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from util import (  # noqa: E402
    CONFIG,
    DATA,
    DescargaError,
    asegurar_dir,
    escribir_json,
    leer_json,
    limpiar_texto,
    log,
    registrar_aviso,
)
from extraer_ficha import CAMPOS, SIN_DATO, extraer_campos, texto_pdf  # noqa: E402

ADMIN_JSON = CONFIG / "administradoras.json"
FICHAS_DIR = DATA / "fichas"
CACHE_PDFS = DATA / "cache_pdfs"
ESTADO_FICHAS = DATA / "estado_fichas.json"

UA_NAVEGADOR = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

RELEVANTE = re.compile(r"ficha|t[eé]cnica|informaci[oó]n|fic\b|fondo|/documents/|/files/|\.pdf($|\?)", re.I)
NO_FICHA = re.compile(r"estado[s]?\s+financiero|balance|prospecto|reglamento|contrato|pol[ií]tica|manual|informe\s+de\s+gesti[oó]n", re.I)


def es_pdf(contenido: bytes, cabecera: str = "") -> bool:
    return contenido[:4] == b"%PDF" or "application/pdf" in cabecera.lower()


def descargar(url: str, binario: bool = True, navegador: bool = False) -> tuple[bytes | str, str]:
    """Descarga con reintento. Devuelve (contenido, content-type)."""
    from urllib.request import Request, urlopen
    from urllib.error import URLError, HTTPError
    import random, time

    headers = {
        "User-Agent": UA_NAVEGADOR if navegador else "comparador-fic-colombia/1.0 (datos publicos; GitHub Actions)",
        "Accept": "*/*",
        "Accept-Language": "es-CO,es;q=0.9,en;q=0.5",
    }
    ultimo = None
    for n in range(1, 4):
        try:
            with urlopen(Request(url, headers=headers), timeout=45) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            ultimo = exc
            code = getattr(exc, "code", None)
            if code and 400 <= code < 500 and code not in (408, 429):
                break
            if n < 3:
                time.sleep(2 ** n + random.uniform(0, 0.5))
    raise DescargaError(f"{url}: {ultimo}")


def extraer_enlaces(html: str, base: str) -> list[str]:
    enlaces = []
    for m in re.finditer(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", html, re.I | re.S):
        href = limpiar_texto(m.group(1))
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        abs_url = urllib.parse.urljoin(base, href)
        if abs_url.startswith(("http://", "https://")):
            enlaces.append(abs_url)
    # Quitar fragmentos y duplicados preservando orden
    vistos = set()
    out = []
    for u in enlaces:
        u = u.split("#")[0]
        if u not in vistos:
            vistos.add(u)
            out.append(u)
    return out


def texto_del_enlace(html: str, url: str) -> str:
    idx = html.find(url)
    if idx < 0:
        idx = html.find(urllib.parse.quote(url, safe=":/?&=%.-_"))
    if idx < 0:
        return ""
    return limpiar_texto(re.sub(r"<[^>]+>", " ", html[max(0, idx - 400):idx + 120]))[:200]


def descubrir_pdfs(admin: dict, max_pdfs: int = 30) -> list[dict]:
    """Descubre enlaces a fichas en las páginas configuradas + pdfs_directos."""
    candidatos: dict[str, str] = {}
    for url in admin.get("pdfs_directos", []) or []:
        candidatos[url] = "pdf_directo"
    navegador = bool(admin.get("user_agent_navegador", False))
    paginas = admin.get("paginas_fichas", []) or []
    for pagina in paginas:
        try:
            html, ctype = descargar(pagina, binario=False, navegador=navegador)
            if "pdf" in ctype.lower():
                candidatos[pagina] = "pdf_directo"
                continue
            html = html.decode("utf-8", errors="replace") if isinstance(html, bytes) else html
            if len(html) < 200:
                continue
            for enlace in extraer_enlaces(html, pagina):
                txt = texto_del_enlace(html, enlace)
                combined = enlace + " " + txt
                if NO_FICHA.search(combined):
                    continue
                if RELEVANTE.search(combined):
                    candidatos.setdefault(enlace, txt or "enlace de ficha")
            # Un segundo nivel: páginas de cada fondo enlazadas desde el índice
            if admin.get("seguir_paginas_fondos", False):
                sub = [u for u in extraer_enlaces(html, pagina)
                       if urllib.parse.urlparse(u).netloc == urllib.parse.urlparse(pagina).netloc
                       and re.search(r"ficha|fondo|fic", u, re.I) and u not in paginas]
                for p in sub[:8]:
                    try:
                        h2, ct2 = descargar(p, binario=False, navegador=navegador)
                        if "pdf" in ct2.lower():
                            candidatos[p] = "pdf_directo"
                            continue
                        h2 = h2.decode("utf-8", errors="replace") if isinstance(h2, bytes) else h2
                        for enlace in extraer_enlaces(h2, p):
                            txt = texto_del_enlace(h2, enlace)
                            combined = enlace + " " + txt
                            if NO_FICHA.search(combined):
                                continue
                            if re.search(r"ficha|\.pdf|/documents/|/files/", combined, re.I):
                                candidatos.setdefault(enlace, txt or "enlace de ficha")
                    except DescargaError as exc:
                        log(f"Subpágina no legible {p}: {exc}", "AVISO")
        except DescargaError as exc:
            log(f"Página de fichas no legible {pagina}: {exc}", "AVISO")
            if not candidatos:
                raise
    # Prioriza enlaces con año/mes reciente y con "ficha" en el texto
    def prioridad(item):
        url, txt = item
        año = re.search(r"202[4-9]", url + " " + txt)
        return (1 if año else 0, 1 if re.search(r"ficha", url + " " + txt, re.I) else 0, url)

    ordenados = sorted(candidatos.items(), key=prioridad, reverse=True)[:max_pdfs]
    return [{"url": u, "contexto": t} for u, t in ordenados]


def fecha_del_pdf(contenido: bytes) -> str:
    """Intenta leer la fecha del PDF (metadato CreationDate), si no, fecha de descarga."""
    try:
        m = re.search(rb"/CreationDate\s*\(D:(\d{4})(\d{2})(\d{2})", contenido[:200000])
        if m:
            return f"{m.group(1).decode()}-{m.group(2).decode()}-{m.group(3).decode()}"
    except Exception:
        pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def conservar_ultimo(estado_previo: dict, campos_nuevos: dict) -> dict:
    """Si un campo no se pudo leer en esta ejecución, conserva el último válido."""
    resumen_previo = estado_previo.get("resumen", {})
    salida = {}
    for campo in CAMPOS:
        nuevo = campos_nuevos.get(campo, {"valor": None, "texto": SIN_DATO, "evidencia": None, "estado": SIN_DATO})
        if nuevo.get("estado") == "ok" and nuevo.get("valor") is not None:
            salida[campo] = {
                **nuevo,
                "url": campos_nuevos.get("_url"),
                "fecha_dato": campos_nuevos.get("_fecha_dato"),
            }
        else:
            previo = resumen_previo.get(campo, {})
            if previo.get("estado") == "ok" and previo.get("valor") is not None:
                salida[campo] = {**previo, "conservado_desde": previo.get("fecha_dato")}
            else:
                salida[campo] = {**nuevo, "url": None, "fecha_dato": None}
    return salida


def procesar_admin(admin: dict, max_pdfs: int) -> dict:
    aid = admin["id"]
    archivo = FICHAS_DIR / f"{aid}.json"
    previo = leer_json(archivo, {"administradora": admin["nombre_api"], "pdfs": [], "resumen": {}})
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        candidatos = descubrir_pdfs(admin, max_pdfs=max_pdfs)
    except DescargaError as exc:
        registrar_aviso("descarga_fichas", admin["nombre_api"], str(exc))
        return {
            **previo,
            "id": aid,
            "administradora": admin["nombre_api"],
            "etiqueta": admin.get("etiqueta", admin["nombre_api"]),
            "tanda": admin["tanda"],
            "sitio_oficial": admin.get("sitio_oficial"),
            "paginas_fichas": admin.get("paginas_fichas", []),
            "notas": admin.get("notas", ""),
            "estado": "fallo",
            "ultimo_intento": ahora,
            "error": str(exc),
        }

    registros = []
    fallos = 0
    for cand in candidatos:
        url = cand["url"]
        try:
            contenido, ctype = descargar(url, binario=True, navegador=bool(admin.get("user_agent_navegador", False)))
            if not es_pdf(contenido, ctype):
                continue
        except DescargaError as exc:
            fallos += 1
            registrar_aviso("descarga_pdf", admin["nombre_api"], f"PDF no descargado: {url} ({exc})")
            continue

        fecha_dato = fecha_del_pdf(contenido)
        sha = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        ruta_cache = CACHE_PDFS / f"{sha}.pdf"
        asegurar_dir(CACHE_PDFS)
        ruta_cache.write_bytes(contenido)
        try:
            texto = texto_pdf(ruta_cache)
            campos = extraer_campos(texto)
            estado_lectura = "ok"
        except Exception as exc:
            fallos += 1
            campos = {c: {"valor": None, "texto": SIN_DATO, "evidencia": None, "estado": SIN_DATO} for c in CAMPOS}
            estado_lectura = f"fallo_lectura: {type(exc).__name__}: {str(exc)[:200]}"
            registrar_aviso("lectura_pdf", admin["nombre_api"], f"No se pudo leer {url}: {exc}")

        campos["_url"] = url
        campos["_fecha_dato"] = fecha_dato
        registros.append({
            "url": url,
            "contexto": cand.get("contexto", ""),
            "fecha_descarga": ahora[:10],
            "fecha_dato": fecha_dato,
            "estado": estado_lectura,
            "campos": {c: campos[c] for c in CAMPOS},
        })

    # Ordena del más reciente al más antiguo y construye resumen con conservación
    registros.sort(key=lambda r: r["fecha_dato"], reverse=True)
    if registros:
        ultimos = registros[0]["campos"]
        ultimos["_url"] = registros[0]["url"]
        ultimos["_fecha_dato"] = registros[0]["fecha_dato"]
        resumen = conservar_ultimo(previo, ultimos)
    else:
        resumen = conservar_ultimo(previo, {})

    # Conserva la evidencia de ejecuciones anteriores: los PDFs de esta tanda se
    # guardan siempre, y los de tandas/ejecuciones previas que no se re-encontraron
    # se conservan para no perder enlaces ni campos ya leídos.
    urls_actuales = {r["url"] for r in registros}
    conservados = [p for p in (previo.get("pdfs") or []) if p.get("url") not in urls_actuales]
    pdfs_final = registros + conservados

    estado = {
        "id": aid,
        "administradora": admin["nombre_api"],
        "etiqueta": admin.get("etiqueta", admin["nombre_api"]),
        "tanda": admin["tanda"],
        "sitio_oficial": admin.get("sitio_oficial"),
        "paginas_fichas": admin.get("paginas_fichas", []),
        "notas": admin.get("notas", ""),
        "actualizado": ahora,
        "estado": ("ok" if fallos < len(candidatos) else "con_fallos") if registros
                  else ("con_fallos" if fallos else "sin_fichas"),
        "fichas_encontradas": len(candidatos),
        "fichas_leidas": len(pdfs_final),
        "fallos": fallos,
        "pdfs": pdfs_final,
        "resumen": resumen,
    }
    escribir_json(archivo, estado)
    return estado


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tanda", type=int, help="Procesa solo una tanda (1..N)")
    ap.add_argument("--todas", action="store_true", help="Procesa todas las tandas")
    ap.add_argument("--max-pdfs", type=int, default=30, help="Máximo de PDFs por administradora")
    ap.add_argument("--solo", help="Procesa solo el id indicado (prueba)")
    args = ap.parse_args()

    cfg = leer_json(ADMIN_JSON)
    if not cfg:
        log(f"No existe {ADMIN_JSON}; primero completa la configuración de administradoras.", "ERROR")
        return 2
    admins = cfg.get("administradoras") or []
    if not admins:
        log(f"{ADMIN_JSON} no tiene la lista 'administradoras'.", "ERROR")
        return 2
    if args.solo:
        admins = [a for a in admins if a["id"] == args.solo]
    elif args.tanda:
        admins = [a for a in admins if a["tanda"] == args.tanda]
    elif not args.todas:
        ap.error("Indica --tanda N, --todas o --solo ID")
    if not admins:
        log("No hay administradoras para esa selección", "ERROR")
        return 2

    resultados = []
    for admin in admins:
        log(f"Tanda {admin['tanda']} | {admin['nombre_api']}")
        r = procesar_admin(admin, args.max_pdfs)
        resultados.append({
            "id": r["id"], "tanda": r["tanda"], "estado": r["estado"],
            "fichas_leidas": r.get("fichas_leidas", 0), "fallos": r.get("fallos", 0),
            "resumen": {k: v["texto"] for k, v in r.get("resumen", {}).items()},
        })
        log(f"  -> {r['estado']}: {r.get('fichas_leidas',0)} fichas, fallos {r.get('fallos',0)} | " +
            ", ".join(f"{k}={v['texto']}" for k, v in r.get("resumen", {}).items()))

    estado_global = leer_json(ESTADO_FICHAS, {"tandas": {}})
    estado_global["actualizado"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    estado_global.setdefault("tandas", {})
    por_tanda: dict[str, list] = {}
    for r in resultados:
        por_tanda.setdefault(str(r.get("tanda")), []).append(r)
    for tanda_clave, items in por_tanda.items():
        estado_global["tandas"][tanda_clave] = {
            "ejecutado": estado_global["actualizado"],
            "administradoras": items,
        }
    escribir_json(ESTADO_FICHAS, estado_global)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
