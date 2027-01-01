#!/usr/bin/env python3
"""Extracción determinista de campos de fichas técnicas de FIC.

No usa IA ni inferencias: cada valor se toma literalmente de una frase del PDF
que contiene una etiqueta conocida, y se guarda junto con la evidencia.
Si el campo no aparece, el resultado es 'sin dato'.
Soporta el formato estándar de ficha técnica de la Superfinanciera
(secciones 6.1 a 6.17) y fichas de formato libre.
"""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from util import a_float, limpiar_texto  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)

CAMPOS = ["comision", "categoria", "riesgo", "plazo", "inversion_minima"]
SIN_DATO = "sin dato"

PORCENTAJE = r"(\d{1,3}(?:[.,]\d{1,4})?)\s*%"

ETIQUETAS = {
    "comision": [
        r"6\.10\s+administraci[oó]n",
        r"comisi[oó]n\s+de\s+administraci[oó]n",
        r"comisi[oó]n\s+de\s+gesti[oó]n",
        r"comisiones?\b",
        r"comisi[oó]n\s+total",
    ],
    "categoria": [
        r"categor[ií]a\s+del\s+fondo",
        r"categor[ií]a",
        r"tipo\s+de\s+fondo",
        r"tipo\s+de\s+fic",
        r"clasificaci[oó]n\s+del\s+fondo",
        r"objetivo\s+del\s+fondo",
        r"objetivo\s+de\s+inversi[oó]n",
        r"pol[ií]tica\s+de\s+inversi[oó]n",
    ],
    "riesgo": [
        r"nivel\s+de\s+riesgo",
        r"perfil\s+de\s+riesgo",
        r"riesgo\s+del\s+fondo",
        r"riesgo\s*:\s*",
    ],
    "plazo": [
        r"6\.1\s+tipo\s+de\s+fic",
        r"6\.16\s+d[ií]as\s+de\s+pacto\s+de\s+permanencia",
        r"pacto\s+de\s+permanencia",
        r"plazo\s+de\s+permanencia",
        r"horizonte\s+de\s+inversi[oó]n",
        r"plazo\s+m[ií]nimo",
        r"plazo\s+de\s+inversi[oó]n",
        r"tiempo\s+de\s+preaviso",
    ],
    "inversion_minima": [
        r"6\.7\s+inversi[oó]n\s+inicial\s+m[ií]nima",
        r"inversi[oó]n\s+inicial\s+m[ií]nima",
        r"inversi[oó]n\s+m[ií]nima",
        r"monto\s+m[ií]nimo\s+de\s+inversi[oó]n",
        r"valor\s+m[ií]nimo\s+de\s+inversi[oó]n",
        r"m[ií]nimo\s+de\s+inversi[oó]n",
        r"saldo\s+m[ií]nimo",
        r"aporte\s+m[ií]nimo",
    ],
}

CATEGORIAS = [
    "renta fija internacional",
    "renta fija",
    "renta variable",
    "mercado monetario",
    "monetario",
    "mixto",
    "balanceado",
    "absoluto",
    "inmobiliario",
    "capital privado",
]

NIVELES_RIESGO = [
    "muy conservador", "moderadamente conservador", "conservador",
    "equilibrado", "moderado", "medio", "muy alto", "alto", "muy bajo", "bajo",
    "agresivo",
]


def _sin_dato() -> dict:
    return {"valor": None, "texto": SIN_DATO, "evidencia": None, "estado": SIN_DATO}


def _resultado(valor, texto: str, evidencia: str, extra: dict | None = None) -> dict:
    out = {"valor": valor, "texto": texto.strip(), "evidencia": limpiar_texto(evidencia)[:450], "estado": "ok"}
    if extra:
        out.update(extra)
    return out


def normalizar_texto(texto: str) -> str:
    texto = (texto or "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", texto).strip()


