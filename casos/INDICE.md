# Inventario de casos curiosos

Actualizado: 2026-11-30T22:21:07Z

Casos: 10 · Conjuntos: 3 · Profundidad máxima: 1

## Casos

| # | id | caso | gancho | entidades | etiquetas |
|---:|---|---|---|---|---|
| 1 | `c-0001-el-espejismo-de-keyence-un-split-de-5-hace-que-e` | El espejismo de KEYENCE: un split de 5× hace que el precio parezca caer un 81,7 % pero el peso apenas se mueve | `split` | 6861, KEYENCE | split, espejismo, accion-corporativa, jp |
| 2 | `c-0002-sandisk-no-perdio-el-94-6-perdio-el-56-8-y-el-re` | SanDisk no perdió el 94,6%: perdió el 56,8% y el resto es un split de 8× | `split` | SNDK | split, espejismo, accion-corporativa, us |
| 3 | `c-0003-kmb-duplica-su-peso-y-no-fue-una-compra-fue-el-c` | KMB duplica su peso y no fue una compra: fue el canje de la fusión Kenvue | `contrapartida` | KMB, KVUE | residuo, contrapartida, accion-corporativa, fusion, us |
| 4 | `c-0004-naturgy-se-duplica-en-la-cartera-sin-moverse-en` | Naturgy se duplica en la cartera sin moverse en bolsa: un peso de juguete | `redondeo` | NTGY | redondeo, peso-de-juguete, es, cocina |
| 5 | `c-0005-delivery-hero-no-salio-ni-entro-cambio-de-linea` | Delivery Hero no salió ni entró: cambió de línea y el CSV lo cuenta como alta y baja | `cambio-de-linea` | DHER, DHE1 | cambio-de-linea, espejismo, opa, de |
| 6 | `c-0006-nvidia-pierde-1-76-puntos-de-peso-y-no-es-una-de` | Nvidia pierde 1,76 puntos de peso y no es una decisión de nadie | `precio` | NVDA | precio, peso, falsa-causa, us |
| 7 | `c-0007-msci-anuncia-la-exclusion-de-mstr-el-11-nov-pero` | MSCI anuncia la exclusión de MSTR el 11-nov, pero el corte del 27-nov todavía lo muestra en cartera | `implementacion` | MSTR | implementacion, metodologia, revision-indice, timing, us |
| 8 | `c-0008-fox-triplica-su-peso-en-la-cartera-y-el-residuo` | Fox triplica su peso en la cartera y el residuo se queda a 0,0012 pp de ser una señal | `redondeo` | FOXA | redondeo, peso-de-juguete, limite, us |
| 9 | `c-0009-el-metodo-explica-el-95-8-del-cambio-de-peso-y-e` | El método explica el 95,8% del cambio de peso y el único residuo con señal es el canje de Kenvue | `control` | KMB | control, cocina, metodo, honestidad, us |
| 10 | `c-0010-anthropic-y-brookfield-aparecen-en-la-cartera-y` | Anthropic y Brookfield aparecen en la cartera y nadie documentó por qué | `sin-causa` | ANT, BIP | sin-causa, alta, misterio, us, ca |

## Conjuntos

| # | id | conjunto | miembros | hilo |
|---:|---|---|---|---|
| 1 | `j-0001-dos-crashes-que-en-realidad-eran-splits` | Dos crashes que en realidad eran splits | c-0001-el-espejismo-de-keyence-un-split-de-5-hace-que-e, c-0002-sandisk-no-perdio-el-94-6-perdio-el-56-8-y-el-re | Los dos son espejismos de continuidad: el número de acciones se multiplica y el precio se divide, así que el retorno bruto del CSV deja de contar la historia del peso. La diferencia entre ellos es el giro: Keyence apenas se mueve en el ajustado (−8,5%), mientras que SanDisk sí cae de verdad (−56,8%). El split no siempre esconde una acción plana; a veces esconde una caída real que el CSV exagera. |
| 2 | `j-0002-pesos-de-juguete-cuando-0-01-se-duplica-y-no-se` | Pesos de juguete: cuando 0,01% se duplica y no se puede saber si es real | c-0004-naturgy-se-duplica-en-la-cartera-sin-moverse-en, c-0008-fox-triplica-su-peso-en-la-cartera-y-el-residuo | Los dos son casos en los que el peso publicado a dos decimales convierte cambios microscópicos en saltos aparentes: el número de acciones sube un 27-110%, pero el precio apenas se mueve, así que el residuo no alcanza el umbral de señal. El mecanismo común es la resolución limitada del método sobre pesos de juguete: no puede distinguir redondeo de microcompra cuando el peso es de 0,01%. Fox añade el matiz del límite: su residuo (0,0188 pp) está a 0,0012 pp de ser señal, así que la frontera entre 'ruido' y 'señal' cae dentro del redondeo. |
| 3 | `j-0003-el-unico-residuo-con-senal-tiene-nombre-y-apelli` | El único residuo con señal tiene nombre y apellido: el canje de Kenvue | c-0003-kmb-duplica-su-peso-y-no-fue-una-compra-fue-el-c, c-0009-el-metodo-explica-el-95-8-del-cambio-de-peso-y-e | El mecanismo compartido es la honestidad del método: el control de cierre (~0 pp) y la cuota explicada (95,8%) validan que el modelo cuadra; el único residuo que supera el umbral (KMB, +0,0325 pp) no es un misterio sin resolver, es un hecho documentado (el canje de la fusión Kenvue). Es decir, el método no solo explica el 95,8%: el 4,2% restante está casi todo por debajo del umbral, y lo único que supera el umbral tiene nombre, fecha y fuente. El control y el caso de KMB se sostienen mutuamente: si el control no cuadrara, el residuo de KMB sería sospechoso; como cuadra, el residuo de KMB es un hecho, no un error. |

