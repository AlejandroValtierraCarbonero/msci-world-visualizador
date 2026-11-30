#!/usr/bin/env python3
"""Captura un corte de cartera, lo archiva inmutable y actualiza el manifiesto.

Fuente por defecto: iShares MSCI World ETF (URTH), CSV en vivo.
  https://www.ishares.com/us/products/239696/ishares-msci-world-etf/latest-holdings.csv

El CSV no acepta parametro de fecha: siempre devuelve el ultimo corte publicado
(1-2 dias de retraso). Por eso el nombre del archivo usa la fecha 'as of' que
declara el propio CSV, no la fecha de descarga.

Uso:
  python scripts/capturar_snapshot.py
  python scripts/capturar_snapshot.py --fondo swda --url "<url>"
  python scripts/capturar_snapshot.py --archivo local.csv --fondo swda --capturado 2026-10-17T04:33:01Z
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parent.parent
DIR_SNAPSHOTS = RAIZ / "datos" / "snapshots"
MANIFIESTO = DIR_SNAPSHOTS / "manifest.json"

FUENTES = {
    "urth": {
        "url": "https://www.ishares.com/us/products/239696/ishares-msci-world-etf/latest-holdings.csv",
        "descripcion": "iShares MSCI World ETF (URTH, US) - CSV en vivo de BlackRock",
    },
    "swda": {
        "url": "https://www.ishares.com/uk/individual/en/products/251882/ishares-core-msci-world-ucits-etf/latest-holdings.csv",
        "descripcion": "iShares Core MSCI World UCITS ETF (SWDA, IE) - solo accesible via Wayback",
    },
}

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

MESES = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def leer_fecha(texto: str) -> str | None:
    """'Fund Holdings as of,"15/Oct/2026"' o 'Nov 27, 2026' -> '2026-10-15'."""
    plano = re.sub(r"\s+", " ", texto)
    m = re.search(r"as of,?\s*\"?(\d{1,2})[/\s-](\w{3,9})[/\s-](\d{4})", plano, re.I)
    if m:
        dia, mes, anio = m.group(1), m.group(2), m.group(3)
        n = MESES.get(mes[:3].lower())
        if n:
            return f"{int(anio):04d}-{n:02d}-{int(dia):02d}"
    m = re.search(r"as of,?\s*\"?(\w{3,9})\s+(\d{1,2}),\s*(\d{4})", plano, re.I)
    if m:
        n = MESES.get(m.group(1)[:3].lower())
        if n:
            return f"{int(m.group(3)):04d}-{n:02d}-{int(m.group(2)):02d}"
    return None


def resumen_csv(datos: bytes) -> dict:
    texto = datos.decode("utf-8-sig", "replace")
    filas = list(csv.reader(io.StringIO(texto)))
    cabecera_idx = next((i for i, f in enumerate(filas) if f and f[0].strip().lower() == "ticker"), None)
    if cabecera_idx is None:
        return {"n_valores": 0, "suma_pesos": 0.0}
    cabecera = [c.strip() for c in filas[cabecera_idx]]
    try:
        iw = cabecera.index("Weight (%)")
    except ValueError:
        return {"n_valores": 0, "suma_pesos": 0.0}
    n, suma = 0, 0.0
    for fila in filas[cabecera_idx + 1:]:
        if len(fila) <= iw:
            continue
        try:
            peso = float(fila[iw].replace(",", ""))
        except ValueError:
            continue
        if peso > 0:
            n += 1
            suma += peso
    return {"n_valores": n, "suma_pesos": round(suma, 2)}


def cargar_manifest() -> dict:
    if MANIFIESTO.exists():
        return json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    return {"snapshots": []}


def main() -> None:
    ap = argparse.ArgumentParser(description="Archiva un corte de cartera y actualiza el manifiesto.")
    ap.add_argument("--fondo", default="urth", choices=sorted(FUENTES), help="etiqueta del fondo (urth por defecto)")
    ap.add_argument("--url", help="URL alternativa (por ejemplo, una captura de Wayback con sufijo id_)")
    ap.add_argument("--archivo", type=Path, help="usar un CSV local en vez de descargar")
    ap.add_argument("--origen", help="URL de procedencia cuando se archiva un fichero local (p. ej. una captura de Wayback)")
    ap.add_argument("--nota", help="nota libre que se guarda en el manifiesto")
    ap.add_argument("--capturado", help="fecha de captura en ISO, si no es ahora")
    ap.add_argument("--forzar", action="store_true", help="sobrescribe un snapshot con el mismo nombre y distinto hash")
    args = ap.parse_args()

    fuente = FUENTES[args.fondo]
    url = args.url or fuente["url"]

    if args.archivo:
        datos = args.archivo.read_bytes()
        origen = args.origen or str(args.archivo)
    else:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/csv,*/*"})
        with urllib.request.urlopen(req, timeout=90) as r:
            datos = r.read()
        origen = url
        # Wayback sirve el cuerpo tal como lo archivo: si era gzip, llega gzip.
        if datos[:2] == b"\x1f\x8b":
            import gzip
            datos = gzip.decompress(datos)
        if not datos[:1].isalnum() and not datos.startswith(b'"'):
            raise SystemExit("La respuesta no parece un CSV (puede ser HTML de iShares o un 400).")

    as_of = leer_fecha(datos.decode("utf-8-sig", "replace")[:2000])
    if not as_of:
        raise SystemExit("No encuentro la fecha 'as of' en el CSV.")
    resumen = resumen_csv(datos)
    sha = hashlib.sha256(datos).hexdigest()

    DIR_SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    destino = DIR_SNAPSHOTS / f"{as_of}_{args.fondo}.csv"

    manifiesto = cargar_manifest()
    entrada = {
        "archivo": destino.name,
        "fondo": args.fondo,
        "as_of": as_of,
        "capturado": args.capturado or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "fuente_url": origen,
        "sha256": sha,
        "bytes": len(datos),
        "n_valores": resumen["n_valores"],
        "suma_pesos": resumen["suma_pesos"],
    }
    if args.nota:
        entrada["nota"] = args.nota

    def anotar() -> None:
        manifiesto["snapshots"] = [s for s in manifiesto["snapshots"] if s["archivo"] != destino.name] + [entrada]
        manifiesto["snapshots"].sort(key=lambda s: s["as_of"])
        MANIFIESTO.write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")

    if destino.exists():
        previo = hashlib.sha256(destino.read_bytes()).hexdigest()
        if previo == sha:
            ya_anotado = any(s["archivo"] == destino.name and s.get("sha256") == sha for s in manifiesto["snapshots"])
            if not ya_anotado:
                anotar()
                print(f"sin cambios en {destino.relative_to(RAIZ)}; anotado en el manifiesto")
            else:
                print(f"sin cambios: {destino.relative_to(RAIZ)} ya existe con el mismo hash")
            return
        if not args.forzar:
            raise SystemExit(
                f"{destino.relative_to(RAIZ)} existe con otro contenido (hash distinto).\n"
                "Revisa antes de sobrescribir; usa --forzar solo si sabes que el archivo previo era erroneo."
            )

    destino.write_bytes(datos)
    anotar()

    print(f"guardado {destino.relative_to(RAIZ)}")
    print(f"  as_of={as_of} fondo={args.fondo} valores={resumen['n_valores']} suma_pesos={resumen['suma_pesos']}%")
    print(f"  sha256={sha[:16]}...  manifiesto actualizado")


if __name__ == "__main__":
    main()
