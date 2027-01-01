#!/usr/bin/env python3
"""Construye data/site.json a partir de la descarga diaria y las fichas técnicas.

Regla de oro: si un dato no se pudo leer, se escribe 'sin dato'. Nunca se
rellena por parecido con otro fondo ni se inventa un valor.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from util import (  # noqa: E402
    CONFIG,
    DATA,
    asegurar_dir,
    escribir_json,
    leer_json,
    limpiar_texto,
    log,
)

SITE_JSON = DATA / "site.json"
CAMPOS_FICHA = ["comision", "categoria", "riesgo", "plazo", "inversion_minima"]
SIN_DATO = "sin dato"

PALABRAS_COMUNES = {
    "fondo", "fondos", "inversion", "colectiva", "colectivo", "abierto", "cerrado",
    "participaciones", "diferenciales", "pacto", "permanencia", "renta", "fija",
    "variable", "sicav", "fic", "fiduciaria", "fiducia", "sociedad", "capital",
    "privado", "institucional", "personas", "naturales", "juridicas", "clase",
    "tipo", "para", "con", "del", "la", "los", "las", "de", "en", "y", "el",
    "colombia", "colombiano", "colombiana", "pesos", "cop", "tasa", "dia",
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def tokens_distintivos(nombre: str) -> set[str]:
    return {t for t in norm(nombre).split() if len(t) >= 4 and t not in PALABRAS_COMUNES}


def sin_dato() -> dict:
    return {"valor": None, "texto": SIN_DATO, "url": None, "fecha_dato": None, "estado": SIN_DATO}


def campo_desde(registro: dict | None, campo: str, url: str = "", fecha: str = "") -> dict:
    if not registro:
        return sin_dato()
    c = registro.get(campo) or {}
    if c.get("estado") != "ok" or c.get("valor") is None:
        return sin_dato()
    out = {k: c.get(k) for k in ("valor", "texto", "evidencia", "estado")}
    out["url"] = c.get("url") or url or None
    out["fecha_dato"] = c.get("fecha_dato") or fecha or None
    return out


def admin_por_nombre(cfg: dict) -> dict[str, dict]:
    mapa = {}
    for a in cfg.get("administradoras", []):
        for nombre in [a["nombre_api"]] + list(a.get("nombres_api_adicionales", []) or []):
            mapa[norm(nombre)] = a
    return mapa


def vincular_fichas_a_fondos(fondos: list[dict], fichas_por_admin: dict[str, dict]) -> None:
    """Asocia cada PDF a un fondo solo cuando coincide claramente con su nombre."""
    for fid, estado in fichas_por_admin.items():
        pdfs = estado.get("pdfs") or []
        if not pdfs:
            continue
        fondos_admin = [f for f in fondos if f["_admin_id"] == fid]
        if not fondos_admin:
            continue
        candidatos = []
        for pdf in pdfs:
            if pdf.get("estado") != "ok":
                continue
            haystack = norm(f"{pdf.get('contexto','')} {urllib.parse.unquote(pdf.get('url',''))}")
            if not haystack:
                continue
            candidatos.append((pdf, haystack))
        for fondo in fondos_admin:
            toks = tokens_distintivos(fondo["nombre"])
            if not toks:
                continue
            mejor = None
            mejor_score = 0
            for pdf, hay in candidatos:
                coincidencias = [t for t in toks if re.search(r"\b" + re.escape(t) + r"\b", hay)]
                score = len(coincidencias)
                # Exige al menos 2 palabras distintivas, o 1 muy larga (>=9 chars)
                if score >= 2 or (score == 1 and len(max(coincidencias, key=len)) >= 9):
                    if score > mejor_score:
                        mejor, mejor_score = pdf, score
            if mejor:
                fondo["_pdf"] = mejor
                fondo["_match_score"] = mejor_score


def dedup_fondos(ultimo: list[dict]) -> list[dict]:
    """Remove duplicates by composite key (codigo_entidad, nombre_entidad, codigo_negocio, tipo_participacion, principal_compartimento),
    keeping the most recent corte. If same date, keep first occurrence."""
    seen: dict[tuple, dict] = {}
    for entry in ultimo:
        key = (entry["codigo_entidad"], entry["nombre_entidad"], entry["codigo_negocio"], entry["tipo_participacion"], entry["principal_compartimento"])
        if key not in seen:
            seen[key] = entry
        else:
            existing = seen[key]
            if entry["fecha_corte"] > existing["fecha_corte"]:
                seen[key] = entry
            # If same fecha_corte, keep first (already in seen)
    return list(seen.values())


def main() -> int:
    cfg = leer_json(CONFIG / "administradoras.json", {})
    mapa_admins = admin_por_nombre(cfg)
    ultimo = leer_json(DATA / "ultimo.json", [])
    # Apply deduplication
    ultimo = dedup_fondos(ultimo)
    catalogo = leer_json(DATA / "catalogo.json", {})
    estado_diario = leer_json(DATA / "estado_diario.json", {})
    estado_fichas = leer_json(DATA / "estado_fichas.json", {})
    avisos = leer_json(DATA / "avisos.json", [])

    fichas_por_admin = {}
    for archivo in sorted((DATA / "fichas").glob("*.json")) if (DATA / "fichas").exists() else []:
        d = leer_json(archivo, {})
        if d.get("id"):
            fichas_por_admin[d["id"]] = d

    fondos = []
    for r in ultimo:
        entidad = limpiar_texto(r.get("nombre_entidad"))
        adm = mapa_admins.get(norm(entidad), {})
        ficha = {
            "comision": sin_dato(), "categoria": sin_dato(), "riesgo": sin_dato(),
            "plazo": sin_dato(), "inversion_minima": sin_dato(),
        }
        fondos.append({
            "id": f"{r.get('codigo_entidad')}-{r.get('nombre_entidad')}-{r.get('codigo_negocio')}-{r.get('tipo_participacion')}",
            "entidad_api": entidad,
            "administradora": adm.get("etiqueta", entidad),
            "admin_id": adm.get("id"),
            "tanda": adm.get("tanda"),
            "codigo_entidad": r.get("codigo_entidad"),
            "codigo_negocio": r.get("codigo_negocio"),
            "nombre": limpiar_texto(r.get("nombre_patrimonio")),
            "subtipo": limpiar_texto(r.get("nombre_subtipo_patrimonio")),
            "tipo_participacion": r.get("tipo_participacion"),
            "rentabilidad_anual": r.get("rentabilidad_anual"),
            "rentabilidad_mensual": r.get("rentabilidad_mensual"),
            "rentabilidad_semestral": r.get("rentabilidad_semestral"),
            "rentabilidad_diaria": r.get("rentabilidad_diaria"),
            "valor_unidad": r.get("valor_unidad_operaciones"),
            "valor_fondo": r.get("valor_fondo_cierre_dia_t"),
            "numero_inversionistas": r.get("numero_inversionistas"),
            "fecha_corte": r.get("fecha_corte"),
            "ficha": ficha,
            "_admin_id": adm.get("id"),
        })

    vincular_fichas_a_fondos(fondos, fichas_por_admin)

    for f in fondos:
        pdf = f.pop("_pdf", None)
        f.pop("_match_score", None)
        if not pdf:
            f["ficha_url"] = None
            f["ficha_fecha"] = None
            continue
        url = pdf["url"]
        fecha = pdf.get("fecha_dato")
        campos = pdf.get("campos", {})
        for campo in CAMPOS_FICHA:
            f["ficha"][campo] = campo_desde(campos, campo, url, fecha)
        # Si la ficha da comisión por tipo de participación, usar la exacta
        com = campos.get("comision") or {}
        mapa_tp = com.get("comisiones_por_participacion") or {}
        tp = str(f.get("tipo_participacion") or "")
        if mapa_tp and tp in mapa_tp:
            f["ficha"]["comision"] = {
                "valor": float(mapa_tp[tp]),
                "texto": f"{float(mapa_tp[tp]):.2f}% E.A. (participación {tp})",
                "url": url,
                "fecha_dato": fecha,
                "evidencia": com.get("evidencia"),
                "estado": "ok",
            }
        f["ficha_url"] = url
        f["ficha_fecha"] = fecha

    # Cobertura: todas las entidades del catálogo histórico + las de configuración
    entidades = {norm(e["nombre_entidad"]): e for e in catalogo.get("entidades", [])}
    for a in cfg.get("administradoras", []):
        entidades.setdefault(norm(a["nombre_api"]), {
            "nombre_entidad": a["nombre_api"],
            "desde": None, "hasta": None, "filas": 0,
        })
    fondos_por_entidad = {}
    for f in fondos:
        fondos_por_entidad.setdefault(norm(f["entidad_api"]), []).append(f)
    fondos_12m = {}
    for f in catalogo.get("fondos", []):
        fondos_12m[norm(f["nombre_entidad"])] = fondos_12m.get(norm(f["nombre_entidad"]), 0) + 1

    cobertura = []
    for key, e in sorted(entidades.items(), key=lambda kv: kv[1]["nombre_entidad"]):
        adm = mapa_admins.get(key, {})
        f_ent = fondos_por_entidad.get(key, [])
        ficha_estado = fichas_por_admin.get(adm.get("id", ""), {})
        resumen = ficha_estado.get("resumen", {})
        faltantes = [c for c in CAMPOS_FICHA if (resumen.get(c) or {}).get("estado") != "ok"]
        activa = bool(f_ent) or (e.get("hasta") or "")[:10] >= "2026-01-01"
        cobertura.append({
            "nombre": e["nombre_entidad"],
            "nombre_corto": adm.get("etiqueta", e["nombre_entidad"]),
            "clave": key,
            "activa": activa,
            "desde": (e.get("desde") or "")[:10],
            "hasta": (e.get("hasta") or "")[:10],
            "fondos_ultima_fecha": len(f_ent),
            "fondos_12m": fondos_12m.get(key, 0),
            "en_config": bool(adm),
            "tanda": adm.get("tanda"),
            "sitio_oficial": adm.get("sitio_oficial"),
            "paginas_fichas": adm.get("paginas_fichas", []),
            "notas": adm.get("notas", ""),
            "estado_fichas": ficha_estado.get("estado", "sin_configurar"),
            "fichas_leidas": ficha_estado.get("fichas_leidas", 0),
            "fallos": ficha_estado.get("fallos", 0),
            "actualizado_fichas": ficha_estado.get("actualizado"),
            "resumen": {c: campo_desde(resumen, c) for c in CAMPOS_FICHA},
            "faltantes": faltantes,
        })

    sitio = {
        "meta": {
            "fecha_corte": estado_diario.get("fecha_publicada", (ultimo[0].get("fecha_corte") if ultimo else None)),
            "actualizado_diario": estado_diario.get("actualizado"),
            "actualizado_fichas": estado_fichas.get("actualizado"),
            "fuente": "https://www.datos.gov.co/Finanzas-e-inversiones/Rentabilidades-de-los-Fondos-de-Inversi-n-Colectiva-F/qhpu-8ixx",
            "total_fondos": len(fondos),
            "total_administradoras": len({f["entidad_api"] for f in fondos}),
            "total_entidades_historicas": len(cobertura),
            "con_ficha_asociada": sum(1 for f in fondos if f["ficha_url"]),
            "avisos": avisos[:20],
        },
        "campos_ficha": CAMPOS_FICHA,
        "fondos": fondos,
        "cobertura": cobertura,
    }
    asegurar_dir(SITE_JSON.parent)
    escribir_json(SITE_JSON, sitio)
    escribir_json(DATA / "site" / "site.json", sitio)
    log(f"site.json listo: {len(fondos)} fondos, {len(cobertura)} entidades, "
        f"{sitio['meta']['con_ficha_asociada']} fondos con ficha asociada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
