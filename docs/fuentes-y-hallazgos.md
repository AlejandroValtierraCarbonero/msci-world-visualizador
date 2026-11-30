# Fuentes, hallazgos y diseño

> Documento de trabajo · 30 de noviembre de 2026
> Resultado de la sesión de exploración: qué datos existen gratis, qué se puede demostrar con ellos y cómo construir el "por qué cambió".

---

## 0. Resumen ejecutivo

- **Objetivo:** explicar el pasado, no predecir el futuro. Poder mostrar la cadena de hechos que ha llevado a que un peso sea hoy lo que es.
- **Veredicto:** viable sin pagar nada para la parte **mecánica** (¿por qué cambió este peso?). La serie mensual completa de los ~1.200 constituyentes durante 10 años es producto de pago de MSCI y **no hace falta**: se puede reconstruir con dos anclas + precios + divisas.
- **Lo único irremplazable de pago:** el histórico completo de pesos constituyente a constituyente. Todo lo demás (carteras, precios, FX, altas/bajas, fechas) está disponible gratis y verificado hoy.
- **Estado:** primera rebanada construida y verificada (§8). Motor de atribución, registro de hechos, captura de anclas y pestaña "¿Por qué cambió?" funcionando sobre los cortes disponibles.

---

## 1. Objetivo, formulado con precisión

El visor actual responde **"¿cómo está el índice hoy?"**. Un corte transversal: una foto.

Lo que se quiere responder es **"¿por qué cambió entre ayer y hoy?"**: una película con guion. Eso requiere dos capas que no se pueden mezclar:

| Nivel | Pregunta | Naturaleza | ¿Resoluble? |
|---|---|---|---|
| 1 | ¿Por qué cambió el **peso** de esta empresa? | Aritmética (identidad contable) | Sí, exactamente |
| 2 | ¿Por qué cambió el **retorno** de esta empresa? | Histórica (hechos fechados con evidencia) | Parcialmente, con fuentes |

**Cadena de hechos** = grafo dirigido acíclico donde cada nodo es un hecho fechado con fuente y grado de confianza, y cada arista es un mecanismo declarado. No es una lista de noticias: es una estructura con causa padre.

---

## 2. Estado actual del proyecto

| Archivo | Qué es |
|---|---|
| `msci_world_holdings_2026-11-30.csv` | 1.200 empresas, corte único. Columnas: `fecha_corte;empresa;ticker;categoria;peso_pct;fuente`. |
| `visualizador_msci_world.html` | Visor estático con dos pestañas: **Cartera** (6 gráficos + tabla del CSV) y **¿Por qué cambió?** (atribución desde JSON). Usa ECharts por CDN. |
| `scripts/generar_csv.py` | Convierte páginas HTML de Lightyear en CSV. |
| `scripts/capturar_snapshot.py` | Descarga la cartera de iShares/URTH, calcula SHA-256 y registra el corte en el manifiesto. |
| `scripts/atribucion.py` | Identidad de pesos + `e_i` + splits + cambios de línea + cadenas. Emite un JSON autocontenido. |
| `scripts/revisiones_msci.py` | Parsea la lista pública de MSCI (altas/bajas por país) a JSON. |
| `datos/snapshots/` | **Anclas verificadas** (5 cortes URTH/SWDA) con hash y manifiesto. |
| `datos/atribucion/` | Un JSON por par de cortes del mismo fondo. |
| `hechos/` | Registro YAML de hechos fechados con evidencia y causa padre. |

Limitaciones del CSV actual, que son el bloqueante real de cualquier atribución:

- Sin **ISIN** (los tickers cambian y colisionan entre mercados).
- Sin **país** ni **divisa** → imposible separar el efecto FX.
- Sin **sector GICS** (`categoria` es la clasificación comercial de Lightyear).
- Sin **nº de acciones** ni **free float** → imposible separar recompras y cambios de float.
- Sin **precio** → no se puede comparar peso con retorno.
- **Un solo corte** → no hay variación que explicar.

---

## 3. Fuentes de datos verificadas (30-nov-2026)

