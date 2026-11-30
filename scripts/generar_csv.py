"""Construye el CSV de posiciones a partir de las paginas HTML de Lightyear."""

import argparse
import csv
import html
import re
from pathlib import Path

SOURCE = "Lightyear (datos de cartera de iShares Core MSCI World UCITS ETF / BlackRock)"

TAG = re.compile(r"<[^>]+>")
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
TH = re.compile(r"<th[^>]*>(.*?)</th>", re.S | re.I)
TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
NAME = re.compile(r'text-title-small text-content[^>]*>(.*?)</span>', re.S | re.I)
META = re.compile(r'text-body-small-bold[^>]*>(.*?)</div>', re.S | re.I)


def clean(value: str) -> str:
    return html.unescape(TAG.sub("", value)).replace("\u00a0", " ").strip()


def build(pages_dir: Path, fecha: str) -> list[dict]:
    rows = []
    for page in sorted(pages_dir.glob("page_*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        for match in ROW.finditer(text):
            th, tds = TH.search(match.group(1)), TD.findall(match.group(1))
            if not th or not tds:
                continue
            name_m = NAME.search(th.group(1))
            if not name_m:
                continue
            name = clean(name_m.group(1))
            if re.search(r"(?i)(cash|liquidity|liq\b|money market)", name):
                continue
            meta_m = META.search(th.group(1))
            meta = clean(meta_m.group(1)) if meta_m else ""
            if "Instrument is not available" in meta:
                ticker, categoria = "", ""
            else:
                parts = [p.strip() for p in meta.split("\u00b7")]
                ticker = parts[0] if parts else ""
                categoria = parts[1] if len(parts) > 1 else ""
            try:
                weight = float(clean(tds[0]).replace("%", "").strip())
            except ValueError:
                continue
            if weight <= 0:  # descarta futuros/derivados y posiciones residuales
                continue
            rows.append({
                "fecha_corte": fecha,
                "empresa": name,
                "ticker": ticker,
                "categoria": categoria,
                "peso_pct": f"{weight:.2f}",
                "fuente": SOURCE,
            })

    seen, unique = set(), []
    for row in rows:
        key = (row["ticker"], row["empresa"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    unique.sort(key=lambda r: float(r["peso_pct"]), reverse=True)
    return unique


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pages-dir", type=Path, required=True, help="Carpeta con page_1.html ... page_7.html")
    ap.add_argument("--output", type=Path, required=True, help="Ruta del CSV de salida")
    ap.add_argument("--fecha", required=True, help="Fecha de corte, AAAA-MM-DD")
    args = ap.parse_args()

    rows = build(args.pages_dir, args.fecha)
    fields = ["fecha_corte", "empresa", "ticker", "categoria", "peso_pct", "fuente"]
    with args.output.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, delimiter=";", lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)

    total = sum(float(r["peso_pct"]) for r in rows)
    print(f"Archivo: {args.output}")
    print(f"Empresas: {len(rows)}")
    print(f"Suma de pesos: {total:.2f} %")
    for r in rows[:5]:
        print(f"  {r['ticker']:<8} {r['empresa'][:34]:<34} {r['peso_pct']:>6} %")


if __name__ == "__main__":
    main()