def _ventanas(texto: str, etiqueta: str, sizing: int = 220) -> list[tuple[str, str]]:
    """Devuelve pares (evidencia con contexto, texto posterior a la etiqueta)."""
    return [
        (
            texto[max(0, m.start() - 40):min(len(texto), m.end() + sizing)],
            texto[m.end():min(len(texto), m.end() + sizing)],
        )
        for m in re.finditer(etiqueta, texto, flags=re.IGNORECASE)
    ]


def parsear_numero(s: str):
    """Interpreta números en formato colombiano o inglés sin inventar nada."""
    s = limpiar_texto(s).replace("$", "").replace("%", "").strip()
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):  # 5,000,000 -> miles inglés
        s = s.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):  # 5.000.000 -> miles colombiano
        s = s.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{1,2}", s):
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


EXCLUIDAS = (
    r"retiro|redenci[oó]n|custodia|distribuci[oó]n|colocaci[oó]n|salida|entrada"
    r"|[ée]xito|variable|desempe[oñ]o|garant[ií]a"
)


def extraer_comision(texto: str) -> dict:
    for etiqueta in ETIQUETAS["comision"]:
        for m in re.finditer(etiqueta, texto, flags=re.IGNORECASE):
            evidencia = texto[max(0, m.start() - 40):min(len(texto), m.end() + 260)]
            post = texto[m.end():min(len(texto), m.end() + 260)]
            # Salta comisiones que no son de administración/gestión mirando solo lo
            # que sigue a la etiqueta antes del primer '%', para no falsear saltos.
            region = texto[m.end():min(len(texto), m.end() + 120)]
            corte = re.search(r"%", region)
            zona = region[:corte.start()] if corte else region
            if re.search(EXCLUIDAS, zona, re.I):
                continue
            # La tabla de comisiones por participación no cuenta en el porcentaje principal
            post = re.split(r"tipos?\s+de\s+participaciones", post, flags=re.I)[0]
            nums = []
            for m in re.finditer(PORCENTAJE, post):
                val = a_float(m.group(1))
                if val is None or val > 20:
                    continue
                antes = post[max(0, m.start() - 40):m.start()]
                if re.search(r"adicional|extra\b|otros?\b|adicionales", antes, re.I):
                    continue
                nums.append(val)
            if not nums:
                continue
            principal = nums[0]
            sufijo = " E.A." if re.search(r"E\.?A\.?", evidencia, re.I) else ""
            rango = ""
            if len(set(nums)) > 1:
                rango = f" ({min(nums):.2f}% – {max(nums):.2f}%)"
            extra = {"comisiones_por_participacion": comisiones_por_participacion(texto, evidencia)}
            return _resultado(principal, f"{principal:.2f}%{rango}{sufijo}", evidencia, extra)
    return _sin_dato()


def comisiones_por_participacion(texto: str, ventana_comision: str) -> dict:
    """Asocia tipos de participación (501, 502...) con comisiones si ambas listas coinciden."""
    etiqueta = re.search(r"(6\.10\s+administraci[oó]n|comisi[oó]n\s+de\s+administraci[oó]n)", ventana_comision, re.I)
    if not etiqueta:
        return {}
    idx = texto.find(etiqueta.group(0))
    if idx < 0:
        return {}
    seccion = texto[max(0, idx - 1400):idx + 300]
    if "TIPOS DE PARTICIPACIONES" in seccion.upper():
        seccion = seccion[seccion.upper().rfind("TIPOS DE PARTICIPACIONES"):]
    # Empareja cada código con el porcentaje que le sigue, sin depender del orden global
    pares = re.findall(r"\((\d{3})\)[^\w%]{0,40}?(\d{1,3}(?:[.,]\d{1,4})?)\s*%", seccion)
    mapa = {}
    for cod, raw in pares:
        val = a_float(raw)
        if val is None or val > 20:
            continue
        mapa[cod] = val
    if mapa:
        return mapa
    tpos = re.findall(r"\((\d{3})\)", seccion)
    linea = texto[idx:idx + 300].split("6.11")[0]
    nums = [a_float(x) for x in re.findall(PORCENTAJE, linea)]
    nums = [n for n in nums if n is not None and n <= 20]
    if not tpos or not nums or len(tpos) != len(nums):
        return {}
    return {cod: val for cod, val in zip(tpos, nums)}