### 3.1 Cartera completa en vivo — iShares US, ETF URTH

```
https://www.ishares.com/us/products/239696/ishares-msci-world-etf/latest-holdings.csv
```

- **Estado:** `200 OK`, 209.108 B, 1.297 líneas, corte interno **27-nov-2026**.
- **Requiere** `User-Agent` de navegador. Sin él puede devolver 400.
- **Columnas:** `Ticker, Name, Sector (GICS), Asset Class, Market Value, Weight (%), Notional Value, Quantity, Price, Location (país), Exchange, Currency, FX Rate, Market Currency, Accrual Date`
- **Cubre** ~1.192 posiciones de renta variable, suma de pesos **99,44 %**.
- **Caveats:** el CSV es *siempre el último*; no acepta `?asOfDate=` (probado: devuelve el corte actual). El fondo es estadounidense (urth) y puede diferir unas décimas del SWDA europeo. **No trae ISIN.**

### 3.2 Cartera histórica — Wayback Machine sobre SWDA

Dos patrones de URL archivan la cartera completa del iShares Core MSCI World (SWDA, IE00B4L5Y983), misma estructura de columnas que 3.1 (sin `FX Rate`):

```
https://www.ishares.com/uk/individual/en/products/251882/ishares-core-msci-world-ucits-etf/latest-holdings.csv
https://www.ishares.com/uk/individual/en/products/251882/ishares-msci-world-ucits-etf-acc-fund/1506575576011.ajax?fileType=csv&fileName=SWDA_holdings&dataType=fund
```

Capturas con contenido real (consultado por CDX API, `collapse=digest`):

| Captura | Fecha de la cartera | Tamaño |
|---|---|---|
| 2020-04-02 | — | 73.553 B |
| 2020-11-14 | — | 67.189 B |
| 2021-01-15 | — | 70.553 B |
| 2021-01-29 | — | 67.170 B |
| 2024-11-03 | 2024-10-31 | 225.915 B |
| 2026-10-17 | **2026-10-15** | 198.353 B |

Más capturas de JSON con `asOfDate` (2023-08, 2023-11, 2024-09/10, 2025-01/06/07) sin verificar todavía: varias devuelven página de error de Wayback.

**Conclusión:** la cobertura histórica es **dispersa, no mensual** (6 confirmadas en 6 años). Sirve como anclas, no como serie.

Descarga de una captura concreta (sufijo `id_` = contenido original sin reescritura):

```
https://web.archive.org/web/<timestamp>id_/<url-original>
```

### 3.3 Revisiones de índice — MSCI (público y gratuito)

- **Lista pública de altas/bajas**, PDF por trimestre, parseable con `pypdf`:
  ```
  https://www.msci.com/eqb/gimi/stdindex/MSCI_Nov26_STPublicList.pdf
  ```
  Contiene: fecha de recorte de precios, fecha efectiva, resumen por país y por índice, y la tabla de altas/bajas.
- **Comunicado de prensa** (fechas, cifras, motivo destacado):
  ```
  https://www.msci.com/downloads/documents/press-releases/media-room/MSCI_Nov26_QIRPR.pdf
  ```
- **Anuncio en HTML** (mismo contenido, sin PDF):
  ```
  https://app2.msci.com/webapp/index_ann/DocGet?format=html&lang=en&pub_key=<clave>
  ```

Patrón de fechas por revisión (trimestral: feb / may / ago / nov):

| Hito | Ejemplo nov-2026 |
|---|---|
| Recorte de precios | 20-oct-2026 |
| **Anuncio** | 11-nov-2026, 23:00 CET |
| **Efecto (cierre)** | 30-nov-2026 |
| Composición nueva | 1-dic-2026 |

### 3.4 Precios históricos — Yahoo Finance chart API

```
https://query1.finance.yahoo.com/v8/finance/chart/<TICKER>?period1=<epoch>&period2=<epoch>&interval=1d
```

