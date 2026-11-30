#!/usr/bin/env python3
"""Parsea la lista publica de altas/bajas de una revision trimestral de MSCI.

Fuente: PDF "MSCI Global Standard Indexes - <mes> <ano> Index Review".
  https://www.msci.com/eqb/gimi/stdindex/MSCI_<Mes><AA>_STPublicList.pdf

El PDF trae una seccion por indice de pais, con dos columnas:
  Additions | Deletions
El indice MSCI World no aparece como seccion propia: es la agregacion de los
indices de paises desarrollados. Eso se calcula aqui.

Uso:
  python scripts/revisiones_msci.py --pdf datos/revisiones/MSCI_Nov26_STPublicList.pdf --periodo 2026-11
  python scripts/revisiones_msci.py --descargar 2026-11
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parent.parent
DIR_REVISIONES = RAIZ / "datos" / "revisiones"

MESES = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
ABREV = {1: "Feb", 2: "Feb", 3: "May", 5: "May", 8: "Aug", 9: "Aug", 11: "Nov", 12: "Nov"}
# MSCI nombra los PDF por la revision a la que pertenecen, no por el mes del PDF.
REVISION_DE_MES = {2: "Feb", 3: "Feb", 5: "May", 6: "May", 8: "Aug", 9: "Aug", 11: "Nov", 12: "Nov"}

# Paises desarrollados: composicion del MSCI World (23 mercados).
DESARROLLADOS = {
    "AUSTRALIA", "AUSTRIA", "BELGIUM", "CANADA", "DENMARK", "FINLAND", "FRANCE",
    "GERMANY", "HONG KONG", "IRELAND", "ISRAEL", "ITALY", "JAPAN", "NETHERLANDS",
    "NEW ZEALAND", "NORWAY", "PORTUGAL", "SINGAPORE", "SPAIN", "SWEDEN",
    "SWITZERLAND", "UNITED KINGDOM", "USA",
}

CABECERA = re.compile(r"^MSCI (.+?) INDEX$")
RUIDO = re.compile(r"^(Page \d+|Additions|None$|ASIA PACIFIC|EUROPE|AMERICAS|MSCI GLOBAL)")


def url_pdf(periodo: str) -> str:
    """periodo en formato AAAA-MM -> URL del PDF publico de esa revision."""
    anio, mes = periodo.split("-")
    revisor = REVISION_DE_MES.get(int(mes))
    if not revisor:
        raise SystemExit(f"No hay revision de indice en el mes {mes}. Son feb/may/ago/nov.")
    return f"https://www.msci.com/eqb/gimi/stdindex/MSCI_{revisor}{anio[2:]}_STPublicList.pdf"


def descargar(periodo: str) -> Path:
    DIR_REVISIONES.mkdir(parents=True, exist_ok=True)
    destino = DIR_REVISIONES / f"{periodo}_STPublicList.pdf"
    if destino.exists():
        return destino
    url = url_pdf(periodo)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        datos = r.read()
    if not datos.startswith(b"%PDF"):
        raise SystemExit(f"La respuesta no es un PDF: {url}")
    destino.write_bytes(datos)
    print(f"descargado {url} -> {destino.relative_to(RAIZ)} ({len(datos):,} B)")
    return destino


def texto_por_paginas(pdf: Path) -> list[str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("Falta pypdf:  python -m pip install pypdf")
    lector = PdfReader(str(pdf))
    # layout conserva las columnas (Additions a la izquierda, Deletions a la derecha).
    return [p.extract_text(extraction_mode="layout") or "" for p in lector.pages]


def secciones(paginas: list[str]) -> dict[str, dict[str, list[str]]]:
    """Devuelve {indice: {'altas': [...], 'bajas': [...]}}."""
    salida: dict[str, dict[str, list[str]]] = {}
    actual = None
    for texto in paginas:
        for linea in texto.splitlines():
            linea = linea.rstrip()
            if not linea.strip():
                continue
            m = CABECERA.match(linea.strip())
            if m:
                actual = m.group(1).strip()
                salida.setdefault(actual, {"altas": [], "bajas": []})
                continue
            if actual is None or RUIDO.match(linea.strip()):
                continue
            # Columna izquierda = altas (empieza en 0), derecha = bajas (empieza ~40).
            izq = linea[:40].strip()
            der = linea[40:].strip()
            if izq and izq.lower() != "none":
                salida[actual]["altas"].append(re.sub(r"\s{2,}", " ", izq))
            if der:
                salida[actual]["bajas"].append(re.sub(r"\s{2,}", " ", der))
    return salida


def metadatos(texto: str) -> dict:
    """Extrae fechas del encabezado del PDF."""
    plano = re.sub(r"\s+", " ", texto)
    corte = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s+(\d{4})", plano)
    efectivo = re.search(r"effective as of the close of business on (\w+)\s+(\d{1,2}),\s+(\d{4})", plano)
    anuncio = re.search(r"Geneva,\s+(\w+)\s+(\d{1,2}),\s+(\d{4})", plano)
    precio = re.search(r"price cutoff date of (\w+)\s+(\d{1,2}),\s+(\d{4})", plano)
    def fecha(m):
        if not m:
            return None
        mes = MESES.get(m.group(1).lower())
        return f"{int(m.group(3)):04d}-{mes:02d}-{int(m.group(2)):02d}" if mes else None
    return {"anuncio": fecha(anuncio), "efectivo": fecha(efectivo), "recorte_precios": fecha(precio), "primera_fecha": fecha(corte)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Altas/bajas de una revision trimestral de MSCI.")
    ap.add_argument("--descargar", metavar="AAAA-MM", help="descarga el PDF publico de esa revision")
    ap.add_argument("--pdf", type=Path, help="PDF local ya descargado")
    ap.add_argument("--periodo", help="etiqueta de salida, p.ej. 2026-11")
    ap.add_argument("--salida", type=Path, help="JSON de salida")
    args = ap.parse_args()

    if args.descargar:
        pdf = descargar(args.descargar)
        periodo = args.periodo or args.descargar
    elif args.pdf:
        pdf = args.pdf if args.pdf.is_absolute() else RAIZ / args.pdf
        periodo = args.periodo or pdf.stem.split("_")[0]
    else:
        raise SystemExit("Indica --descargar AAAA-MM o --pdf ruta.")

    paginas = texto_por_paginas(pdf)
    DIR_REVISIONES.mkdir(parents=True, exist_ok=True)
    (DIR_REVISIONES / f"{periodo}.txt").write_text("\n\n".join(paginas), encoding="utf-8")

    idx = secciones(paginas)
    meta = metadatos("\n".join(paginas))

    mundo_altas, mundo_bajas = [], []
    por_pais = {}
    for pais, datos in idx.items():
        if pais in DESARROLLADOS:
            mundo_altas += datos["altas"]
            mundo_bajas += datos["bajas"]
            por_pais[pais] = {"altas": len(datos["altas"]), "bajas": len(datos["bajas"])}

    salida = {
        "periodo": periodo,
        "pdf": str(pdf.relative_to(RAIZ)) if pdf.is_relative_to(RAIZ) else str(pdf),
        "fechas": meta,
        "msci_world": {
            "altas": mundo_altas,
            "bajas": mundo_bajas,
            "n_altas": len(mundo_altas),
            "n_bajas": len(mundo_bajas),
        },
        "por_pais_desarrollado": dict(sorted(por_pais.items())),
        "por_indice": {k: v for k, v in sorted(idx.items())},
    }
    destino = args.salida or DIR_REVISIONES / f"{periodo}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"revision {periodo}: anuncio={meta['anuncio']} efectivo={meta['efectivo']} recorte={meta['recorte_precios']}")
    print(f"MSCI World: {len(mundo_altas)} altas, {len(mundo_bajas)} bajas")
    print(f"  altas: {', '.join(mundo_altas) or '-'}")
    print(f"  bajas: {', '.join(mundo_bajas) or '-'}")
    print(f"-> {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
