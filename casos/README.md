# Casos curiosos

El agente `casos-curiosos` encuentra **una** historia rara y verdadera en los datos del visor, la cuenta en lenguaje llano y la apunta aquí para no repetirla. Si la historia conecta con otras anteriores, teje un **caso conjunto** que las encadena. Un conjunto puede entrar en otro: la cadena no tiene límite de profundidad, solo prohíbe los ciclos.

## Cómo se usa

- `/caso-curioso` saca un caso nuevo. También acepta una pista: `/caso-curioso splits`, `/caso-curioso Japón`.
- O elige el agente **casos-curiosos** en el selector de OpenCode.

Cada uso produce un caso atómico. El conjunto es opcional y solo aparece si la conexión es real.

## Archivos

| Archivo | Qué es |
|---|---|
| `inventario.json` | La memoria. Casos y conjuntos con su evidencia. Lo escribe el script; no lo edites a mano. |
| `INDICE.md` | La versión legible, con tablas y un grafo Mermaid de las cadenas. Se regenera solo. |
| `entrada.json` | Borrador temporal que lee `registrar`. Ignorado por git. |
| `.tmp/` | Scripts de comprobación del agente. Ignorado por git. |

## Comandos

```powershell
python scripts/casos.py estado       # qué hay y qué falta
python scripts/casos.py candidatos   # ganchos posibles, marcando lo ya contado
python scripts/casos.py conectar --entidades SNDK --etiquetas split
python scripts/casos.py registrar casos/entrada.json --consumir
python scripts/casos.py validar
python scripts/casos.py listar
python scripts/casos.py ver <id>
python scripts/casos.py indice
python scripts/casos.py grafo
```

`candidatos` lee por defecto el JSON de atribución con la ventana más larga de `datos/atribucion/`. Se puede forzar otro con `--datos`.

## Borrador de un caso

El script asigna `id`, `n` y `registrado`. Tú rellenas lo demás.

```json
{
  "tipo": "caso",
  "titulo": "Nvidia pierde 1,76 puntos de peso y no es una decisión de nadie",
  "gancho": "precio",
  "resumen": "Entre el 9-oct y el 27-nov, Nvidia pasa de 5,75% a 3,99% de la cartera. El precio en USD cae un 34,4% y la identidad de pesos explica 1,745 de los 1,76 puntos. El residuo que queda, 0,015 pp, está por debajo del ruido de redondeo de los pesos publicados.",
  "hallazgo": "El 99,2% de la caída de peso la explica el precio; no hay una decisión del índice que contar.",
  "entidades": ["NVDA"],
  "etiquetas": ["precio", "peso", "falsa-causa"],
  "hechos": [],
  "etiquetas_honestidad": ["observado", "mecanico"],
  "evidencia": [
    {
      "tipo": "dato",
      "ref": "datos/atribucion/2026-10-09__2026-11-27.json",
      "detalle": "NVDA: w0=5.75, w1=3.99, dw=-1.76 pp, explicado_pp=-1.745, residuo_pp=-0.0146, r_usd=-34.36%."
    }
  ],
  "huella": "nvda-precio-explica-caida-peso"
}
```

## Borrador de un conjunto

Primero registra los casos atómicos: el script imprime sus `id`. Luego úsalos en `miembros`. Los miembros pueden ser casos (`c-...`) o conjuntos anteriores (`j-...`).

```json
{
  "tipo": "conjunto",
  "titulo": "Dos crashes que en realidad eran splits",
  "gancho": "splits",
  "resumen": "SanDisk y Keyence parecen desplomarse en el CSV crudo, pero los dos se parten: x8 y x5. El precio baja porque hay más acciones, no porque el mercado las castigue.",
  "hilo": "Los dos son espejismos de continuidad: el número de acciones se multiplica y el precio se divide; el retorno ajustado es otra cosa.",
  "miembros": [
    "c-0001-sandisk-pierde-el-95-en-el-csv-y-no-paso-nada",
    "c-0002-keyence-tambien-se-parte-en-cinco-y-el-csv-se-lo"
  ],
  "etiquetas": ["split", "espejismo", "precio"],
  "etiquetas_honestidad": ["observado", "inferido"],
  "evidencia": [
    {
      "tipo": "dato",
      "ref": "datos/atribucion/2026-10-09__2026-11-27.json",
      "detalle": "SNDK split x8 y 6861 split x5; retornos brutos y ajustados en el JSON."
    }
  ],
  "huella": "dos-crashes-que-eran-splits"
}
```

## Reglas

- **Una historia por uso.** Un caso atómico; como mucho, un conjunto si de verdad conecta con lo anterior.
- **No repetir.** `candidatos` marca lo usado; `registrar` rechaza huellas repetidas y casos demasiado parecidos. Si te rechaza, busca otro ángulo.
- **Números verificados.** Se copian del JSON, no de la memoria. Cada evidencia lleva archivo, campo y valor.
- **Honestidad.** `observado`, `mecanico`, `inferido`, `especulado`: una etiqueta por afirmación, sin mezclarlas. Un hecho es observado; el vínculo hecho → cambio de peso es inferido hasta que los cortes lo demuestren.
- **Sin pronósticos y sin mezclar fondos.** Siempre el mismo par de cortes, con sus dos fechas.
- **Sin ciclos.** Un conjunto no puede acabar conteniéndose a sí mismo. `validar` lo comprueba.

## Qué significa cada gancho

`precio` · el precio explica el cambio y el residuo es ruido.
`residuo` · queda un residuo por encima del umbral; hay que buscar el hecho.
`split` · el número de acciones cambia y el precio se divide.
`cambio-de-linea` · mismo valor, otro ticker o ISIN; no es alta ni baja.
`redondeo` · pesos de dos decimales: un `e` enorme puede ser aritmética, no una compra.
`sin-causa` · alta o baja sin hecho documentado; pregunta abierta.
`salida-documentada` · la baja tiene un hecho detrás (fusión, etc.).
`hecho` · el caso nace de un hecho del registro, no de un valor concreto.
`control` · la cocina del método: cierre, cuota explicada, residuos.
`e-extremo` · un `e` lejos de 1 que no llega al umbral de señal.
`sospechoso` · retorno fuera de rango: posible split no detectado o colisión de ticker.
