"""Normalización de nombres de ingredientes y productos (español de México).

Misma lógica que despensa/server.py para que ambos lados coincidan.
"""
from __future__ import annotations

import re
import unicodedata

STOP = {
    "de", "del", "la", "el", "los", "las", "en", "y", "con", "sin", "para", "al",
    "a", "o", "u", "un", "una", "unos", "unas", "fresco", "fresca", "frescos",
    "frescas", "picado", "picada", "picados", "picadas", "entero", "entera",
    "natural", "naturales", "pieza", "piezas", "pza", "pzas", "kg", "g", "gr", "ml", "l", "lt",
    "taza", "tazas", "cda", "cdita", "cucharada", "cucharadas", "cucharadita",
    "cucharaditas", "pizca", "gusto", "trozos", "trozo", "rodajas",
    "cubos", "tiras", "molido", "molida", "fina", "fino", "grande", "grandes",
    "mediano", "mediana", "medianos", "medianas", "chico", "chica", "pequeno",
    "pequena", "opcional", "aprox", "mas", "extra", "virgen", "un", "unidad",
    "granel", "imp", "selecto", "selecta", "x", "pc", "estimado",
}

# Sinónimos México/España -> forma común (después de stem)
SINONIMOS = {
    "jitomat": "tomat",
    "patat": "papa",
    "pap": "papa",
    "palta": "aguacat",
    "elot": "maiz",
    "choclo": "maiz",
    "frijol": "judia",
    "alubia": "judia",
    "zumo": "jugo",
    "nata": "crema",
    "calabacin": "calabacita",
    "calabacit": "calabacita",
    "guisant": "chicharo",
    "gamba": "camaron",
    "langostino": "camaron",
    "puerco": "cerdo",
    "vacuno": "res",
    "ternera": "res",
    "betabel": "remolacha",
    "durazno": "melocoton",
    "morron": "pimiento",
    "cacahuat": "cacahuet",
    "mani": "cacahuet",
    "huevo": "huevo",
    "blanco": "",  # "huevos blancos", "cebolla blanca" -> no aporta
    "blanca": "",
}


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def stem(w: str) -> str:
    if w in SINONIMOS:
        return SINONIMOS[w]
    w = w.rstrip("s") if len(w) > 3 else w
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return SINONIMOS.get(w, w)


def tokens(s: str) -> set[str]:
    s = sin_acentos((s or "").lower())
    s = re.sub(r"\([^)]*\)", " ", s)  # quita "(225 g)", "(unidad: 300 g aprox)"
    s = re.sub(r"[^a-z0-9ñ ]+", " ", s)
    out = set()
    for w in s.split():
        if w in STOP or any(ch.isdigit() for ch in w) or len(w) < 2:
            continue
        t = stem(w)
        if t:
            out.add(t)
    return out


def clave(s: str) -> str:
    return " ".join(sorted(tokens(s))) or sin_acentos((s or "").lower()).strip()


def parecido(a: str, b: str) -> float:
    """Jaccard entre tokens; 0 si no comparten nada."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    if not inter:
        return 0.0
    # cubrir todo el ingrediente pesa más que el ruido de marca del producto
    cobertura = len(inter) / len(ta)
    return 0.6 * cobertura + 0.4 * len(inter) / len(ta | tb)