## Cadenas

```mermaid
graph LR
  c_0001_el_espejismo_de_keyence_un_split_de_5_hace_que_e["El espejismo de KEYENCE: un split de 5× hace que el precio parezca cae"]
  c_0002_sandisk_no_perdio_el_94_6_perdio_el_56_8_y_el_re["SanDisk no perdió el 94,6%: perdió el 56,8% y el resto es un split de "]
  c_0003_kmb_duplica_su_peso_y_no_fue_una_compra_fue_el_c["KMB duplica su peso y no fue una compra: fue el canje de la fusión Ken"]
  c_0004_naturgy_se_duplica_en_la_cartera_sin_moverse_en["Naturgy se duplica en la cartera sin moverse en bolsa: un peso de jugu"]
  c_0005_delivery_hero_no_salio_ni_entro_cambio_de_linea["Delivery Hero no salió ni entró: cambió de línea y el CSV lo cuenta co"]
  c_0006_nvidia_pierde_1_76_puntos_de_peso_y_no_es_una_de["Nvidia pierde 1,76 puntos de peso y no es una decisión de nadie"]
  c_0007_msci_anuncia_la_exclusion_de_mstr_el_11_nov_pero["MSCI anuncia la exclusión de MSTR el 11-nov, pero el corte del 27-nov "]
  c_0008_fox_triplica_su_peso_en_la_cartera_y_el_residuo["Fox triplica su peso en la cartera y el residuo se queda a 0,0012 pp d"]
  c_0009_el_metodo_explica_el_95_8_del_cambio_de_peso_y_e["El método explica el 95,8% del cambio de peso y el único residuo con s"]
  c_0010_anthropic_y_brookfield_aparecen_en_la_cartera_y["Anthropic y Brookfield aparecen en la cartera y nadie documentó por qu"]
  j_0001_dos_crashes_que_en_realidad_eran_splits{"Dos crashes que en realidad eran splits"}
  c_0001_el_espejismo_de_keyence_un_split_de_5_hace_que_e --> j_0001_dos_crashes_que_en_realidad_eran_splits
  c_0002_sandisk_no_perdio_el_94_6_perdio_el_56_8_y_el_re --> j_0001_dos_crashes_que_en_realidad_eran_splits
  j_0002_pesos_de_juguete_cuando_0_01_se_duplica_y_no_se{"Pesos de juguete: cuando 0,01% se duplica y no se puede saber si es re"}
  c_0004_naturgy_se_duplica_en_la_cartera_sin_moverse_en --> j_0002_pesos_de_juguete_cuando_0_01_se_duplica_y_no_se
  c_0008_fox_triplica_su_peso_en_la_cartera_y_el_residuo --> j_0002_pesos_de_juguete_cuando_0_01_se_duplica_y_no_se
  j_0003_el_unico_residuo_con_senal_tiene_nombre_y_apelli{"El único residuo con señal tiene nombre y apellido: el canje de Kenvue"}
  c_0003_kmb_duplica_su_peso_y_no_fue_una_compra_fue_el_c --> j_0003_el_unico_residuo_con_senal_tiene_nombre_y_apelli
  c_0009_el_metodo_explica_el_95_8_del_cambio_de_peso_y_e --> j_0003_el_unico_residuo_con_senal_tiene_nombre_y_apelli
```