def extraer_categoria(texto: str) -> dict:
    for etiqueta in ETIQUETAS["categoria"]:
        for evidencia, post in _ventanas(texto, etiqueta, 260):
            for cat in CATEGORIAS:
                if re.search(r"\b" + re.escape(cat) + r"\b", post, re.I):
                    return _resultado(cat, cat.capitalize(), evidencia)
    return _sin_dato()


def extraer_riesgo(texto: str) -> dict:
    for etiqueta in ETIQUETAS["riesgo"]:
        for evidencia, post in _ventanas(texto, etiqueta, 180):
            for nivel in NIVELES_RIESGO:
                if re.search(r"\b" + re.escape(nivel) + r"\b", post, re.I):
                    return _resultado(nivel, nivel.capitalize(), evidencia)
    return _sin_dato()


def extraer_plazo(texto: str) -> dict:
    for etiqueta in ETIQUETAS["plazo"]:
        for evidencia, post in _ventanas(texto, etiqueta, 200):
            m = re.search(r"(sin\s+pacto\s+de\s+permanencia|con\s+pacto\s+de\s+permanencia|"
                          r"\d+\s*(?:d[ií]as|meses|a[nñ]os)|a\s+la\s+vista|corto\s+plazo|"
                          r"mediano\s+plazo|largo\s+plazo|permanencia\s+indefinida)", post, re.I)
            if m:
                val = limpiar_texto(m.group(1)).lower()
                return _resultado(val, val.capitalize(), evidencia)
    return _sin_dato()


def extraer_inversion_minima(texto: str) -> dict:
    patron_dinero = r"\$\s*(\d[\d.,]*)|(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d{4,10})(?![\d.,])"
    for etiqueta in ETIQUETAS["inversion_minima"]:
        for evidencia, post in _ventanas(texto, etiqueta, 160):
            for m in re.finditer(patron_dinero, post):
                raw = next((g for g in m.groups() if g), None)
                if not raw:
                    continue
                valor = parsear_numero(raw)
                if valor is None or valor < 1000:
                    continue
                return _resultado(valor, f"${raw}", evidencia)
    return _sin_dato()


EXTRACTORES = {
    "comision": extraer_comision,
    "categoria": extraer_categoria,
    "riesgo": extraer_riesgo,
    "plazo": extraer_plazo,
    "inversion_minima": extraer_inversion_minima,
}


def extraer_campos(texto: str) -> dict:
    plano = normalizar_texto(texto or "")
    return {campo: fn(plano) for campo, fn in EXTRACTORES.items()}


def texto_pdf(ruta: Path) -> str:
    """Extrae texto con pypdf; si no está, usa pdftotext del sistema."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(ruta))
        if getattr(reader, "is_encrypted", False):
            raise ValueError("PDF encriptado")
        paginas = [(p.extract_text() or "") for p in reader.pages]
        texto = "\n".join(paginas)
        if len(limpiar_texto(texto)) >= 30:
            return texto
        raise ValueError("PDF sin texto legible")
    except ImportError:
        import subprocess
        res = subprocess.run(["pdftotext", "-layout", str(ruta), "-"], capture_output=True, text=True, check=True)
        return res.stdout


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: extraer_ficha.py archivo.pdf", file=sys.stderr)
        raise SystemExit(2)
    campos = extraer_campos(texto_pdf(Path(sys.argv[1])))
    for k, v in campos.items():
        print(f"{k}: {v['texto']} | evidencia: {(v['evidencia'] or '')[:160]}")
