# MSCI World · cartera y visualizador

Proyecto personal para explorar las posiciones del índice MSCI World en el corte actual.

## Archivos

| Archivo | Descripción |
|---|---|
| `msci_world_holdings_2026-11-30.csv` | 1.200 empresas con fecha de corte, empresa, ticker, categoría, peso (%) y fuente. Separador `;`, UTF-8 con BOM. |
| `visualizador_msci_world.html` | Visor web que carga el CSV desde el equipo y dibuja 6 gráficos + tabla buscable. |
| `scripts/generar_csv.py` | Script usado para construir el CSV a partir de las páginas de holdings descargadas. |

## Uso del visualizador

1. Abre `visualizador_msci_world.html` en el navegador (doble clic, sin servidor).
2. Clic en **Cargar CSV** y selecciona `msci_world_holdings_2026-11-30.csv`.
3. Se calculan automáticamente los KPI, los gráficos y la tabla.

Requiere internet la primera vez para cargar ECharts desde CDN (`jsdelivr`). Después queda en caché.

## Preguntas que responde cada gráfico

| # | Pregunta | Visualizador |
|---|---|---|
| 1 | ¿Cuáles son las 20 empresas con mayor peso? | Barra horizontal |
| 2 | ¿Qué categorías concentran más peso? | Treemap |
| 3 | ¿Cuánto acumulan las primeras 10, 50 y 100 empresas? | Curva de Pareto |
| 4 | ¿Cómo se distribuyen los 1.200 pesos? | Histograma por tramos |
| 5 | ¿Qué parte son micro-posiciones (< 0,05 %)? | Donut por tramos |
| 6 | ¿Cómo cae el peso al bajar en el ranking? | Scatter rango vs peso (log-log) |

Además, una tabla filtrable y ordenable de las 1.200 empresas.

## Datos y limitaciones

- Fuente: cartera publicada por **Lightyear** con datos de **iShares Core MSCI World UCITS ETF (SWDA / IE00B4L5Y983, BlackRock)** al **30-nov-2026**. El CSV directo de iShares devolvió HTTP 400 desde el entorno de generación, por lo que se usó esta fuente alternativa.
- El ETF replica el MSCI World con metodología optimizada: los pesos pueden diferir unas décimas del índice oficial.
- Suma de pesos: **99,60 %**; el resto es efectivo/liquidez, excluido del archivo.
- `categoria` es la clasificación de Lightyear, **no GICS**. No hay ISIN, país ni valor de mercado.
- El corte es único (sin serie histórica mensual): el histórico de componentes del MSCI World es un producto de pago.

## Regenerar el CSV

Descarga las 7 páginas de `https://lightyear.com/en/etf/SWDA:LSE/holdings[/N]` como `page_1.html` … `page_7.html` y ejecuta:

```powershell
python scripts/generar_csv.py --pages-dir <carpeta> --output msci_world_holdings_AAAA-MM-DD.csv --fecha AAAA-MM-DD
```
