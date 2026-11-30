#!/usr/bin/env python3
"""Atribucion del cambio de peso de cada empresa entre dos cortes de cartera.

Identidad usada (indice ponderado por capitalizacion flotante):

    w1 = w0 * (1 + r_usd) / (1 + r_idx) * e

  w0      peso observado en el corte A
  w1      peso observado en el corte B
  r_usd   retorno de la accion en USD (derivado del propio CSV: market value / acciones)
  r_idx   retorno de la cartera entre A y B, ponderado por los pesos de A
  e       factor indice/fondo: TODO lo que no es mercado

Como no se observa 'e', se mide:

    w_modelo = w0 * (1 + r_usd) / (1 + r_idx)
    residuo  = w1 - w_modelo

Un residuo distinto de 0 no es un fallo del modelo: es la huella de un hecho
(alta/baja en el indice, cambio de free float, ampliacion, recompra, tope) o de
una diferencia de metodologia entre vehiculos. El visor lo muestra con su
magnitud en lugar de esconderlo.

Dos cautelas que el script aplica por si mismo:

  * No mezcla fondos. Comparar SWDA con URTH mete en el residuo la diferencia de
    metodologia de replicacion, que no es un hecho. Sin --permitir-mezcla se
    niega a generar el analisis.
  * Ajusta splits. Un split multiplica acciones y divide precio: sin ajuste
    aparece un "-90 %" que no ocurrio. Se detecta comparando cantidad y precio
    entre cortes consecutivos del mismo fondo y se marca como inferido.

Uso:
  python scripts/atribucion.py --desde datos/snapshots/2026-10-09_urth.csv \
                               --hasta datos/snapshots/2026-11-27_urth.csv
  python scripts/atribucion.py --desde A.csv --hasta B.csv --top-cadenas 50

Sin --desde/--hasta usa los dos ultimos cortes del manifiesto.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re as _re
import sys
import unicodedata
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parent.parent
DIR_SNAPSHOTS = RAIZ / "datos" / "snapshots"
DIR_FX = RAIZ / "datos" / "fx"
DIR_SALIDA = RAIZ / "datos" / "atribucion"
DIR_HECHOS = RAIZ / "hechos"

UA = "Mozilla/5.0"
# De estos limites fuera, el "retorno" es casi seguro una colision de ticker.
RETORNO_MIN, RETORNO_MAX = -0.75, 4.0
# Los pesos del CSV llevan dos decimales: por debajo de 0,02 pp el residuo no
# distingue un hecho del redondeo. En posiciones grandes se admite ademas un
# 0,5 % del propio peso: es seguimiento del fondo, no un hecho.
UMBRAL_SENAL = 0.02
# Suelo de ruido del residuo. Cada peso publicado redondea a +-0,005 pp y el
# residuo combina dos pesos, asi que por debajo de 0,02 pp no hay nada que
# atribuir: es la aritmetica del redondeo, no un hecho del indice.
UMBRAL_REDONDEO = 0.02
TOLERANCIA_RELATIVA = 0.005
# Un split se acepta solo si la cantidad se multiplico por un entero (dentro del
# 5 %) y el precio ajustado se queda en un rango humano.
TOLERANCIA_SPLIT = 0.05
RETORNO_SPLIT_MAX = 0.60


# ---------------------------------------------------------------- lectura CSV

def _num(valor) -> float | None:
    if valor is None:
        return None
    limpio = str(valor).replace(",", "").replace("%", "").strip()
    if not limpio or limpio == "-":
        return None
    try:
        return float(limpio)
    except ValueError:
        return None


_MESES = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def _fecha(texto: str) -> str | None:
    """'15/Oct/2026' o 'Nov 27, 2026' -> '2026-10-15'. Sin depender del locale."""
    m = _re.search(r"(\d{1,2})/([A-Za-z]{3,9})/(\d{4})", texto or "")
    if m and (mes := _MESES.get(m.group(2)[:3].lower())):
        return f"{int(m.group(3)):04d}-{mes:02d}-{int(m.group(1)):02d}"
    m = _re.search(r"([A-Za-z]{3,9})\s+(\d{1,2}),\s*(\d{4})", texto or "")
    if m and (mes := _MESES.get(m.group(1)[:3].lower())):
        return f"{int(m.group(3)):04d}-{mes:02d}-{int(m.group(2)):02d}"
    return None


def _fondo_por_nombre(nombre_archivo: str) -> str | None:
    """2026-10-15_swda.csv -> 'SWDA'. Sirve cuando el CSV no declara el fondo."""
    tallo = Path(nombre_archivo).stem
    partes = tallo.rsplit("_", 1)
    return partes[1].upper() if len(partes) == 2 and partes[1] else None


def leer_snapshot(ruta: Path) -> dict:
    """Lee un CSV de holdings de iShares y devuelve filas indexadas por ticker|divisa."""
    crudo = ruta.read_bytes()
    texto = crudo.decode("utf-8-sig", "replace")
    filas = list(csv.reader(io.StringIO(texto)))
    cab_idx = next((i for i, f in enumerate(filas) if f and f[0].strip().lower() == "ticker"), None)
    if cab_idx is None:
        raise SystemExit(f"{ruta.name}: no encuentro la cabecera 'Ticker'.")
    cab = [c.strip() for c in filas[cab_idx]]

    def col(*nombres):
        for n in nombres:
            if n in cab:
                return cab.index(n)
        return None

    i_peso = col("Weight (%)")
    i_cant = col("Quantity", "Shares")
    i_valor = col("Market Value")
    i_precio = col("Price")
    i_divisa = col("Market Currency", "Currency")
    if None in (i_peso, i_cant, i_valor, i_divisa):
        raise SystemExit(f"{ruta.name}: faltan columnas imprescindibles. Cabecera: {cab}")

    i_ticker = cab.index("Ticker")
    i_nombre = col("Name")
    i_sector = col("Sector")
    i_pais = col("Location")
    i_bolsa = col("Exchange")
    i_clase = col("Asset Class")

    # Primera linea: a veces el nombre del fondo; siempre la fecha 'as of'.
    primera = filas[0][0].strip() if filas and filas[0] else ""
    fondo = None if primera.lower().startswith("fund holdings") else (primera or None)
    as_of = None
    for fila in filas[:4]:
        for celda in fila:
            as_of = _fecha(celda)
            if as_of:
                break
        if as_of:
            break

    empresas: dict[str, dict] = {}
    colisiones = 0
    for fila in filas[cab_idx + 1:]:
        if len(fila) <= max(i_peso, i_cant, i_valor):
            continue
        if i_clase is not None and fila[i_clase].strip() and fila[i_clase].strip() != "Equity":
            continue
        ticker = fila[i_ticker].strip()
        peso = _num(fila[i_peso])
        cantidad = _num(fila[i_cant])
        valor = _num(fila[i_valor])
        divisa = fila[i_divisa].strip().upper() or "?"
        if not ticker or not peso or peso <= 0 or not cantidad or cantidad <= 0 or not valor or valor <= 0:
            continue

        # Market Value esta en USD y Quantity en acciones: el cociente es el
        # precio en USD, sin depender de la columna Price ni del tipo de cambio.
        precio_usd = valor / cantidad
        positivo = _num(fila[i_precio]) if i_precio is not None else None
        clave = f"{ticker}|{divisa}"

        registro = {
            "ticker": ticker,
            "nombre": fila[i_nombre].strip() if i_nombre is not None else ticker,
            "sector": fila[i_sector].strip() if i_sector is not None else "",
            "pais": fila[i_pais].strip() if i_pais is not None else "",
            "divisa": divisa,
            "bolsa": fila[i_bolsa].strip() if i_bolsa is not None else "",
            "peso": peso,
            "cantidad": cantidad,
            "valor_usd": valor,
            "precio_usd": precio_usd,
            "precio_local": positivo,
        }
        if clave in empresas:
            colisiones += 1
            if empresas[clave]["peso"] >= peso:
                continue
        empresas[clave] = registro

    peso_total = sum(e["peso"] for e in empresas.values())
    codigo = _fondo_por_nombre(ruta.name)
    return {
        "archivo": ruta.name,
        "fondo": fondo or codigo,
        "fondo_codigo": codigo,
        "as_of": as_of,
        "sha256": hashlib.sha256(crudo).hexdigest(),
        "n": len(empresas),
        "peso_total": round(peso_total, 4),
        "colisiones_ticker": colisiones,
        "empresas": empresas,
    }


# ------------------------------------------------------------------- divisas

def tipos_cambio(fecha: str) -> dict[str, float]:
    """Unidades de cada divisa por 1 USD, segun BCE (via frankfurter), con cache."""
    DIR_FX.mkdir(parents=True, exist_ok=True)
    cache = DIR_FX / f"{fecha}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    url = f"https://api.frankfurter.app/{fecha}?from=USD"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except Exception as exc:  # red caida: seguimos sin desglose de divisa
        print(f"  aviso: sin tipos de cambio para {fecha} ({exc})")
        return {}
    tabla = {"USD": 1.0}
    tabla.update({k: float(v) for k, v in datos.get("rates", {}).items()})
    cache.write_text(json.dumps(tabla, indent=2), encoding="utf-8")
    return tabla


# --------------------------------------------------------------------- splits

def _cortes_mismo_fondo(fondo: str, desde: str, hasta: str) -> list[dict]:
    if not fondo:
        return []
    ruta_manifiesto = DIR_SNAPSHOTS / "manifest.json"
    if not ruta_manifiesto.exists():
        return []
    manifiesto = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    cortes = [
        s for s in manifiesto.get("snapshots", [])
        if s.get("fondo", "").upper() == fondo and desde <= s.get("as_of", "") <= hasta
    ]
    return sorted(cortes, key=lambda s: s["as_of"])


def detectar_splits(a: dict, b: dict) -> dict[str, dict]:
    """Splits del mismo fondo dentro de la ventana, comparando cortes consecutivos.

    Solo se acepta lo que es inequivoco: acciones x entero (dentro del 5 %) y
    precio / entero con un retorno ajustado humano. Preferimos no detectar un
    split antes que inventarlo.
    """
    if not a.get("fondo_codigo") or a.get("fondo_codigo") != b.get("fondo_codigo"):
        return {}
    cortes = _cortes_mismo_fondo(a["fondo_codigo"], a["as_of"], b["as_of"])
    if len(cortes) < 2:
        return {}

    cache: dict[str, dict] = {a["archivo"]: a, b["archivo"]: b}
    eventos: list[dict] = []
    for previo, siguiente in zip(cortes, cortes[1:]):
        for corte in (previo, siguiente):
            if corte["archivo"] not in cache:
                ruta = DIR_SNAPSHOTS / corte["archivo"]
                if not ruta.exists():
                    return {}
                cache[corte["archivo"]] = leer_snapshot(ruta)
        anterior, actual = cache[previo["archivo"]], cache[siguiente["archivo"]]
        for clave in set(anterior["empresas"]) & set(actual["empresas"]):
            e0, e1 = anterior["empresas"][clave], actual["empresas"][clave]
            ratio_cantidad = e1["cantidad"] / e0["cantidad"]
            ratio_precio = e1["precio_usd"] / e0["precio_usd"]
            if ratio_cantidad < 1.8 or ratio_precio > 0.60:
                continue
            entero = round(ratio_cantidad)
            if entero < 2 or abs(ratio_cantidad / entero - 1.0) > TOLERANCIA_SPLIT:
                continue
            if abs(ratio_precio * entero - 1.0) > RETORNO_SPLIT_MAX:
                continue
            eventos.append({
                "clave": clave, "factor": int(entero),
                "desde": anterior["as_of"], "hasta": actual["as_of"],
                "cantidad0": e0["cantidad"], "cantidad1": e1["cantidad"],
                "precio0": e0["precio_usd"], "precio1": e1["precio_usd"],
            })

    acumulado: dict[str, dict] = {}
    for ev in eventos:
        registro = acumulado.setdefault(ev["clave"], {"factor": 1, "eventos": []})
        registro["factor"] *= ev["factor"]
        registro["eventos"].append(ev)
    return acumulado


# ------------------------------------------------------------------- calculo

def _norm_nombre(nombre: str) -> str:
    """Nombre comparable: sin acentos, sin formas societarias ni clases."""
    plano = unicodedata.normalize("NFKD", nombre or "")
    plano = "".join(c for c in plano if not unicodedata.combining(c)).upper()
    tokens = _re.sub(r"[^A-Z0-9 ]", " ", plano).split()
    ruido = {
        "THE", "CLASS", "A", "B", "C", "V", "SUBORDINATE", "ORD", "SHS", "NPV",
        "INC", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "PLC",
        "SA", "AG", "NV", "SE", "AB", "ASA", "OYJ", "SPA", "REIT", "TRUST",
        "HOLDINGS", "HOLDING", "GROUP", "TEMPORARY", "TEMP", "NEW", "REGISTERED",
    }
    return " ".join(t for t in tokens if t not in ruido)


def emparejar_renombrados(a: dict, b: dict, altas: list[str], bajas: list[str]) -> list[dict]:
    """Misma empresa con ticker nuevo (fusion, cambio de linea, etc.).

    Sin esto, un cambio de linea aparece como un alta y una baja simultaneas:
    dos hechos falsos. Solo se empareja si el nombre normalizado y la divisa
    coinciden y hay un unico candidato a cada lado.
    """
    def norm(reg):
        return _norm_nombre(reg["nombre"])

    indice_altas: dict[tuple, list[str]] = {}
    for clave in altas:
        reg = b["empresas"][clave]
        indice_altas.setdefault((norm(reg), reg["divisa"]), []).append(clave)
    indice_bajas: dict[tuple, list[str]] = {}
    for clave in bajas:
        reg = a["empresas"][clave]
        indice_bajas.setdefault((norm(reg), reg["divisa"]), []).append(clave)

    emparejados = []
    for llave, claves_baja in indice_bajas.items():
        claves_alta = indice_altas.get(llave, [])
        if len(claves_baja) != 1 or len(claves_alta) != 1:
            continue
        vieja, nueva = a["empresas"][claves_baja[0]], b["empresas"][claves_alta[0]]
        # Un rename no cambia el precio por accion de forma brutal.
        ratio = nueva["precio_usd"] / vieja["precio_usd"] if vieja["precio_usd"] else None
        if ratio is None or not (0.4 <= ratio <= 2.5):
            continue
        emparejados.append({
            "nombre": nueva["nombre"],
            "ticker0": vieja["ticker"], "ticker1": nueva["ticker"],
            "divisa": vieja["divisa"],
            "clave0": claves_baja[0], "clave1": claves_alta[0],
            "w0": vieja["peso"], "w1": nueva["peso"],
            "dw": round(nueva["peso"] - vieja["peso"], 6),
            "precio_usd0": vieja["precio_usd"], "precio_usd1": nueva["precio_usd"],
            "motivo": "mismo nombre y divisa; cambia el ticker o la linea",
        })
    return emparejados


def atribuir(a: dict, b: dict, splits: dict[str, dict] | None = None) -> dict:
    splits = splits or {}
    fx_a = tipos_cambio(a["as_of"]) if a["as_of"] else {}
    fx_b = tipos_cambio(b["as_of"]) if b["as_of"] else {}

    comunes = sorted(set(a["empresas"]) & set(b["empresas"]))
    claves_altas = sorted(set(b["empresas"]) - set(a["empresas"]))
    claves_bajas = sorted(set(a["empresas"]) - set(b["empresas"]))
    renombrados = emparejar_renombrados(a, b, claves_altas, claves_bajas)
    renombradas_altas = {r["clave1"] for r in renombrados}
    renombradas_bajas = {r["clave0"] for r in renombrados}
    altas = [c for c in claves_altas if c not in renombradas_altas]
    bajas = [c for c in claves_bajas if c not in renombradas_bajas]

    filas = []
    sospechosas = []
    for clave in comunes:
        ea, eb = a["empresas"][clave], b["empresas"][clave]
        r_bruto = eb["precio_usd"] / ea["precio_usd"] - 1.0
        split = splits.get(clave)
        factor = split["factor"] if split else 1
        r = (1.0 + r_bruto) * factor - 1.0
        fila = {
            "clave": clave,
            "ticker": ea["ticker"],
            "nombre": eb["nombre"],
            "sector": eb["sector"] or ea["sector"],
            "pais": eb["pais"] or ea["pais"],
            "bolsa": eb["bolsa"] or ea["bolsa"],
            "divisa": ea["divisa"],
            "w0": ea["peso"],
            "w1": eb["peso"],
            "dw": round(eb["peso"] - ea["peso"], 6),
            "r_usd": r,
            "r_usd_sin_ajustar": r_bruto,
            "split": factor if split else None,
            "split_eventos": split["eventos"] if split else [],
            "precio_usd0": ea["precio_usd"],
            "precio_usd1": eb["precio_usd"],
            "cantidad0": ea["cantidad"],
            "cantidad1": eb["cantidad"],
            "sospechoso": not (RETORNO_MIN <= r <= RETORNO_MAX),
        }
        if fila["sospechoso"]:
            sospechosas.append(clave)
        filas.append(fila)

    # Retorno de la cartera: ponderado por pesos de A, solo con retornos creibles.
    validas = [f for f in filas if not f["sospechoso"]]
    base = sum(f["w0"] for f in validas) or 1.0
    r_idx = sum(f["w0"] * (1.0 + f["r_usd"]) for f in validas) / base - 1.0

    explicado_total = residuo_total = abs_explicado = abs_residuo = 0.0
    abs_exp_senal = abs_res_senal = 0.0
    desv_ponderada = peso_ponderado = 0.0
    sin_resolver = []
    splits_aplicados = [f for f in filas if f["split"]]

    for f in filas:
        if f["sospechoso"]:
            f.update({"w_modelo": None, "residuo": None, "explicado_pp": None,
                      "residuo_pp": None, "e": None, "r_local": None, "r_fx": None,
                      "senal": None, "veredicto": "sin_datos",
                      "posible_accion_corporativa": True,
                      "sin_desglose": "retorno fuera de rango: posible split no detectado o colision de ticker"})
            sin_resolver.append(f["clave"])
            continue

        w_modelo = f["w0"] * (1.0 + f["r_usd"]) / (1.0 + r_idx)
        residuo = f["w1"] - w_modelo
        explicado_pp = w_modelo - f["w0"]

        # Desglose opcional: cuanto del retorno en USD es precio local y cuanto divisa.
        r_local = r_fx = None
        sin_desglose = None
        t0, t1 = fx_a.get(f["divisa"]), fx_b.get(f["divisa"])
        if t0 and t1:
            r_fx = t0 / t1 - 1.0
            if abs(r_fx) <= 0.25:
                r_local = (1.0 + f["r_usd"]) / (1.0 + r_fx) - 1.0
            else:
                sin_desglose = "variacion de divisa fuera de rango"
                r_fx = None
        else:
            sin_desglose = f"sin tipo de cambio para {f['divisa']}"

        # Coherencia peso/precio: si se contradicen y no hay split detectado,
        # el modelo de precio no se aplica (no se inventa una causa).
        ratio_modelo = (1.0 + f["r_usd"]) / (1.0 + r_idx)
        ratio_observado = (f["w1"] / f["w0"]) if f["w0"] else None
        corporativa = bool(
            not f["split"] and ratio_observado and ratio_modelo > 0
            and (ratio_observado / ratio_modelo > 5 or ratio_observado / ratio_modelo < 0.2)
        )
        if corporativa:
            sin_resolver.append(f["clave"])
            sin_desglose = "peso y precio se contradicen sin split identificado"

        # Una posicion grande puede desviarse mas en pp sin dejar de ser ruido:
        # lo que importa es el residuo relativo a su propio peso.
        umbral_efectivo = max(UMBRAL_REDONDEO, TOLERANCIA_RELATIVA * f["w0"])
        senal = residuo if abs(residuo) > umbral_efectivo else None
        if f["split"]:
            veredicto = "accion_corporativa"
        elif senal is None:
            veredicto = "precio"
        elif corporativa:
            veredicto = "accion_corporativa"
        else:
            veredicto = "residuo"

        f.update({
            "w_modelo": w_modelo,
            "residuo": residuo,
            "explicado_pp": explicado_pp,
            "residuo_pp": residuo,
            "residuo_relativo": (residuo / f["w0"]) if f["w0"] else None,
            "umbral_efectivo_pp": round(umbral_efectivo, 6),
            "e": (f["w1"] / w_modelo) if w_modelo > 0 else None,
            "r_local": r_local,
            "r_fx": r_fx,
            "senal": senal,
            "veredicto": veredicto,
            "posible_accion_corporativa": corporativa,
            "sin_desglose": sin_desglose,
        })
        explicado_total += explicado_pp
        residuo_total += residuo
        abs_explicado += abs(explicado_pp)
        abs_residuo += abs(residuo)
        if abs(f["dw"]) > UMBRAL_SENAL:
            abs_exp_senal += abs(explicado_pp)
            abs_res_senal += abs(residuo)
        desv_ponderada += f["w0"] * abs(f["e"] - 1.0)
        peso_ponderado += f["w0"]

    # Ordenar por magnitud del cambio, que es lo que interesa mirar.
    filas.sort(key=lambda f: -abs(f["dw"]))
    con_modelo = [f for f in filas if f["w_modelo"] is not None]
    top100 = sorted(con_modelo, key=lambda f: -f["w0"])[:100]
    e_mediana_top = None
    if top100:
        desvios = sorted(abs(f["e"] - 1.0) for f in top100)
        medio = len(desvios) // 2
        e_mediana_top = desvios[medio] if len(desvios) % 2 else (desvios[medio - 1] + desvios[medio]) / 2

    residuos = sorted(abs(f["residuo"]) for f in con_modelo) or [0.0]
    p99 = residuos[min(len(residuos) - 1, int(len(residuos) * 0.99))]
    n_senal = sum(1 for f in con_modelo if f["senal"] is not None)

    avisos = []
    if a["fondo_codigo"] and b["fondo_codigo"] and a["fondo_codigo"] != b["fondo_codigo"]:
        avisos.append(
            f"Los dos cortes son de fondos distintos ({a['fondo_codigo']} → {b['fondo_codigo']}). "
            "El residuo mezcla hechos del indice con diferencias de metodologia de replicacion. "
            "No uses este resultado para atribuir causas: genera un par del mismo vehiculo."
        )
    if not a["fondo_codigo"] or not b["fondo_codigo"]:
        avisos.append("No se pudo identificar el fondo por el nombre del archivo "
                      "(se espera AAAA-MM-DD_<fondo>.csv).")
    if sospechosas:
        avisos.append(f"{len(sospechosas)} valores con retorno fuera de rango tras ajustar splits "
                      "(posible colision de ticker): excluidos del retorno del indice.")
    if sin_resolver:
        avisos.append(f"{len(sin_resolver)} valores con peso y precio incoherentes sin split identificado: "
                      "se muestran, pero no se atribuyen con el modelo de precio.")
    if splits_aplicados:
        avisos.append(f"{len(splits_aplicados)} valores ajustados por split detectado entre cortes "
                      "consecutivos del mismo fondo (inferido por cantidad y precio).")
    if abs(r_idx) > 0.5:
        avisos.append("El retorno de la cartera es extremo; conviene revisar las unidades de precio.")

    return {
        "indice": {
            "retorno_usd": r_idx,
            "dias": (date.fromisoformat(b["as_of"]) - date.fromisoformat(a["as_of"])).days
            if a["as_of"] and b["as_of"] else None,
        },
        "kpis": {
            "n_comunes": len(comunes),
            "n_solo_a": len(bajas),
            "n_solo_b": len(altas),
            "n_renombrados": len(renombrados),
            "n_acciones_corporativas": len(splits_aplicados) + len(sin_resolver),
            "n_splits": len(splits_aplicados),
            "n_residuos_senal": n_senal,
            "peso_a": a["peso_total"],
            "peso_b": b["peso_total"],
            "control_cierre_pp": round(explicado_total, 6),
            "suma_residuo_pp": round(residuo_total, 4),
            "abs_explicado_pp": round(abs_explicado, 4),
            "abs_residuo_pp": round(abs_residuo, 4),
            "cuota_explicada": round(abs_exp_senal / (abs_exp_senal + abs_res_senal), 4)
            if (abs_exp_senal + abs_res_senal) else None,
            "cuota_explicada_total": round(abs_explicado / (abs_explicado + abs_residuo), 4)
            if (abs_explicado + abs_residuo) else None,
            "residuo_p99_pp": round(p99, 4),
            "residuo_max_pp": round(max(residuos), 4),
            "umbral_senal_pp": UMBRAL_SENAL,
            "umbral_redondeo_pp": UMBRAL_REDONDEO,
            "tolerancia_relativa": TOLERANCIA_RELATIVA,
            "e_desviacion_ponderada": round(desv_ponderada / peso_ponderado, 6) if peso_ponderado else None,
            "e_mediana_top100": round(e_mediana_top, 6) if e_mediana_top is not None else None,
        },
        "empresas": filas,
        "altas": [{"clave": c, **{k: b["empresas"][c][k] for k in ("ticker", "nombre", "sector", "pais", "divisa", "peso")}} for c in altas],
        "bajas": [{"clave": c, **{k: a["empresas"][c][k] for k in ("ticker", "nombre", "sector", "pais", "divisa", "peso")}} for c in bajas],
        "renombrados": renombrados,
        "avisos": avisos,
        "_fx_disponible": bool(fx_a and fx_b),
    }


# --------------------------------------------------------------------- hechos

def cargar_hechos() -> list[dict]:
    try:
        import yaml
    except ImportError:
        print("  aviso: PyYAML no instalado; no se cargan hechos.  python -m pip install pyyaml")
        return []
    hechos: list[dict] = []
    if not DIR_HECHOS.exists():
        return hechos
    for ruta in sorted(DIR_HECHOS.glob("*.yaml")):
        try:
            contenido = yaml.safe_load(ruta.read_text(encoding="utf-8")) or []
        except Exception as exc:
            print(f"  aviso: no puedo leer {ruta.name}: {exc}")
            continue
        if isinstance(contenido, dict):
            contenido = contenido.get("hechos", [])
        for h in contenido:
            if isinstance(h, dict) and h.get("id"):
                h["_archivo"] = ruta.name
                hechos.append(h)
    for h in hechos:
        for campo in ("fecha_anuncio", "fecha_efecto"):
            if isinstance(h.get(campo), (date, datetime)):
                h[campo] = h[campo].isoformat()[:10]
        ref = h.get("revision_ref")
        if ref:
            ruta_revision = RAIZ / "datos" / "revisiones" / f"{ref}.json"
            if ruta_revision.exists():
                h["revision"] = json.loads(ruta_revision.read_text(encoding="utf-8"))
            else:
                print(f"  aviso: {h['id']} cita la revision {ref} y no existe {ruta_revision.name}")
    return hechos


def hechos_del_periodo(hechos: list[dict], desde: str | None, hasta: str | None, margen: int = 45) -> list[dict]:
    if not desde or not hasta:
        return hechos
    lo = date.fromisoformat(desde) - timedelta(days=margen)
    hi = date.fromisoformat(hasta) + timedelta(days=margen)
    seleccion = []
    for h in hechos:
        fechas = [h.get(c) for c in ("fecha_anuncio", "fecha_efecto") if h.get(c)]
        if any(lo <= date.fromisoformat(str(f)[:10]) <= hi for f in fechas):
            seleccion.append(h)

    # Una cadena sin sus causas es una lista de noticias: se suben los ancestros.
    por_id = {h["id"]: h for h in hechos}
    incluidos = {h["id"] for h in seleccion}
    pendientes = list(seleccion)
    while pendientes:
        actual = pendientes.pop()
        padre = actual.get("causa_padre")
        if padre and padre in por_id and padre not in incluidos:
            ancestro = dict(por_id[padre])
            ancestro["fuera_de_ventana"] = True
            incluidos.add(padre)
            seleccion.append(ancestro)
            pendientes.append(ancestro)
    return seleccion


def anotar_afectados(hechos: list[dict], filas: list[dict], altas: list[dict], bajas: list[dict],
                     hasta: str | None = None, renombrados: list[dict] | None = None) -> list[dict]:
    """A cada hecho le cuelga los valores citados y su situacion real en los cortes.

    No afirma causalidad: solo dice 'este valor esta (o no) en la cartera y este es
    su peso'. El veredicto causal lo da el residuo, no la cercania en el tiempo.
    """
    indice = {}
    for f in filas:
        indice.setdefault(f["ticker"], []).append({
            "ticker": f["ticker"], "nombre": f["nombre"],
            "w0": f["w0"], "w1": f["w1"], "dw": f["dw"],
            "residuo": f["residuo"], "estado": "comparado",
        })
    for f in altas:
        indice.setdefault(f["ticker"], []).append({
            "ticker": f["ticker"], "nombre": f["nombre"],
            "w0": None, "w1": f["peso"], "dw": None,
            "residuo": None, "estado": "solo en el corte final",
        })
    for f in bajas:
        indice.setdefault(f["ticker"], []).append({
            "ticker": f["ticker"], "nombre": f["nombre"],
            "w0": f["peso"], "w1": None, "dw": None,
            "residuo": None, "estado": "solo en el corte inicial",
        })
    for r in renombrados or []:
        for ticker, w0, w1 in ((r["ticker0"], r["w0"], None), (r["ticker1"], None, r["w1"])):
            indice.setdefault(ticker, []).append({
                "ticker": ticker, "nombre": r["nombre"],
                "w0": w0, "w1": w1, "dw": None, "residuo": None,
                "estado": f"misma empresa, {r['ticker0']} → {r['ticker1']}",
            })
    for h in hechos:
        citados = []
        for ticker in h.get("tickers") or []:
            for registro in indice.get(str(ticker), []):
                citados.append(registro)
        h["afectados"] = citados
        efecto = str(h.get("fecha_efecto") or "")[:10]
        if hasta and efecto and efecto > hasta:
            h["estado_periodo"] = "efecto posterior al ultimo corte"
        elif hasta and efecto:
            h["estado_periodo"] = "efecto dentro del periodo"
        else:
            h["estado_periodo"] = "sin fecha de efecto"
    return hechos


# -------------------------------------------------------------------- cadenas

def _fuente_corte(corte: dict) -> str:
    return f"{corte['archivo']} · sha256 {corte['sha256'][:12]}…"


def _por_fecha(hechos: list[dict]) -> list[dict]:
    """Orden cronologico del anuncio: la cadena se lee como se vivio."""
    return sorted(hechos, key=lambda h: str(h.get("fecha_anuncio") or h.get("fecha_efecto") or "9999-12-31"))


def construir_cadenas(a: dict, b: dict, resultado: dict, hechos: list[dict], top: int = 50) -> list[dict]:
    """Cadena de cada valor: nodos observados, mecanicos e inferidos, sin mezclar.

    Se generan las 'top' mayores variaciones mas todo valor con residuo por
    encima del umbral, alta/baja y valor citado por un hecho. El texto del
    veredicto no afirma una causa que no este en los datos o en un hecho.
    """
    por_ticker: dict[str, list[dict]] = {}
    for h in hechos:
        for ticker in h.get("tickers") or []:
            por_ticker.setdefault(str(ticker), []).append(h)

    con_modelo = [f for f in resultado["empresas"] if f["w_modelo"] is not None]
    elegidas = {f["clave"] for f in con_modelo[:top]}
    elegidas |= {f["clave"] for f in con_modelo if f["senal"] is not None}
    elegidas |= {f["clave"] for f in con_modelo if f["split"]}
    elegidas |= {f["clave"] for f in resultado["altas"] if f["peso"] >= UMBRAL_SENAL}
    elegidas |= {f["clave"] for f in resultado["bajas"] if f["peso"] >= UMBRAL_SENAL}
    elegidas |= {r["clave1"] for r in resultado["renombrados"]}

    orden = {f["clave"]: i for i, f in enumerate(resultado["empresas"])}
    claves = sorted(elegidas, key=lambda c: (orden.get(c, 10**6), c))
    renombrados = {r["clave1"]: r for r in resultado["renombrados"]}

    cadenas = []
    for clave in claves:
        if clave in renombrados:
            cadenas.append(_cadena_renombrado(renombrados[clave], a, b, por_ticker))
            continue
        fila = next((f for f in resultado["empresas"] if f["clave"] == clave), None)
        if fila is not None:
            cadenas.append(_cadena_comparada(fila, a, b, resultado, por_ticker))
            continue
        alta = next((f for f in resultado["altas"] if f["clave"] == clave), None)
        if alta is not None:
            cadenas.append(_cadena_extremo(alta, b, "alta", por_ticker))
            continue
        baja = next((f for f in resultado["bajas"] if f["clave"] == clave), None)
        if baja is not None:
            cadenas.append(_cadena_extremo(baja, a, "baja", por_ticker))
    return cadenas


def _cadena_comparada(f: dict, a: dict, b: dict, resultado: dict, por_ticker: dict) -> dict:
    r_idx = resultado["indice"]["retorno_usd"]
    nodos = [
        {"tipo": "observado", "etiqueta": "Peso en el corte A", "valor": f["w0"], "unidad": "%",
         "fecha": a["as_of"], "fuente": _fuente_corte(a)},
        {"tipo": "mecanico", "etiqueta": "Retorno en USD", "valor": round(f["r_usd"], 6), "unidad": "ratio",
         "detalle": "Market Value / acciones en cada corte"},
        {"tipo": "mecanico", "etiqueta": "Retorno de la cartera", "valor": round(r_idx, 6), "unidad": "ratio",
         "detalle": "media ponderada por los pesos del corte A"},
        {"tipo": "mecanico", "etiqueta": "Peso esperado solo por precio", "valor": round(f["w_modelo"], 6),
         "unidad": "%", "detalle": "w0 · (1 + r_usd) / (1 + r_idx)"},
        {"tipo": "observado", "etiqueta": "Peso en el corte B", "valor": f["w1"], "unidad": "%",
         "fecha": b["as_of"], "fuente": _fuente_corte(b)},
        {"tipo": "mecanico", "etiqueta": "Residuo", "valor": round(f["residuo"], 6), "unidad": "pp",
         "detalle": "w1 observado − peso esperado"},
    ]
    if f["split"]:
        nodos.insert(1, {
            "tipo": "inferido", "etiqueta": f"Split {f['split']}:1 detectado",
            "valor": f["split"], "unidad": "factor",
            "detalle": "cantidad y precio se mueven en proporcion inversa entre cortes consecutivos; "
                       "el retorno se ajusta con esa hipotesis",
            "fuente": "cortes intermedios del mismo fondo (manifest.json)",
        })

    hechos_valor = _por_fecha(por_ticker.get(f["ticker"], []))
    for h in hechos_valor:
        nodos.append({
            "tipo": "inferido", "etiqueta": h.get("titulo") or h["id"],
            "fecha": str(h.get("fecha_anuncio") or h.get("fecha_efecto") or "")[:10] or None,
            "fecha_efecto": str(h.get("fecha_efecto") or "")[:10] or None,
            "detalle": h.get("mecanismo") or h.get("detalle"),
            "fuente": h.get("evidencia"),
            "estado_periodo": h.get("estado_periodo"),
        })

    if f["split"]:
        veredicto = "accion_corporativa"
        explicacion = ("El precio por accion no es comparable entre cortes por un split. "
                       "Se ajusta con el factor detectado (inferido) y el residuo se mide sobre el retorno ajustado.")
    elif f["veredicto"] == "precio":
        veredicto = "precio"
        explicacion = ("El cambio de peso se explica por el precio. El residuo queda en el suelo de "
                       f"redondeo de los pesos publicados (±{UMBRAL_REDONDEO:.2f} pp).")
    elif hechos_valor:
        veredicto = "hecho_documentado"
        explicacion = ("Hay un hecho fechado que cita este valor dentro del periodo. El residuo es "
                       "coherente con el, pero el reparto exacto no se demuestra con estos dos cortes.")
    else:
        veredicto = "sin_causa"
        explicacion = ("El residuo supera el ruido de redondeo y no hay hecho registrado que lo explique. "
                       "Es una pregunta abierta: puede ser indice, fondo o dato.")

    return {
        "clave": f["clave"], "ticker": f["ticker"], "nombre": f["nombre"],
        "divisa": f["divisa"], "w0": f["w0"], "w1": f["w1"], "dw": f["dw"],
        "residuo": f["residuo"], "senal": f["senal"], "veredicto": veredicto,
        "explicacion": explicacion,
        "hechos": [h["id"] for h in hechos_valor],
        "nodos": nodos,
    }


def _cadena_renombrado(r: dict, a: dict, b: dict, por_ticker: dict) -> dict:
    """Cambio de linea o de ticker: el mismo valor con otra clave.

    No es un alta ni una baja. Si se contaran como tales, el visor mostraria dos
    hechos de indice que nunca ocurrieron.
    """
    hechos_valor: list[dict] = []
    for ticker in (r["ticker0"], r["ticker1"]):
        for h in por_ticker.get(str(ticker), []):
            if h not in hechos_valor:
                hechos_valor.append(h)
    hechos_valor = _por_fecha(hechos_valor)

    def _texto_precio(valor) -> str:
        return f"{valor:.2f}" if isinstance(valor, (int, float)) else "sin precio"

    nodos = [
        {"tipo": "observado", "etiqueta": f"Peso en el corte A ({r['ticker0']})",
         "valor": r["w0"], "unidad": "%", "fecha": a["as_of"], "fuente": _fuente_corte(a)},
        {"tipo": "inferido",
         "etiqueta": f"Misma empresa: el ticker pasa de {r['ticker0']} a {r['ticker1']}",
         "detalle": (f"{r['motivo']}. El precio en USD apenas cambia entre cortes "
                     f"({_texto_precio(r['precio_usd0'])} -> {_texto_precio(r['precio_usd1'])}), "
                     "asi que no es una entrada ni una salida de la cartera."),
         "fuente": "nombre normalizado, divisa y precio comparados entre los dos cortes"},
        {"tipo": "observado", "etiqueta": f"Peso en el corte B ({r['ticker1']})",
         "valor": r["w1"], "unidad": "%", "fecha": b["as_of"], "fuente": _fuente_corte(b)},
    ]
    for h in hechos_valor:
        nodos.append({
            "tipo": "inferido", "etiqueta": h.get("titulo") or h["id"],
            "fecha": str(h.get("fecha_anuncio") or h.get("fecha_efecto") or "")[:10] or None,
            "fecha_efecto": str(h.get("fecha_efecto") or "")[:10] or None,
            "detalle": h.get("mecanismo") or h.get("detalle"),
            "fuente": h.get("evidencia"),
            "estado_periodo": h.get("estado_periodo"),
        })

    return {
        "clave": r["clave1"], "ticker": r["ticker1"], "nombre": r["nombre"],
        "divisa": r["divisa"], "w0": r["w0"], "w1": r["w1"], "dw": r["dw"],
        "residuo": None, "senal": None, "veredicto": "cambio_linea",
        "explicacion": ("El valor no entro ni salio de la cartera: cambio de clave entre los dos cortes. "
                        "Se empareja por nombre, divisa y precio; el residuo del periodo no se le asigna."),
        "hechos": [h["id"] for h in hechos_valor],
        "nodos": nodos,
    }


def _cadena_extremo(fila: dict, corte: dict, tipo: str, por_ticker: dict) -> dict:
    hechos_valor = _por_fecha(por_ticker.get(fila["ticker"], []))
    nodos = [{
        "tipo": "observado",
        "etiqueta": "Peso en el corte " + ("A" if tipo == "baja" else "B"),
        "valor": fila["peso"], "unidad": "%", "fecha": corte["as_of"],
        "fuente": _fuente_corte(corte),
    }]
    for h in hechos_valor:
        nodos.append({
            "tipo": "inferido", "etiqueta": h.get("titulo") or h["id"],
            "fecha": str(h.get("fecha_anuncio") or h.get("fecha_efecto") or "")[:10] or None,
            "fecha_efecto": str(h.get("fecha_efecto") or "")[:10] or None,
            "detalle": h.get("mecanismo") or h.get("detalle"),
            "fuente": h.get("evidencia"),
            "estado_periodo": h.get("estado_periodo"),
        })
    if hechos_valor:
        veredicto = "hecho_documentado"
        explicacion = ("El valor aparece en un solo corte y hay un hecho fechado que lo cita. "
                       "El hecho no prueba por si solo que sea la causa de la entrada o salida.")
    else:
        veredicto = "sin_causa"
        explicacion = ("El valor aparece en un solo corte sin hecho registrado que lo explique. "
                       "Con pesos pequenos es mas probable que sea muestreo del fondo que una decision del indice.")

    return {
        "clave": fila["clave"], "ticker": fila["ticker"], "nombre": fila["nombre"],
        "divisa": fila["divisa"], "w0": fila["peso"] if tipo == "baja" else None,
        "w1": fila["peso"] if tipo == "alta" else None,
        "dw": None, "residuo": None, "senal": None, "veredicto": veredicto,
        "explicacion": explicacion,
        "hechos": [h["id"] for h in hechos_valor],
        "nodos": nodos,
    }


# ----------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="Atribucion de peso entre dos cortes.")
    ap.add_argument("--desde", type=Path, help="CSV del corte inicial")
    ap.add_argument("--hasta", type=Path, help="CSV del corte final")
    ap.add_argument("--salida", type=Path, help="JSON de salida")
    ap.add_argument("--top-cadenas", type=int, default=50, help="cuantas cadenas detalladas generar (50 por defecto)")
    ap.add_argument("--sin-hechos", action="store_true", help="no adjuntar el registro de hechos")
    ap.add_argument("--permitir-mezcla", action="store_true",
                    help="permite comparar fondos distintos (el residuo deja de ser atribuible)")
    args = ap.parse_args()

    if args.desde and args.hasta:
        ruta_a, ruta_b = args.desde, args.hasta
    else:
        manifiesto = json.loads((DIR_SNAPSHOTS / "manifest.json").read_text(encoding="utf-8"))
        if len(manifiesto["snapshots"]) < 2:
            raise SystemExit("Hacen falta al menos dos cortes en datos/snapshots/manifest.json.")
        a, b = manifiesto["snapshots"][-2], manifiesto["snapshots"][-1]
        ruta_a = DIR_SNAPSHOTS / a["archivo"]
        ruta_b = DIR_SNAPSHOTS / b["archivo"]

    a = leer_snapshot(ruta_a.resolve())
    b = leer_snapshot(ruta_b.resolve())
    print(f"corte A: {a['archivo']}  as_of={a['as_of']}  {a['n']} valores  suma={a['peso_total']:.2f}%")
    print(f"corte B: {b['archivo']}  as_of={b['as_of']}  {b['n']} valores  suma={b['peso_total']:.2f}%")

    if a["fondo_codigo"] != b["fondo_codigo"] and not args.permitir_mezcla:
        raise SystemExit(
            f"\nLos cortes son de fondos distintos ({a['fondo_codigo']} → {b['fondo_codigo']}).\n"
            "Mezclar vehiculos mete en el residuo la diferencia de metodologia de replicacion,\n"
            "que no es un hecho del indice. Usa dos cortes del mismo fondo.\n"
            "Si solo quieres explorar, anade --permitir-mezcla y el JSON quedara marcado."
        )

    a["as_of"] = a["as_of"] or ruta_a.stem[:10]
    b["as_of"] = b["as_of"] or ruta_b.stem[:10]

    splits = detectar_splits(a, b)
    if splits:
        print(f"splits detectados: {len(splits)} valores " +
              ", ".join(f"{c.split('|')[0]} x{v['factor']}" for c, v in sorted(splits.items())))

    resultado = atribuir(a, b, splits)

    hechos = [] if args.sin_hechos else hechos_del_periodo(cargar_hechos(), a["as_of"], b["as_of"])
    hechos = anotar_afectados(hechos, resultado["empresas"], resultado["altas"], resultado["bajas"],
                              b["as_of"], resultado["renombrados"])
    cadenas = construir_cadenas(a, b, resultado, hechos, args.top_cadenas)

    salida = {
        "generado": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "metodo": {
            "identidad": "w1 = w0 * (1 + r_usd) / (1 + r_idx) * e",
            "r_usd": "precio_usd = Market Value / acciones (Market Value esta en USD); r_usd = precio_usd_1 / precio_usd_0 - 1",
            "r_idx": "retorno de la cartera ponderado por los pesos del corte A (solo valores con retorno creible)",
            "residuo": "w1 observado - w_modelo; recoge efecto indice (alta/baja, float, ampliacion, tope) y efecto fondo",
            "splits": "detectados comparando cantidad y precio entre cortes consecutivos del mismo fondo",
            "umbral_senal_pp": UMBRAL_SENAL,
            "umbral_redondeo_pp": UMBRAL_REDONDEO,
            "retorno_min": RETORNO_MIN,
            "retorno_max": RETORNO_MAX,
        },
        "cortes": {
            "a": {k: a[k] for k in ("archivo", "fondo", "fondo_codigo", "as_of", "sha256", "n", "peso_total", "colisiones_ticker")},
            "b": {k: b[k] for k in ("archivo", "fondo", "fondo_codigo", "as_of", "sha256", "n", "peso_total", "colisiones_ticker")},
        },
        **resultado,
        "hechos": hechos,
        "cadenas": cadenas,
    }
    salida.pop("_fx_disponible", None)

    destino = args.salida or DIR_SALIDA / f"{a['as_of']}__{b['as_of']}.json"
    destino = destino if destino.is_absolute() else RAIZ / destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    k = salida["kpis"]
    print(f"indice: {salida['indice']['retorno_usd'] * 100:+.2f}% en {salida['indice']['dias']} dias")
    print(f"comunes={k['n_comunes']}  altas={k['n_solo_b']}  bajas={k['n_solo_a']}  "
          f"renombrados={k['n_renombrados']}  splits={k['n_splits']}")
    print(f"cuota explicada (|dw|>{UMBRAL_SENAL:g} pp)={k['cuota_explicada'] * 100:.1f}%  "
          f"total={k['cuota_explicada_total'] * 100:.1f}%")
    print(f"control de cierre (debe ser 0): {k['control_cierre_pp']:+.6f} pp  "
          f"residuos con senal={k['n_residuos_senal']}  p99={k['residuo_p99_pp']} pp")
    for aviso in salida["avisos"]:
        print(f"  ! {aviso}")
    print(f"-> {destino.relative_to(RAIZ)}  ({len(salida['empresas'])} empresas, "
          f"{len(hechos)} hechos, {len(cadenas)} cadenas)")


if __name__ == "__main__":
    main()
