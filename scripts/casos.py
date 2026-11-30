#!/usr/bin/env python3
"""Inventario de casos curiosos del visor MSCI World.

El agente `casos-curiosos` usa este script para no repetirse: consulta lo ya
contado, busca conexiones con casos anteriores y registra un caso atomico (y,
si procede, un caso conjunto que encadena varios) en `casos/inventario.json`.

Uso:
  python scripts/casos.py estado
  python scripts/casos.py candidatos
  python scripts/casos.py conectar --entidades NVDA --etiquetas precio
  python scripts/casos.py registrar casos/entrada.json --consumir
  python scripts/casos.py validar
  python scripts/casos.py indice
  python scripts/casos.py grafo

El JSON de entrada para `registrar` se describe en `casos/README.md`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

for _flujo in (sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

RAIZ = Path(__file__).resolve().parent.parent
DIR_DATOS = RAIZ / "datos" / "atribucion"
DIR_CASOS = Path(os.environ.get("CASOS_DIR", RAIZ / "casos"))
INVENTARIO = DIR_CASOS / "inventario.json"
INDICE = DIR_CASOS / "INDICE.md"

HONESTIDAD = ("observado", "mecanico", "inferido", "especulado")
TIPOS_EVIDENCIA = ("dato", "hecho", "fuente", "calculo")
RE_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RE_ID = re.compile(r"^[cj]-\d{4,}-[a-z0-9-]+$")
RE_REGISTRO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class ErrorInventario(Exception):
    pass


# ------------------------------------------------------------------ utilidades

def ahora() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slug(texto: str, maxlen: int = 48) -> str:
    """'¿Por qué cambió NVDA?' -> 'por-que-cambio-nvda'."""
    s = unicodedata.normalize("NFKD", texto or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    s = re.sub(r"-{2,}", "-", s)
    return s[:maxlen].strip("-")


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(RAIZ)).replace("\\", "/")
    except ValueError:
        return str(p)


def _leer_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErrorInventario(f"No existe: {p}") from None
    except json.JSONDecodeError as e:
        raise ErrorInventario(f"JSON invalido en {p}: {e}") from None


def _escribir_json(p: Path, datos: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _texto(valor, campo: str, minimo: int, maximo: int) -> str:
    if not isinstance(valor, str):
        raise ErrorInventario(f"'{campo}' debe ser texto.")
    valor = valor.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not (minimo <= len(valor) <= maximo):
        raise ErrorInventario(f"'{campo}' debe tener entre {minimo} y {maximo} caracteres.")
    return valor


def _texto_linea(valor, campo: str, minimo: int, maximo: int) -> str:
    valor = _texto(valor, campo, minimo, maximo)
    return re.sub(r"\s+", " ", valor)


def _lista(valor) -> list[str]:
    if not valor:
        return []
    return [x.strip() for x in str(valor).split(",") if x.strip()]


def _lista_textos(valor, campo: str, minimo: int, maximo: int) -> list[str]:
    if not isinstance(valor, list):
        raise ErrorInventario(f"'{campo}' debe ser una lista.")
    out: list[str] = []
    for item in valor:
        if not isinstance(item, str):
            raise ErrorInventario(f"'{campo}' solo admite textos.")
        item = item.strip()
        if not item:
            continue
        if len(item) > 160:
            raise ErrorInventario(f"'{campo}': un elemento supera 160 caracteres.")
        if item not in out:
            out.append(item)
    if not (minimo <= len(out) <= maximo):
        raise ErrorInventario(f"'{campo}' debe tener entre {minimo} y {maximo} elementos.")
    return out


def _slug_campo(valor, campo: str, default: str | None = None) -> str:
    if valor is None:
        if default is not None:
            return default
        raise ErrorInventario(f"Falta '{campo}'.")
    if not isinstance(valor, str):
        raise ErrorInventario(f"'{campo}' debe ser texto.")
    s = slug(valor, 80)
    if not s:
        raise ErrorInventario(f"'{campo}' no puede estar vacio.")
    return s


def _honestidad(valor) -> list[str]:
    items = _lista_textos(valor, "etiquetas_honestidad", 1, 4)
    out: list[str] = []
    for item in items:
        normal = slug(item, 30)
        if normal not in HONESTIDAD:
            raise ErrorInventario(
                f"Etiqueta de honestidad desconocida: '{item}'. Usa {', '.join(HONESTIDAD)}."
            )
        if normal not in out:
            out.append(normal)
    return out


def _validar_ref(ref: str) -> None:
    ref = ref.strip()
    if ref.startswith(("http://", "https://")):
        return
    ruta = ref.split("#", 1)[0].split("?", 1)[0]
    p = (RAIZ / ruta).resolve()
    try:
        p.relative_to(RAIZ.resolve())
    except ValueError:
        raise ErrorInventario(f"La evidencia apunta fuera del proyecto: {ref}") from None
    if not p.exists():
        raise ErrorInventario(f"No existe la evidencia local: {ref}")


def _evidencia(valor) -> list[dict]:
    if not isinstance(valor, list) or not (1 <= len(valor) <= 30):
        raise ErrorInventario("'evidencia' debe ser una lista de 1 a 30 elementos.")
    out = []
    for i, item in enumerate(valor):
        if not isinstance(item, dict):
            raise ErrorInventario(f"evidencia[{i}] debe ser un objeto.")
        tipo = slug(str(item.get("tipo") or ""), 20)
        if tipo not in TIPOS_EVIDENCIA:
            raise ErrorInventario(f"evidencia[{i}].tipo invalido. Usa {', '.join(TIPOS_EVIDENCIA)}.")
        ref = _texto(item.get("ref"), f"evidencia[{i}].ref", 3, 600)
        detalle = _texto(item.get("detalle"), f"evidencia[{i}].detalle", 3, 1200)
        _validar_ref(ref)
        out.append({"tipo": tipo, "ref": ref, "detalle": detalle})
    return out


def _union(listas) -> list[str]:
    out: list[str] = []
    for lista in listas:
        for item in lista:
            if item not in out:
                out.append(item)
    return out


def _cant(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


# ------------------------------------------------------------------ inventario

def inventario_vacio() -> dict:
    return {"version": 1, "actualizado": ahora(), "casos": [], "conjuntos": []}


def cargar_inventario() -> dict:
    if not INVENTARIO.exists():
        return inventario_vacio()
    inv = _leer_json(INVENTARIO)
    if not isinstance(inv, dict):
        raise ErrorInventario(f"{_rel(INVENTARIO)} no contiene un objeto JSON.")
    inv.setdefault("version", 1)
    inv.setdefault("actualizado", ahora())
    inv.setdefault("casos", [])
    inv.setdefault("conjuntos", [])
    return inv


def todos(inv: dict) -> list[dict]:
    return inv["casos"] + inv["conjuntos"]


def por_id(inv: dict) -> dict[str, dict]:
    return {x["id"]: x for x in todos(inv)}


def _similitud(a: dict, b: dict) -> float:
    ea, eb = set(a.get("entidades", [])), set(b.get("entidades", []))
    if not ea or not eb:
        return 0.0
    je = len(ea & eb) / len(ea | eb)
    ta, tb = set(a.get("etiquetas", [])), set(b.get("etiquetas", []))
    jt = len(ta & tb) / len(ta | tb) if (ta | tb) else 0.0
    return 0.6 * je + 0.4 * jt


def _profundidad(inv: dict, ids: dict[str, dict] | None = None) -> int:
    ids = ids or por_id(inv)
    memo: dict[str, int] = {}

    def d(i: str, pila: set[str]) -> int:
        if i in memo:
            return memo[i]
        x = ids.get(i)
        if not x or x.get("tipo") != "conjunto" or i in pila:
            return 0
        pila = pila | {i}
        memo[i] = 1 + max((d(m, pila) for m in x.get("miembros", [])), default=0)
        return memo[i]

    return max((d(i, set()) for i in ids), default=0)


def _normalizar(entrada, inv: dict) -> dict:
    if not isinstance(entrada, dict):
        raise ErrorInventario("El borrador debe ser un objeto JSON.")
    tipo = entrada.get("tipo")
    if tipo not in ("caso", "conjunto"):
        raise ErrorInventario("'tipo' debe ser 'caso' o 'conjunto'.")
    out = {
        "tipo": tipo,
        "titulo": _texto_linea(entrada.get("titulo"), "titulo", 8, 180),
        "resumen": _texto(entrada.get("resumen"), "resumen", 40, 3000),
        "gancho": _slug_campo(entrada.get("gancho"), "gancho", None if tipo == "caso" else "conjunto"),
        "etiquetas": list(dict.fromkeys(
            slug(x, 40) for x in _lista_textos(entrada.get("etiquetas"), "etiquetas", 1, 12)
        )),
        "etiquetas_honestidad": _honestidad(entrada.get("etiquetas_honestidad")),
        "evidencia": _evidencia(entrada.get("evidencia")),
        "huella": _slug_campo(entrada.get("huella"), "huella"),
    }
    if tipo == "caso":
        out["hallazgo"] = _texto(entrada.get("hallazgo"), "hallazgo", 10, 500)
        out["entidades"] = _lista_textos(entrada.get("entidades", []), "entidades", 0, 20)
        out["hechos"] = _lista_textos(entrada.get("hechos", []), "hechos", 0, 20)
    else:
        out["hilo"] = _texto(entrada.get("hilo"), "hilo", 10, 1000)
        miembros = _lista_textos(entrada.get("miembros"), "miembros", 2, 30)
        ids = por_id(inv)
        for m in miembros:
            if m not in ids:
                raise ErrorInventario(f"Miembro inexistente: {m}")
        out["miembros"] = miembros
        objetos = [ids[m] for m in miembros]
        out["entidades"] = _union([m.get("entidades", []) for m in objetos])
        out["hechos"] = _union([m.get("hechos", []) for m in objetos])
    return out


def _errores_registro(x: dict, tipo: str, ids: dict[str, dict]) -> list[str]:
    errores: list[str] = []
    pref = x.get("id", "?")

    def err(msg: str) -> None:
        errores.append(f"{pref}: {msg}")

    id_ = x.get("id")
    if not isinstance(id_, str) or not RE_ID.match(id_):
        err("id invalido")
    else:
        if tipo == "caso" and not id_.startswith("c-"):
            err("el id de un caso debe empezar por c-")
        if tipo == "conjunto" and not id_.startswith("j-"):
            err("el id de un conjunto debe empezar por j-")
    if not isinstance(x.get("n"), int) or x["n"] < 1:
        err("n invalido")
    if not isinstance(x.get("registrado"), str) or not RE_REGISTRO.match(x["registrado"]):
        err("registrado invalido")
    for campo, minimo in (("titulo", 3), ("resumen", 10), ("gancho", 2), ("huella", 3)):
        v = x.get(campo)
        if not isinstance(v, str) or len(v.strip()) < minimo:
            err(f"{campo} vacio o corto")
    for campo in ("gancho", "huella"):
        v = x.get(campo)
        if isinstance(v, str) and v and not RE_SLUG.match(v):
            err(f"{campo} no es un slug valido")
    for campo in ("etiquetas", "etiquetas_honestidad", "entidades", "hechos"):
        v = x.get(campo)
        if not isinstance(v, list) or any(not isinstance(i, str) for i in v):
            err(f"{campo} debe ser una lista de textos")
    et = x.get("etiquetas")
    if isinstance(et, list) and not (1 <= len(et) <= 20):
        err("etiquetas fuera de rango")
    hon = x.get("etiquetas_honestidad")
    if isinstance(hon, list) and (not hon or any(h not in HONESTIDAD for h in hon)):
        err("etiquetas_honestidad invalidas")
    ev = x.get("evidencia")
    if not isinstance(ev, list) or not (1 <= len(ev) <= 30):
        err("evidencia debe tener entre 1 y 30 elementos")
    else:
        for i, item in enumerate(ev):
            if not isinstance(item, dict):
                err(f"evidencia[{i}] no es un objeto")
                continue
            if item.get("tipo") not in TIPOS_EVIDENCIA:
                err(f"evidencia[{i}].tipo invalido")
            for k in ("ref", "detalle"):
                if not isinstance(item.get(k), str) or len(item[k].strip()) < 3:
                    err(f"evidencia[{i}].{k} invalido")
            ref = item.get("ref")
            if isinstance(ref, str) and ref.strip():
                try:
                    _validar_ref(ref)
                except ErrorInventario as e:
                    err(f"evidencia[{i}]: {e}")
    if tipo == "caso":
        if not isinstance(x.get("hallazgo"), str) or len(x["hallazgo"].strip()) < 5:
            err("hallazgo vacio")
    else:
        if not isinstance(x.get("hilo"), str) or len(x["hilo"].strip()) < 5:
            err("hilo vacio")
        miembros = x.get("miembros")
        if not isinstance(miembros, list) or not (2 <= len(miembros) <= 30):
            err("miembros debe tener entre 2 y 30 elementos")
        else:
            if len(set(miembros)) != len(miembros):
                err("miembros duplicados")
            for m in miembros:
                if m == id_:
                    err("un conjunto no puede contenerse a si mismo")
                elif m not in ids:
                    err(f"miembro inexistente: {m}")
    return errores


def _errores_ciclos(ids: dict[str, dict]) -> list[str]:
    estado: dict[str, int] = {}
    errores: list[str] = []

    def visit(i: str, pila: list[str]) -> None:
        if estado.get(i) == 1:
            errores.append("ciclo de conjuntos: " + " -> ".join(pila + [i]))
            return
        if estado.get(i) == 2:
            return
        estado[i] = 1
        for m in ids[i].get("miembros", []) if ids[i].get("tipo") == "conjunto" else []:
            if m in ids:
                visit(m, pila + [i])
        estado[i] = 2

    for i in ids:
        visit(i, [])
    return errores


def validar_inventario(inv: dict) -> list[str]:
    if not isinstance(inv, dict):
        return ["El inventario no es un objeto JSON."]
    errores: list[str] = []
    if not isinstance(inv.get("version"), int):
        errores.append("version invalida")
    casos, conjuntos = inv.get("casos"), inv.get("conjuntos")
    if not isinstance(casos, list):
        errores.append("casos no es una lista")
        casos = []
    if not isinstance(conjuntos, list):
        errores.append("conjuntos no es una lista")
        conjuntos = []
    ids: dict[str, dict] = {}
    huellas: dict[str, str] = {}
    for tipo, lista in (("caso", casos), ("conjunto", conjuntos)):
        for x in lista:
            if not isinstance(x, dict):
                errores.append(f"registro no es objeto: {x!r}")
                continue
            id_ = x.get("id")
            if isinstance(id_, str):
                if id_ in ids:
                    errores.append(f"id duplicado: {id_}")
                ids[id_] = x
            h = x.get("huella")
            if isinstance(h, str):
                if h in huellas:
                    errores.append(f"huella duplicada: {h} ({huellas[h]} y {id_})")
                huellas[h] = str(id_)
    for tipo, lista in (("caso", casos), ("conjunto", conjuntos)):
        for x in lista:
            if isinstance(x, dict):
                errores.extend(_errores_registro(x, tipo, ids))
    errores.extend(_errores_ciclos(ids))
    return errores


def cargar_valido() -> dict:
    inv = cargar_inventario()
    errores = validar_inventario(inv)
    if errores:
        raise ErrorInventario("Inventario invalido:\n- " + "\n- ".join(errores))
    return inv


def _md(x) -> str:
    return str(x).replace("|", "\\|").replace("\n", " ").strip()


def _mid(id_: str) -> str:
    return id_.replace("-", "_")


def _mermaid(inv: dict) -> str:
    lineas = ["```mermaid", "graph LR"]
    if not todos(inv):
        lineas.append('  vacio["Todavia no hay casos"]')
    for x in inv["casos"]:
        texto = x["titulo"].replace('"', "'")[:70]
        lineas.append(f'  {_mid(x["id"])}["{texto}"]')
    for x in inv["conjuntos"]:
        texto = x["titulo"].replace('"', "'")[:70]
        lineas.append(f'  {_mid(x["id"])}{{"{texto}"}}')
        for m in x["miembros"]:
            lineas.append(f'  {_mid(m)} --> {_mid(x["id"])}')
    lineas.append("```")
    return "\n".join(lineas)


def escribir_indice(inv: dict) -> None:
    casos = sorted(inv["casos"], key=lambda x: x.get("n", 0))
    conjuntos = sorted(inv["conjuntos"], key=lambda x: x.get("n", 0))
    lineas = [
        "# Inventario de casos curiosos",
        "",
        f"Actualizado: {inv.get('actualizado', '?')}",
        "",
        f"Casos: {len(casos)} · Conjuntos: {len(conjuntos)} · "
        f"Profundidad máxima: {_profundidad(inv)}",
        "",
        "## Casos",
        "",
    ]
    if casos:
        lineas += [
            "| # | id | caso | gancho | entidades | etiquetas |",
            "|---:|---|---|---|---|---|",
        ]
        for x in casos:
            lineas.append(
                f"| {x['n']} | `{x['id']}` | {_md(x['titulo'])} | `{x.get('gancho', '?')}` | "
                f"{_md(', '.join(x.get('entidades', [])) or '—')} | "
                f"{_md(', '.join(x.get('etiquetas', [])))} |"
            )
    else:
        lineas.append("Todavía no hay casos.")
    lineas += ["", "## Conjuntos", ""]
    if conjuntos:
        lineas += [
            "| # | id | conjunto | miembros | hilo |",
            "|---:|---|---|---|---|",
        ]
        for x in conjuntos:
            lineas.append(
                f"| {x['n']} | `{x['id']}` | {_md(x['titulo'])} | "
                f"{_md(', '.join(x.get('miembros', [])))} | {_md(x.get('hilo', ''))} |"
            )
    else:
        lineas.append("Todavía no hay conjuntos que encadenen casos.")
    lineas += ["", "## Cadenas", ""]
    if conjuntos:
        lineas.append(_mermaid(inv))
    else:
        lineas.append("Todavía no hay cadenas.")
    INDICE.parent.mkdir(parents=True, exist_ok=True)
    INDICE.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _guardar(inv: dict) -> None:
    inv["actualizado"] = ahora()
    escribir_indice(inv)
    _escribir_json(INVENTARIO, inv)


# ------------------------------------------------------------------ candidatos

def _cargar_datos(ruta=None) -> tuple[Path, dict]:
    if ruta is not None:
        p = Path(ruta)
        if not p.is_absolute():
            p = RAIZ / p
        if not p.exists():
            raise ErrorInventario(f"No existe el JSON de atribucion: {p}")
        return p, _leer_json(p)
    archivos = sorted(DIR_DATOS.glob("*.json"))
    if not archivos:
        raise ErrorInventario(
            f"No hay JSON en {_rel(DIR_DATOS)}. Genera uno con scripts/atribucion.py."
        )

    def clave(p: Path):
        try:
            d = _leer_json(p)
        except ErrorInventario:
            return (-1, "")
        return (int(d.get("indice", {}).get("dias") or 0), str(d.get("generado") or ""))

    p = max(archivos, key=clave)
    return p, _leer_json(p)


def _cobertura(inv: dict):
    ent: dict[str, list[str]] = {}
    gancho: dict[tuple[str, str], list[str]] = {}
    hecho: dict[str, list[str]] = {}
    for x in todos(inv):
        for e in x.get("entidades", []):
            ent.setdefault(e, []).append(x["id"])
        if x.get("tipo") == "caso":
            for e in x.get("entidades", []):
                gancho.setdefault((e, x.get("gancho")), []).append(x["id"])
        for h in x.get("hechos", []):
            hecho.setdefault(h, []).append(x["id"])
    return ent, gancho, hecho


def _pct(x, dec: int = 1, signo: bool = False) -> str:
    if x is None:
        return "?"
    return f"{x * 100:+.{dec}f}%" if signo else f"{x * 100:.{dec}f}%"


def _pp(x, dec: int = 2, signo: bool = False) -> str:
    if x is None:
        return "?"
    return f"{x:+.{dec}f} pp" if signo else f"{x:.{dec}f} pp"


def construir_candidatos(d: dict, inv: dict) -> list[dict]:
    ent_uso, gancho_uso, hecho_uso = _cobertura(inv)
    cadenas = {
        c["clave"]: c for c in d.get("cadenas", [])
        if isinstance(c, dict) and c.get("clave")
    }
    umbral = float(d.get("metodo", {}).get("umbral_redondeo_pp") or 0.02)
    cands: list[dict] = []
    vistas: set = set()

    def hechos_de(clave: str) -> list[str]:
        c = cadenas.get(clave)
        if not c:
            return []
        out = []
        for h in c.get("hechos", []):
            if isinstance(h, str):
                out.append(h)
            elif isinstance(h, dict) and h.get("id"):
                out.append(h["id"])
        return list(dict.fromkeys(out))

    def add(prioridad: int, gancho: str, entidad: str, detalle: str,
            hechos=None, clave=None) -> None:
        clave = clave or (entidad, gancho)
        if clave in vistas:
            return
        vistas.add(clave)
        hechos = list(dict.fromkeys(hechos or []))
        cubierto_hecho = gancho == "hecho" and bool(hechos) and all(
            h in hecho_uso for h in hechos
        )
        if cubierto_hecho or (entidad, gancho) in gancho_uso:
            estado = "usado"
        elif entidad in ent_uso:
            estado = "giro-nuevo"
        else:
            estado = "libre"
        cands.append({
            "prioridad": prioridad,
            "gancho": gancho,
            "entidad": entidad,
            "detalle": detalle,
            "hechos": hechos,
            "estado": estado,
        })

    empresas = [e for e in d.get("empresas", [])
                if isinstance(e, dict) and e.get("clave")]

    # El precio se come el cambio: la decision que parece haber tomado alguien no existe.
    precio = [
        e for e in empresas
        if e.get("e") is not None
        and (e.get("w0") or 0) >= 0.2
        and abs(e.get("residuo_pp") or 0) <= umbral
    ]
    for e in sorted(precio, key=lambda x: -abs(x.get("explicado_pp") or 0))[:6]:
        add(
            50 + min(40, int(abs(e.get("explicado_pp") or 0) * 10)),
            "precio", e["ticker"],
            f"dw={_pp(e.get('dw'), 2, True)} · precio={_pp(e.get('explicado_pp'), 3, True)}"
            f" · residuo={_pp(e.get('residuo_pp'), 3, True)} · e={e['e']:.3f}"
            f" · r_usd={_pct(e.get('r_usd'), 1, True)}",
        )

    # El unico residuo que supera el ruido: ¿que hecho hay detras?
    for e in sorted([x for x in empresas if x.get("senal")],
                    key=lambda x: -abs(x.get("residuo_pp") or 0))[:8]:
        hs = hechos_de(e.get("clave"))
        add(
            90, "residuo", e["ticker"],
            f"dw={_pp(e.get('dw'), 2, True)} · residuo={_pp(e.get('residuo_pp'), 4, True)}"
            f" · e={e['e']:.3f} · "
            + (f"hechos: {', '.join(hs)}" if hs else "sin hecho documentado"),
            hechos=hs,
        )

    # Splits: el CSV crudo parece un crash; el retorno ajustado no.
    for e in [x for x in empresas if x.get("split")]:
        add(
            100, "split", e["ticker"],
            f"split x{e['split']} · bruto={_pct(e.get('r_usd_sin_ajustar'), 1, True)}"
            f" vs ajustado={_pct(e.get('r_usd'), 1, True)} · dw={_pp(e.get('dw'), 2, True)}",
        )

    # Cambio de linea: ni alta ni baja, la misma posicion con otro ticker.
    for r in d.get("renombrados", []):
        p0, p1 = r.get("precio_usd0"), r.get("precio_usd1")
        dp = (p1 / p0 - 1) if p0 and p1 else None
        add(
            95, "cambio-de-linea", r.get("ticker1", "?"),
            f"{r.get('ticker0', '?')}->{r.get('ticker1', '?')}"
            f" · peso {r.get('w0', 0):.2f}->{r.get('w1', 0):.2f}"
            f" · precio {_pct(dp, 1, True)} · no es alta/baja",
        )

    # Peso de juguete: dos decimales hacen que 'e' se dispare por redondeo.
    pequenas = [
        e for e in empresas
        if e.get("e") is not None and not e.get("senal")
        and 0 < (e.get("w0") or 0) <= 0.06
        and abs(e.get("dw") or 0) >= 0.01
    ]
    for e in sorted(pequenas, key=lambda x: -abs((x.get("e") or 1) - 1))[:6]:
        add(
            70, "redondeo", e["ticker"],
            f"w0={e.get('w0', 0):.2f} · w1={e.get('w1', 0):.2f}"
            f" · e={e['e']:.3f} · residuo={_pp(e.get('residuo_pp'), 4, True)}"
            " · pesos de 2 decimales",
        )

    # E extremo en peso grande: si el residuo no llega al umbral, no es un hecho.
    grandes = [
        e for e in empresas
        if e.get("e") is not None and (e.get("w0") or 0) >= 0.1
        and abs(e["e"] - 1) >= 0.05
    ]
    for e in sorted(grandes, key=lambda x: -abs(x["e"] - 1))[:6]:
        add(
            55, "e-extremo", e["ticker"],
            f"w0={e.get('w0', 0):.2f} · e={e['e']:.3f}"
            f" · residuo={_pp(e.get('residuo_pp'), 4, True)}"
            " · por debajo del umbral: no es un hecho",
        )

    # Altas y bajas que no tienen cadena: la pregunta es de donde salen.
    for tipo_extremo, lista in (("alta", d.get("altas", [])),
                                ("baja", d.get("bajas", []))):
        for a in lista:
            if (a.get("peso") or 0) < 0.02:
                continue
            c = cadenas.get(a.get("clave"))
            veredicto = c.get("veredicto") if c else None
            if veredicto in (None, "sin_causa"):
                add(
                    60, "sin-causa", a.get("ticker", "?"),
                    f"{tipo_extremo} · peso={a.get('peso', 0):.2f}%"
                    f" · {veredicto or 'sin cadena'} · ¿de dónde sale?",
                )

    # Una baja que si tiene hecho documentado (fusion, etc.).
    for a in d.get("bajas", []):
        c = cadenas.get(a.get("clave"))
        if c and c.get("veredicto") == "hecho_documentado":
            hs = hechos_de(a.get("clave"))
            add(
                85, "salida-documentada", a.get("ticker", "?"),
                f"baja · peso={a.get('peso', 0):.2f}%"
                f" · hechos: {', '.join(hs) or 'sin id'}",
                hechos=hs,
            )

    # Los hechos del periodo, con los valores que tocan.
    tipos_interes = {
        "metodologia", "consulta_metodologia", "revision_indice", "implementacion",
        "opa", "accion_corporativa", "cambio_de_linea", "acuerdo_corporativo",
    }
    for h in d.get("hechos", []):
        if not isinstance(h, dict) or not h.get("id"):
            continue
        afectados = h.get("afectados") or []
        tickers = [a.get("ticker") for a in afectados
                   if isinstance(a, dict) and a.get("ticker")]
        if not tickers and h.get("tipo") not in tipos_interes:
            continue
        add(
            65 + min(20, 5 * len(tickers)), "hecho", h.get("sujeto") or h["id"],
            f"{h.get('tipo', '?')} · anuncio {h.get('fecha_anuncio', '?')}"
            f" · efecto {h.get('fecha_efecto') or '?'}"
            f" · afecta {', '.join(tickers) or 'a nadie identificado'}",
            hechos=[h["id"]], clave=("hecho", h["id"]),
        )

    # La cocina del metodo: el control de cierre y la cuota explicada.
    k = d.get("kpis", {})
    add(
        30, "control", "indice",
        f"cuota explicada={_pct(k.get('cuota_explicada'))}"
        f" · control de cierre={_pp(k.get('control_cierre_pp'), 6, True)}"
        f" · residuos con señal={k.get('n_residuos_senal', '?')}",
        clave=("control", "kpis"),
    )

    for e in empresas:
        if e.get("sospechoso"):
            add(90, "sospechoso", e["ticker"],
                e.get("sin_desglose") or "retorno fuera de rango")

    orden = {"libre": 0, "giro-nuevo": 1, "usado": 2}
    cands.sort(key=lambda c: (orden[c["estado"]], -c["prioridad"], c["entidad"]))
    return cands


# ------------------------------------------------------------------ comandos

def cmd_estado(args) -> None:
    inv = cargar_valido()
    casos, conjuntos = inv["casos"], inv["conjuntos"]
    print(f"Inventario: {_cant(len(casos), 'caso', 'casos')} · "
          f"{_cant(len(conjuntos), 'conjunto', 'conjuntos')}"
          f" · profundidad máxima {_profundidad(inv)}")
    if not casos and not conjuntos:
        print("Todavía no hay nada. Ejecuta `candidatos` y elige un gancho libre.")
    ultimos = sorted(todos(inv), key=lambda x: x.get("registrado", ""), reverse=True)[:5]
    if ultimos:
        print("\nÚltimos:")
        for x in ultimos:
            print(f'  {x["id"]:<50} {x["titulo"]}')
    ent = Counter(e for x in todos(inv) for e in x.get("entidades", []))
    tags = Counter(t for x in todos(inv) for t in x.get("etiquetas", []))
    if ent:
        print("\nEntidades más usadas: "
              + ", ".join(f"{k}({v})" for k, v in ent.most_common(8)))
    if tags:
        print("Etiquetas más usadas: "
              + ", ".join(f"{k}({v})" for k, v in tags.most_common(8)))
    try:
        _, d = _cargar_datos(args.datos)
    except ErrorInventario:
        return
    top = sorted(d.get("empresas", []), key=lambda x: -abs(x.get("dw") or 0))[:20]
    usadas = set(ent)
    cubiertas = sum(1 for e in top if e.get("ticker") in usadas)
    print(f"\nCobertura del top 20 por |dw|: {cubiertas}/20")


def cmd_candidatos(args) -> None:
    ruta, d = _cargar_datos(args.datos)
    inv = cargar_valido()
    cands = construir_candidatos(d, inv)
    if args.json:
        print(json.dumps(cands, ensure_ascii=False, indent=2))
        return
    a = d.get("cortes", {}).get("a", {})
    b = d.get("cortes", {}).get("b", {})
    print(f"Datos: {_rel(ruta)}"
          f" ({a.get('as_of', '?')} -> {b.get('as_of', '?')},"
          f" {d.get('indice', {}).get('dias', '?')} días,"
          f" {len(d.get('empresas', []))} empresas)")
    print(f"Inventario: {_cant(len(inv['casos']), 'caso', 'casos')} · "
          f"{_cant(len(inv['conjuntos']), 'conjunto', 'conjuntos')}")
    print()
    etiquetas = {"libre": "[libre]", "giro-nuevo": "[giro]", "usado": "[usado]"}
    for c in cands[:args.limite]:
        print(f'{etiquetas[c["estado"]]:<9} {c["prioridad"]:>3}  '
              f'{c["gancho"]:<16} {str(c["entidad"])[:28]:<28} {c["detalle"]}')
    libres = sum(1 for c in cands if c["estado"] == "libre")
    print(f"\n{len(cands)} ganchos · mostrando {min(args.limite, len(cands))}"
          f" · libres: {libres}")
    print("Elige uno libre (o un giro nuevo) y verifica los números antes de escribirlo.")


def cmd_conectar(args) -> None:
    inv = cargar_valido()
    ent = set(_lista(args.entidades))
    tags = set(_lista(args.etiquetas))
    hs = set(_lista(args.hechos))
    if not (ent or tags or hs):
        raise ErrorInventario("Da al menos --entidades, --etiquetas o --hechos.")
    filas = []
    for x in todos(inv):
        se = ent & set(x.get("entidades", []))
        st = tags & set(x.get("etiquetas", []))
        sh = hs & set(x.get("hechos", []))
        score = 2 * len(se) + len(st) + 2 * len(sh)
        if score >= args.minimo:
            filas.append({
                "id": x["id"],
                "tipo": x["tipo"],
                "titulo": x["titulo"],
                "score": score,
                "comparte_entidades": sorted(se),
                "comparte_etiquetas": sorted(st),
                "comparte_hechos": sorted(sh),
            })
    filas.sort(key=lambda f: (-f["score"], f["id"]))
    if args.json:
        print(json.dumps(filas, ensure_ascii=False, indent=2))
        return
    if not filas:
        print("Sin conexiones con eso. El caso va suelto; no forces un conjunto.")
        return
    print(f"Conexiones ({len(filas)}):")
    for f in filas:
        print(f'  {f["id"]:<48} score={f["score"]:<2} {f["titulo"]}')
        if f["comparte_entidades"]:
            print("      entidades: " + ", ".join(f["comparte_entidades"]))
        if f["comparte_etiquetas"]:
            print("      etiquetas: " + ", ".join(f["comparte_etiquetas"]))
        if f["comparte_hechos"]:
            print("      hechos: " + ", ".join(f["comparte_hechos"]))
    print("\nSi la conexión es real, crea UN conjunto con 2+ miembros y un `hilo`"
          " que explique el mecanismo común (no 'los dos son curiosos').")


def cmd_registrar(args) -> None:
    inv = cargar_valido()
    ruta = Path(args.archivo)
    if not ruta.is_absolute():
        ruta = Path.cwd() / ruta
    entrada = _leer_json(ruta)
    normalizado = _normalizar(entrada, inv)
    tipo = normalizado["tipo"]
    lista = inv["casos"] if tipo == "caso" else inv["conjuntos"]
    n = max((x.get("n", 0) for x in lista), default=0) + 1
    prefijo = "c" if tipo == "caso" else "j"
    base = f"{prefijo}-{n:04d}-{slug(normalizado['titulo']) or 'caso'}"
    ids = por_id(inv)
    id_ = base
    k = 2
    while id_ in ids:
        id_ = f"{base}-{k}"
        k += 1
    normalizado.update({"id": id_, "n": n, "registrado": ahora()})

    aviso = None
    cercano = max(
        ((_similitud(normalizado, x), x) for x in inv["casos"]),
        key=lambda t: t[0],
        default=(0.0, None),
    )
    if tipo == "caso" and cercano[0] >= 0.75:
        if not args.forzar:
            raise ErrorInventario(
                f"Se parece demasiado a {cercano[1]['id']} ({cercano[0]:.2f})."
                " Cambia el ángulo o usa --forzar si de verdad es otro caso."
            )
        aviso = f"se parece a {cercano[1]['id']} ({cercano[0]:.2f})"
    if tipo == "conjunto" and not args.forzar:
        nuevo = set(normalizado["miembros"])
        for x in inv["conjuntos"]:
            viejo = set(x.get("miembros", []))
            if nuevo == viejo:
                raise ErrorInventario(
                    f"Ya existe el conjunto {x['id']} con los mismos miembros."
                    " Añade un eslabón nuevo."
                )
            if nuevo.issubset(viejo):
                raise ErrorInventario(
                    f"Los miembros ya están contenidos en {x['id']};"
                    " un conjunto nuevo debe añadir algo."
                )
    lista.append(normalizado)
    errores = validar_inventario(inv)
    if errores:
        lista.pop()
        raise ErrorInventario(
            "El registro no pasa la validación:\n- " + "\n- ".join(errores)
        )
    _guardar(inv)
    if aviso:
        print(f"AVISO: {aviso}.")
    print(f"OK: {id_} · {_cant(len(inv['casos']), 'caso', 'casos')} · "
          f"{_cant(len(inv['conjuntos']), 'conjunto', 'conjuntos')}"
          " · índice actualizado")
    if args.consumir:
        p = ruta.resolve()
        try:
            p.relative_to(DIR_CASOS.resolve())
        except ValueError:
            print("No se borra el borrador: está fuera de casos/.")
        else:
            if p.name not in ("inventario.json", "INDICE.md", "README.md"):
                p.unlink(missing_ok=True)


def cmd_listar(args) -> None:
    inv = cargar_valido()
    if args.json:
        print(json.dumps(inv, ensure_ascii=False, indent=2))
        return
    if not todos(inv):
        print("Inventario vacío.")
        return
    for x in sorted(inv["casos"], key=lambda x: x.get("n", 0)):
        print(f'{x["id"]:<48} [{x.get("gancho", "?"):<16}] {x["titulo"]}')
    for x in sorted(inv["conjuntos"], key=lambda x: x.get("n", 0)):
        print(f'{x["id"]:<48} [{"conjunto":<16}] {x["titulo"]}'
              f'  <- {", ".join(x.get("miembros", []))}')


def cmd_ver(args) -> None:
    inv = cargar_valido()
    ids = por_id(inv)
    x = ids.get(args.id)
    if not x:
        raise ErrorInventario(f"No existe el id {args.id}.")
    print(json.dumps(x, ensure_ascii=False, indent=2))
    if x["tipo"] == "conjunto":
        print("\nMiembros:")
        for m in x.get("miembros", []):
            y = ids.get(m)
            print(f'  {m:<48} {y["titulo"] if y else "(no existe)"}')
    hijos = [y["id"] for y in inv["conjuntos"] if args.id in y.get("miembros", [])]
    if hijos:
        print("\nConjuntos que lo usan: " + ", ".join(hijos))
    print(f"\nProfundidad máxima del inventario: {_profundidad(inv)}")


def cmd_validar(args) -> None:
    inv = cargar_inventario()
    errores = validar_inventario(inv)
    if errores:
        raise ErrorInventario("Inventario inválido:\n- " + "\n- ".join(errores))
    print(f"OK: {_cant(len(inv['casos']), 'caso', 'casos')} · "
          f"{_cant(len(inv['conjuntos']), 'conjunto', 'conjuntos')}"
          f" · profundidad máxima {_profundidad(inv)}")


def cmd_indice(args) -> None:
    inv = cargar_valido()
    _guardar(inv)
    print(f"Índice actualizado: {_rel(INDICE)}")


def _dot_texto(s) -> str:
    return str(s).replace('"', "'").replace("\n", " ")[:70]


def cmd_grafo(args) -> None:
    inv = cargar_valido()
    if args.dot:
        lineas = ["digraph G {", "  rankdir=LR;"]
        for x in inv["casos"]:
            lineas.append(f'  "{x["id"]}" [label="{_dot_texto(x["titulo"])}"];')
        for x in inv["conjuntos"]:
            lineas.append(
                f'  "{x["id"]}" [shape=hexagon, label="{_dot_texto(x["titulo"])}"];'
            )
            for m in x.get("miembros", []):
                lineas.append(f'  "{m}" -> "{x["id"]}";')
        lineas.append("}")
        print("\n".join(lineas))
    else:
        print(_mermaid(inv))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Inventario de casos curiosos del visor MSCI World."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("estado", help="resumen del inventario")
    e.add_argument("--datos", type=Path, help="JSON de atribución (por defecto, el de ventana más larga)")
    e.set_defaults(func=cmd_estado)

    c = sub.add_parser("candidatos", help="ganchos posibles, marcando lo ya contado")
    c.add_argument("--datos", type=Path, help="JSON de atribución")
    c.add_argument("--json", action="store_true", help="salida JSON")
    c.add_argument("--limite", type=int, default=40, help="cuántos ganchos mostrar")
    c.set_defaults(func=cmd_candidatos)

    x = sub.add_parser("conectar", help="busca casos anteriores que compartan entidades, etiquetas o hechos")
    x.add_argument("--entidades", default="", help="tickers separados por comas")
    x.add_argument("--etiquetas", default="", help="etiquetas separadas por comas")
    x.add_argument("--hechos", default="", help="ids de hechos separados por comas")
    x.add_argument("--minimo", type=int, default=1, help="puntuación mínima")
    x.add_argument("--json", action="store_true", help="salida JSON")
    x.set_defaults(func=cmd_conectar)

    r = sub.add_parser("registrar", help="añade un caso o conjunto desde un JSON")
    r.add_argument("archivo", help="borrador JSON")
    r.add_argument("--consumir", action="store_true", help="borra el borrador tras registrarlo")
    r.add_argument("--forzar", action="store_true", help="permite un caso casi duplicado")
    r.set_defaults(func=cmd_registrar)

    l = sub.add_parser("listar", help="lista casos y conjuntos")
    l.add_argument("--json", action="store_true", help="salida JSON")
    l.set_defaults(func=cmd_listar)

    v = sub.add_parser("ver", help="muestra un registro completo")
    v.add_argument("id")
    v.set_defaults(func=cmd_ver)

    val = sub.add_parser("validar", help="comprueba ids, huellas, miembros y ciclos")
    val.set_defaults(func=cmd_validar)

    i = sub.add_parser("indice", help="regenera casos/INDICE.md")
    i.set_defaults(func=cmd_indice)

    g = sub.add_parser("grafo", help="pinta las cadenas en Mermaid o DOT")
    g.add_argument("--dot", action="store_true", help="salida Graphviz DOT")
    g.set_defaults(func=cmd_grafo)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except ErrorInventario as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