- Funciona **sin clave** y devuelve precio **en divisa local** + el campo `meta.currency`.
- Probado con éxito: `AAPL` (USD), `SAP.DE` (EUR), `7203.T` (JPY), `NOVO-B.CO` (DKK), `NESN.SW` (CHF), `SHOP.TO` (CAD), `1299.HK` (HKD).
- **Caveats:** API no oficial; puede limitar por volumen (≈1.200 tickers × pocas fechas es asumible, diario para todos no). El sufijo de mercado hay que mapearlo (`Exchange` + `Market Currency` del CSV ayudan, pero no lo resuelven al 100 %).

### 3.5 Tipos de cambio — Frankfurter (BCE)

```
https://api.frankfurter.app/2024-11-01?from=USD&to=EUR,JPY,GBP
```

Sin clave, histórico desde 1999, base BCE. Verificado.

### 3.6 Lo que falló (y por qué)

| Intento | Resultado |
|---|---|
| CSV en dominio **UK** (`/uk/.../latest-holdings.csv`) | `400` · cuerpo gzip: `Unknown site: uk` |
| Endpoint antiguo `.ajax?fileType=csv` en vivo | `200` pero devuelve la **página HTML**, no el CSV |
| Mismo endpoint en dominios `ie/ch/de/nl/fr/it` | HTML o 404 (solo `us` sirve CSV) |
| `stooq.com/q/d/l/` | Devuelve HTML (bloqueo a clientes no-navegador) |
| Regex sobre la página de 3,9 MB para buscar el endpoint | **colgó el proceso** (backtracking catastrófico). Lección: no usar `[^"\s<>]*` sobre HTML grande; usar `Select-String` acotado. |

---

## 4. Lo que NO está disponible gratis

- Serie mensual completa de pesos de los ~1.200 constituyentes (producto de pago de MSCI).
- Histórico de **free float** por valor.
- **Acciones en circulación** global (para EE. UU. sí hay vía SEC EDGAR `companyfacts`; fuera de EE. UU., no de forma sistemática).
- Motivo oficial de cada baja (MSCI publica el hecho —"Deleted"— pero no siempre la razón).

Ninguno de estos impide el nivel 1: se sustituyen por **un residuo medido** en cada ancla.

---

## 5. El modelo

### 5.1 Identidad

Para un índice ponderado por capitalización flotante, entre dos fechas:

```
w_i(t+1) = w_i(t) · (1 + r_i^USD(t,t+1)) / (1 + r_idx(t,t+1)) · e_i(t,t+1)
```

- `w_i` = peso de la empresa *i*
- `r_i^USD` = retorno de la acción **en dólares** (precio local × FX)
- `r_idx` = retorno del índice
- `e_i` = **factor índice**: todo lo que no es mercado

`e_i` se descompone, cuando se puede, en:

| Componente | Cómo se detecta |
|---|---|
| Alta / baja | lista pública MSCI de la revisión |
| Cambio de free float | salto de `e_i` sin alta/baja, persistente |
| Ampliación / recompra | `e_i` se mueve en la dirección del cambio de acciones |
| Tope (capping) | `e_i` empuja hacia abajo a los nombres más grandes |
| Error / metodología del fondo | `e_i` que no se repite ni correlaciona → se muestra como residuo |

### 5.2 Por qué esto elimina la necesidad de snapshots mensuales

Con dos anclas reales `t0` y `t1`:

1. Se **reconstruye** el peso esperado en `t1` aplicando solo precios y FX.
2. Se **mide** `e_i = w_obs(t1) / w_reconstruido(t1)`.
3. `e_i ≈ 1` → no pasó nada salvo el mercado. `e_i ≠ 1` → hay un hecho que explicar, y su magnitud está cuantificada.

Entre anclas, los pesos mensuales se **interpolan con la identidad**, no se inventan. Y en cuanto haya un tercer ancla, el modelo se valida o se rompe: eso es falsabilidad, no narrativa.

### 5.3 Regla de granularidad

Mensual es suficiente: las revisiones son trimestrales y el ruido diario no tiene causa identificable. Los precios solo se necesitan **en las fechas de ancla**, no en serie diaria.

---

## 6. Hallazgos que condicionan el diseño

### 6.1 Tres fechas, no una

Todo dato debe llevar:

- `as_of` — a qué fecha corresponde la cartera/precio
- `publicado` — cuándo lo supimos
- `efectivo` — cuándo surte efecto (solo revisiones)

**Caso real:** el CSV del proyecto está etiquetado `2026-11-30`, pero la revisión de noviembre es efectiva **al cierre** del 30-nov, y los holdings publicados tienen 1-2 días de retraso. El corte `2026-11-30` es, casi con certeza, **pre-rebalance**. Verificado: en el corte del 27-nov, Strategy (MSTR) **sigue dentro** con 0,03 %, y Moderna (MRNA) y Aritzia (ATZ) **no aparecen**.

Si no se separan las tres fechas, la primera cadena sale mal por construcción.

### 6.2 El residuo es la respuesta, no el error

Un `e_i` distinto de 1 **no es un fallo del modelo**: es la huella de un hecho del índice. El visor debe mostrarlo con su magnitud, no esconderlo en un "otros".

### 6.3 No mezclar fondos en una misma serie

Comparando SWDA (15-oct) con URTH (27-nov) aparecen artefactos que no son hechos de mercado:

- **Apple:** peso 5,50 % → 6,08 % (**+0,58 pp**) cuando su precio solo subió **+4,8 %** (342,00 → 358,54). Por la identidad, debería haber subido ~+0,15 pp. El resto es diferencia de metodología/ponderación entre los dos fondos, no un acontecimiento.
- Por eso `e_i` debe calcularse **siempre entre cortes del mismo fondo**, o con un modelo de índice puro (no de cartera de ETF).

### 6.4 El ETF no es el índice

Un ETF optimizado (SWDA replica con muestreo) puede desviarse unas décimas del índice oficial de forma sistemática. El "peso" que muestra el fondo incluye efectivo, colateral y redondeos. Todo eso pertenece al residuo y debe etiquetarse como **"efecto fondo"**, distinto de **"efecto índice"**.

---

## 7. Evidencia numérica recogida

Comparación de los dos cortes guardados en `datos/snapshots/` (1.165 valores en común, suma de pesos 99,44 % en ambos):

| Ticker | Empresa | 15-oct | 27-nov | Δ |
|---|---|---|---|---|
| AAPL | Apple | 5,50 % | 6,08 % | **+0,58 pp** |
| MSFT | Microsoft | 4,17 % | 4,01 % | −0,16 pp |
| NVDA | NVIDIA | 5,47 % | 3,99 % | **−1,48 pp** |
| AMZN | Amazon | 2,70 % | 2,84 % | +0,14 pp |
| GOOGL | Alphabet A | 2,24 % | 1,86 % | −0,38 pp |
| AVGO | Broadcom | 1,70 % | 1,63 % | −0,07 pp |
| META | Meta | 1,77 % | 1,59 % | −0,18 pp |
| GOOG | Alphabet C | 1,77 % | 1,47 % | −0,30 pp |
| TSLA | Tesla | 1,14 % | 1,32 % | +0,18 pp |
| LLY | Eli Lilly | 1,10 % | 1,29 % | +0,19 pp |

**El caso limpio (aritmética pura, sin interpretación):**

> NVDA pierde **1,48 pp** de peso. Su precio pasó de **217,23** a **150,49** USD (**−30,7 %**). Con la identidad, ese movimiento explica prácticamente todo el descenso. Causa mecánica cerrada; queda la pregunta de nivel 2 (*por qué cayó la acción*), que ya es historia, no aritmética.

**El caso con residuo (para enseñar el método):**

> Apple sube **+0,58 pp** pero su precio solo sube **+4,8 %**. El residuo (~+0,4 pp) no es un hecho del índice: es diferencia entre los dos fondos (§6.3). Un visor honesto lo marca como *"efecto fondo / no explicado"*.

**La cadena de la revisión de noviembre 2026:**

