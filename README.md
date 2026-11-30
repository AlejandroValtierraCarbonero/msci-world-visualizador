# MSCI World · cartera y visualizador

Proyecto personal para explorar las posiciones del índice MSCI World y, sobre todo, **explicar por qué cambian**.

**Objetivo:** no predecir el futuro, sino explicar el pasado — mostrar la cadena de hechos fechados que ha llevado a que un peso sea hoy lo que es. El diseño, las fuentes gratuitas verificadas, el modelo de atribución y las fases están en [`docs/fuentes-y-hallazgos.md`](docs/fuentes-y-hallazgos.md).

## Archivos

| Archivo | Descripción |
|---|---|
| `msci_world_holdings_2026-11-30.csv` | 1.200 empresas con fecha de corte, empresa, ticker, categoría, peso (%) y fuente. Separador `;`, UTF-8 con BOM. |
| `visualizador_msci_world.html` | Visor web con dos pestañas: **Cartera** (6 gráficos + tabla del CSV) y **¿Por qué cambió?** (atribución entre dos cortes). |
| `scripts/generar_csv.py` | Construye el CSV a partir de las páginas de holdings descargadas. |
| `scripts/capturar_snapshot.py` | Descarga la cartera de iShares/URTH, calcula SHA-256 y la registra en `datos/snapshots/manifest.json`. |
| `scripts/atribucion.py` | Motor de atribución: compara dos cortes del **mismo fondo**, separa precio, residuo, splits y cambios de línea, y escribe `datos/atribucion/*.json`. |
| `scripts/revisiones_msci.py` | Parsea la lista pública de MSCI (altas/bajas por país) a `datos/revisiones/*.json`. |
| `scripts/casos.py` | Inventario de casos curiosos: consulta lo contado, busca conexiones y registra casos y conjuntos. |
| `casos/` | Memoria del agente: `inventario.json`, `INDICE.md` y el esquema de borradores. |
| `.opencode/agents/casos-curiosos.md` | Agente que encuentra y cuenta un caso nuevo por uso. |
| `.opencode/commands/caso-curioso.md` | Comando `/caso-curioso` para lanzar al agente. |
| `datos/snapshots/` | 5 cortes verificados (URTH y SWDA) con hash SHA-256 y manifiesto. |
| `datos/atribucion/` | Un JSON autocontenido por par de cortes: el único archivo que carga la pestaña "¿Por qué cambió?". |
| `datos/fx/` | Tipos de cambio del día de cada corte (Frankfurter), para el desglose opcional en divisa local. |
| `hechos/` | Registro de hechos documentados en YAML: fechas de anuncio y efecto, mecanismo, evidencia, relación causal. |
| `docs/fuentes-y-hallazgos.md` | **Documento de diseño.** Objetivo, fuentes gratuitas verificadas, modelo, hallazgos y fases. |

## Uso del visualizador

### Pestaña Cartera (corte único)

1. Abre `visualizador_msci_world.html` en el navegador (doble clic, sin servidor).
2. Clic en **Cargar CSV de cartera** y selecciona `msci_world_holdings_2026-11-30.csv`.
3. Se calculan los KPI, los gráficos y la tabla buscable.

| # | Pregunta | Gráfico |
|---|---|---|
| 1 | ¿Cuáles son las 20 empresas con mayor peso? | Barra horizontal |
| 2 | ¿Qué categorías concentran más peso? | Treemap |
| 3 | ¿Cuánto acumulan las primeras 10, 50 y 100 empresas? | Curva de Pareto |
| 4 | ¿Cómo se distribuyen los 1.200 pesos? | Histograma por tramos |
| 5 | ¿Qué parte son micro-posiciones (< 0,05 %)? | Donut por tramos |
| 6 | ¿Cómo cae el peso al bajar en el ranking? | Scatter rango vs peso (log-log) |

### Pestaña ¿Por qué cambió? (dos cortes)

1. Genera un JSON de atribución (ver abajo) o usa uno de `datos/atribucion/`.
2. Clic en **Cargar análisis (JSON)** y selecciona el archivo.
3. La pestaña muestra: mayores movimientos de peso, cascada de un valor, cadena de hechos, **índice inverso hecho → valores afectados**, altas y bajas, residuos y la tabla completa.

Cada dato lleva tres fechas cuando existen (`as_of`, anuncio, efecto) y una etiqueta de honestidad que **nunca se mezcla**:

- **Observado** — publicado en un corte o en una fuente fechada.
- **Mecánico** — aritmética de la identidad de pesos.
- **Inferido** — hay evidencia, pero los dos cortes no lo prueban.
- **Especulado** — contexto; nunca se presenta como causa.

## Agente de casos curiosos

`/caso-curioso` (o el agente `casos-curiosos`) busca **un** caso curioso nuevo por uso, lo cuenta en lenguaje llano y lo apunta en `casos/inventario.json`. El índice legible es `casos/INDICE.md`.

- Cada uso añade un caso atómico. Si la historia conecta con casos anteriores, añade **un** conjunto que las encadena; un conjunto puede entrar en otro, sin límite de profundidad y sin ciclos.
- `scripts/casos.py` evita repeticiones por huella y por parecido, y `candidatos` marca lo ya contado.
- Reglas: números verificados en el JSON, etiquetas de honestidad sin mezclar, sin pronósticos y sin comparar fondos distintos.

El esquema de los borradores y los comandos están en [`casos/README.md`](casos/README.md).

## Regenerar los datos

Capturar un corte nuevo:

```powershell
python scripts/capturar_snapshot.py --fondo urth
```

Atribuir entre dos cortes del **mismo fondo**:

```powershell
python scripts/atribucion.py `
  --desde datos/snapshots/2026-10-09_urth.csv `
  --hasta datos/snapshots/2026-11-27_urth.csv `
  --salida datos/atribucion/2026-10-09__2026-11-27.json
```

Regenerar el CSV del corte único:

```powershell
python scripts/generar_csv.py --pages-dir <carpeta> --output msci_world_holdings_AAAA-MM-DD.csv --fecha AAAA-MM-DD
```

## Datos y limitaciones

- El CSV de cartera viene de **Lightyear** con datos de **iShares Core MSCI World UCITS ETF (SWDA / IE00B4L5Y983, BlackRock)** al **30-nov-2026**; el CSV directo de iShares devolvió HTTP 400 desde el entorno de generación y se usó esta fuente alternativa.
- El ETF replica el MSCI World con metodología optimizada: los pesos pueden diferir unas décimas del índice oficial.
- Suma de pesos del CSV: **99,60 %**; el resto es efectivo/liquidez, excluido.
- `categoria` es la clasificación de Lightyear, **no GICS**. No hay ISIN, país ni valor de mercado en ese archivo.
- Los snapshots de iShares sí traen sector GICS, país, divisa, precio y número de acciones; el precio en USD se deriva como `Market Value / Shares`.
- **Nunca se comparan fondos distintos en una misma serie.** El residuo de una comparación URTH vs SWDA mide el artefacto entre fondos, no un hecho del índice. `atribucion.py` bloquea la mezcla salvo `--permitir-mezcla`.
- El histórico oficial de componentes del MSCI World es de pago; aquí se reconstruye entre anclas gratuitas y se **mide** el error en cada ancla en lugar de esconderlo.