| Fecha | Hecho | Fuente |
|---|---|---|
| 20-oct-2026 | Recorte de precios de la revisión | PDF MSCI |
| ~14-oct-2026 | MSCI aprueba la regla de sociedades "no operativas" | MSCI |
| 11-nov-2026 23:00 CET | Anuncio: **+2** altas (Moderna, Aritzia), **−42** bajas (Strategy/MSTR, Nissan, …) | Press release |
| 27-nov-2026 | Corte pre-rebalance: MSTR sigue dentro (0,03 %) | Snapshot URTH |
| 30-nov-2026 cierre | **Efecto**: el ETF vende; los pesos saltan | Lista MSCI |
| 1-dic-2026 | Composición nueva vigente | — |

---

## 8. Diseño propuesto

### 8.1 Estructura de carpetas

```
datos/
  snapshots/
    2026-10-15_swda.csv        # ancla (Wayback)
    2026-11-27_urth.csv        # ancla (iShares US)
  precios/                     # solo fechas de ancla
  fx/
hechos/
  2026-11.yaml                 # registro de hechos del trimestre
docs/
  fuentes-y-hallazgos.md       # este documento
scripts/
  generar_csv.py
  capturar_snapshot.py         # descarga y archiva la cartera del día
  atribucion.py                # calcula e_i y waterfalls
  revisiones_msci.py           # parsea los PDF públicos de revisión
```

### 8.2 Esquema del registro de hechos

```yaml
- id: h-2026-11-11-msci-nov
  fecha_anuncio: 2026-11-11
  fecha_efecto: 2026-11-30
  tipo: revision_indice          # revision_indice | resultados | guidance | ma |
                                 # recompra | ampliacion | regulacion | macro
  sujeto: MSCI World
  detalle:
    altas: [Moderna, Aritzia]
    bajas: 42
    destacadas: ["Strategy (MSTR)", "Nissan Motor"]
  mecanismo: sale del índice -> el ETF vende -> el peso va a 0
  magnitud_pp: null              # se rellena al calcular con las anclas
  evidencia: https://www.msci.com/eqb/gimi/stdindex/MSCI_Nov26_STPublicList.pdf
  confianza: alta                # alta | media | baja
  causa_padre: h-2026-10-14-regla-no-operativas
```

`causa_padre` es lo que convierte la lista en cadena. Sin él, solo hay noticias.

### 8.3 Fases

| Fase | Entregable | Estado |
|---|---|---|
| 0 | Enriquecer el CSV (ISIN, país, divisa, GICS, precio) usando URTH | Hecho en los snapshots (ISIN sigue ausente) |
| 1 | Captura automática mensual + archivo inmutable con hash | Hecho: 5 cortes con SHA-256 y manifiesto |
| 2 | `atribucion.py`: identidad + `e_i` + waterfall por empresa | Hecho y validado (control de cierre = 0) |
| 3 | `hechos/` con el registro y sus fuentes | Hecho: revisión nov-2026 |
| 4 | Vista de cadena en el visor: comparador de fechas, waterfall, grafo | Hecho |
| 5 | Contexto macro etiquetado como contexto, nunca como causa | Pendiente |

### 8.4 Vista de cadena (UI)

1. **Comparador:** dos fechas → retorno de la cartera, cuota explicada por precio, error mediano del top 100 y acciones corporativas.
2. **Waterfall:** clic en una empresa → peso inicial → retorno en USD → retorno del índice → peso esperado → residuo → peso final. Azul = mecánico; ámbar = residuo.
3. **Cadena de un valor:** lista de nodos fechados y etiquetados (observado / mecánico / inferido / especulado), con fuente enlazada. Incluye cadenas para **cambios de línea** (mismo valor, ticker nuevo) y **splits** (detectados por cantidad y precio en cortes consecutivos).
4. **Grafo de hechos:** nodo hecho → nodo efecto, aristas fechadas y clicables hasta la fuente.
5. **Índice inverso hecho → valores:** cada hecho con los valores que cita, su peso antes/después, el veredicto de su cadena y un enlace para abrirla. Los hechos que no afectan a ningún valor se declaran como tales; las acciones corporativas detectadas sin hecho publicado se listan aparte, marcadas como inferidas.

---

## 9. Reglas de honestidad del visor

Cuatro etiquetas visualmente distintas, sin excepciones:

| Etiqueta | Significado |
|---|---|
| **Observado** | dato publicado (cartera, precio, PDF de MSCI) |
| **Mecánico** | calculado por identidad (retorno, FX, `e_i`) |
| **Inferido** | explicación plausible, con evidencia pero sin prueba |
| **Especulado** | contexto, hipótesis, correlación |

Si estas cuatro se mezclan, el visor miente aunque los datos sean correctos.

---

## 10. Riesgos y preguntas abiertas

1. **Volumen de precios:** ¿los límites de Yahoo aguantan 1.200 tickers mensuales? Mitigación: solo top 50 + índices, o caché local.
2. **Mapeo ticker → Yahoo:** los sufijos de mercado no son triviales (`BRK B`, `NOVO-B.CO`, ADR vs ordinaria). Necesita tabla de equivalencias validada.
3. **Cobertura de Wayback:** las 6 anclas históricas son pocas. Si se quiere pasado más fino, hay que probar otros ETFs del mismo índice (HSBC, Xtrackers, Amundi) por si están mejor archivados.
4. **Revisión de febrero 2027:** 9-feb anuncio, 1-mar efecto. Es la primera que se podrá capturar **en vivo** con el pipeline propio.
5. **ISIN ausente** en los CSV de iShares. Se puede construir una tabla ticker→ISIN con OpenFIGI (gratuito, con clave) o desde el XLSX histórico de iShares.
6. **Semántica del corte actual:** confirmado que el corte etiquetado `2026-11-30` es **pre-rebalance** (MSTR sigue dentro, MRNA y ATZ fuera), así que no se usa como ancla de la revisión; las anclas son los snapshots de iShares.

---

## 11. Reproducción

Anclas guardadas (SHA-256):

```
2026-10-15_swda.csv   198.353 B  3f67b3ab478da75d09db1c192b583cb0b9db5c3ede6eea1af3cd9ef1384ed090
2026-11-27_urth.csv   209.108 B  af240ab578b8274b9f0c1bb6a929dee187b08e0445e0874ef8ecf09724821c3e
```

Descargar la cartera viva:

```powershell
curl.exe -s -L -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36" `
  -o datos/snapshots/2026-11-27_urth.csv `
  "https://www.ishares.com/us/products/239696/ishares-msci-world-etf/latest-holdings.csv"
```

Descargar una captura histórica de Wayback:

```powershell
curl.exe -s -L -o datos/snapshots/2026-10-15_swda.csv `
  "https://web.archive.org/web/20261017043301id_/https://www.ishares.com/uk/individual/en/products/251882/ishares-core-msci-world-ucits-etf/latest-holdings.csv"
```

Listar qué capturas existen:

```powershell
curl.exe -s "http://web.archive.org/cdx/search/cdx?url=<url-codificada>&output=json&fl=timestamp,statuscode,length&collapse=digest&limit=400"
```

Precio de un valor:

```powershell
curl.exe -s -A "Mozilla/5.0" "https://query1.finance.yahoo.com/v8/finance/chart/NVDA?period1=1760486400&period2=1795046400&interval=1d"
```

Tipo de cambio:

```powershell
curl.exe -s "https://api.frankfurter.app/2026-10-15?from=USD&to=EUR,JPY,GBP,CHF"
```

Lista de altas/bajas MSCI de un trimestre:

```powershell
curl.exe -s -L -A "Mozilla/5.0" -o MSCI_Nov26_STPublicList.pdf `
  "https://www.msci.com/eqb/gimi/stdindex/MSCI_Nov26_STPublicList.pdf"
```

---

## 12. Incidencia de proceso (30-nov-2026)

Un comando de exploración quedó colgado en segundo plano: descargaba la página de producto de iShares (3,9 MB) y aplicaba una regex `[^"'\s<>]*fileType=csv[^"'\s<>]*` sobre el HTML completo. El backtracking catastrófico lo mantuvo al 100 % de CPU durante ~12 minutos. **No era necesario** —los endpoints ya se habían localizado por otra vía— y se detuvo. Lección recogida en §3.6.
