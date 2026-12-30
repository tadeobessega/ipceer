# Metodología del IPCEER

Este archivo es el registro completo del método: qué se mide, con qué datos, cómo se calcula y **cada
decisión tomada, con su motivo y la evidencia**. La pestaña *Metodología* del tablero
(`web/template.html`) lo presenta para el público con los parámetros vigentes. Si algo del código no
está acá, es un error de este documento: hay que agregarlo.

Regla general: **todo cambio de método tiene que mejorar la dispersión contra el INDEC** (error
cuadrático medio mensual contra la réplica y contra el nivel general). Si no la mejora, no se adopta
sin consultarlo, explicando qué cambia, por qué y cuánto.

## 1. Qué mide

La **inflación mensual y semanal** de los precios al consumidor, con datos propios de alta frecuencia,
antes de que publique el INDEC, y métricas que el INDEC no publica (rotación y difusión de precios,
precios por cadena y por región, índice diario, canasta básica por cadena). No es un índice de largo
plazo: cuando el INDEC publica un mes, su dato reemplaza al propio (ver D-19).

Se publican tres números (D-16):

- **IPCEER total**: los rubros que cubrimos, con los pesos del INDEC. Hoy son sobre todo bienes de
  supermercado; no es el nivel general del IPC.
- **IPCEER-alimentos nacional**: división 01 (alimentos y bebidas no alcohólicas), las seis regiones.
- **IPCEER-alimentos GBA**: división 01 en Gran Buenos Aires.

## 2. Datos: qué se usa, de dónde sale y dónde se baja

| Dato | Fuente | Uso | Dónde se baja |
|---|---|---|---|
| Precios diarios de supermercados (unos 12 millones por día) | SEPA, Secretaría de Industria y Comercio (Res. 12/2016 y 678/2020), datos abiertos | Índice: es la base de todo | GitHub Actions baja los zips (`respaldo_sepa.yml`, tres veces por día) y los procesa (`procesar_sepa.yml`, D-33); la PC trae el resultado y guarda los zips |
| SEPA histórico 2016-2018 | Base Precios Claros en Zenodo | Prueba contra el INDEC (2017-01 a 2018-03) | PC (una vez, `ipceer historico`) |
| SEPA de días sueltos (abril de 2025) | Wayback Machine | Tramo aislado | PC (consulta diaria) |
| IPC por región, división, grupo y clase; CBA y CBT | INDEC | Ponderadores actualizados, validación, empalme | PC |
| Ponderadores de la canasta | INDEC, Metodología n° 32 (2019), Cuadros 6 y 7 | Agregación | PC (`scripts/extraer_ponderadores.py`) |
| Combustibles por estación (precio y volumen) | Secretaría de Energía (Res. 1104/2004) | Clase 07.2.2 y variante "completo" | PC |
| Tarifas reguladas (Edenor, Metrogas, AySA) | Cuadros tarifarios y normas, cargados a mano con fuente (`config/regulados/tarifas.csv`) | Índice publicado desde el 15/11/2026 (D-53) | Carga manual |
| Canasta de servicios del AMBA | IIEP (UBA-CONICET), AFISPOP (`config/regulados/afispop.csv`) | Referencia y empalme | Carga manual |
| Hacienda en pie | Mercado Agroganadero de Cañuelas | Referencia mayorista, no entra al índice | GitHub Actions (`otras_fuentes.yml`); la PC trae el resultado (D-33) |
| Frutas y hortalizas | Mercado Central de Buenos Aires | Referencia mayorista, no entra al índice | GitHub Actions; la PC trae el resultado |
| Alquiler de un 2 ambientes en CABA | Informe Index Zonaprop | Variante "completo" (clase 04.1.1, GBA) | GitHub Actions; la PC trae el resultado |
| Medicamentos (copagos) | PAMI, datos abiertos | Referencia | GitHub Actions; la PC trae el resultado |
| Dólar mayorista, ICL, CER, UVA | BCRA, API v4.0 | Referencia | GitHub Actions; la PC trae el resultado |
| Catálogos de tiendas en línea (ropa, calzado, hogar, medicamentos, frescos por kilo) | Catálogos públicos VTEX y Shopify (`config/web/`) | Variantes "web" y "completo" | GitHub Actions (`precios_web.yml`, cuatro partes); la PC trae el resultado |
| Cuotas de medicina prepaga (valor de cada plan por edad y región, aumento y afiliados) | Superintendencia de Servicios de Salud, cuadros tarifarios (Res. SSS 645/2025), API pública de cuadrostarifarios.sssalud.gob.ar | Clase 06.4.1 en la variante "completo" y validación contra el INDEC (D-35) | GitHub Actions (`otras_fuentes.yml`); la PC trae el resultado |
| Normas de tarifas (luz, gas, agua, transporte, peajes, prepagas, medicamentos, comunicaciones, servicio doméstico) | Infoleg (Ministerio de Justicia), fichas y anexos | Detección diaria; los cuadros de Edenor y Edesur se leen solos (D-34) | GitHub Actions (`otras_fuentes.yml`); la PC trae el resultado |
| Estimaciones de consultoras | Notas publicadas, con enlace (`config/externos.csv`) | Comparación | Carga manual |

## 3. Cálculo

### 3.1 Unidad y precio (D-03 a D-06)

- **D-03. Unidad**: producto-cadena-región (mismo código, presentación, comercio, bandera y región).
  Comparar dentro de la cadena evita que la entrada o salida de cadenas en SEPA se lea como cambio de precio.
- **D-04. Precio diario**: media geométrica entre las sucursales de la cadena en la región. Se descartan
  precios de sucursal más de 4 veces por encima o por debajo de la mediana (errores de carga).
- **D-05. Precio del período** (semana ISO o mes): media geométrica de los precios diarios. Igual que
  el INDEC, se compara el promedio del mes con el del mes anterior (no punta contra punta). Un producto
  entra si tiene precio al menos 5 días del mes o 2 de la semana (o la mitad de los días con datos).
- **D-06. Precio de lista**, no el precio con promociones. Motivo: en la prueba 2017-2018 el precio con
  promociones dio más error (0,73 contra 0,69 contra la réplica) y el INDEC no toma descuentos
  condicionados. Se sigue calculando como variante "efectivo".

### 3.2 Clasificación y regiones (D-07, D-08)

- **D-07.** Cada descripción se clasifica en una clase COICOP con reglas de texto
  (`config/clasificador.yaml`, correcciones en `config/clasificacion_manual.csv`). Lo no clasificado
  queda fuera. Error conocido (diagnóstico de noviembre de 2026): en Frutas y en Verduras entran
  productos que no son frescos (bebidas de manzana, tortas de durazno, papas fritas de paquete,
  aceitunas). La estratificación (D-12) lo atenúa porque esos productos caen en variedades propias o
  en "otros"; las reglas del clasificador se tienen que seguir depurando.
- **D-08. Regiones**: las seis del INDEC. Una sucursal de la provincia de Buenos Aires va a GBA si está
  a menos de 40 km del Obelisco (aproximación a los 24 partidos).

### 3.3 Índice elemental (D-09, D-12, D-13, D-14)

Método vigente desde el 11 de noviembre de 2026 ("mejorado", D-15):

1. **D-12. Estratificación por variedad.** Dentro de cada clase de alimentos y bebidas, cada artículo
   se asigna a una variedad (`config/variedades.yaml`: pan fresco, galletitas, fideos secos, leche
   fluida, quesos, carne vacuna, yerba, gaseosas, etc.). Se calcula el Jevons (media geométrica de los
   relativos) dentro de cada variedad y después la media ponderada de las variedades de la clase.
   Una variedad con menos de 3 artículos apareados no entra ese período; los artículos sin variedad
   forman "otros" con peso 5. Si ninguna variedad llega al mínimo, la clase usa el Jevons de todos sus
   artículos. Las clases no alimentarias no tienen variedades: equivale al Jevons simple.
   - Motivo: el INDEC calcula su nivel elemental por variedad, con ponderadores de gasto (Metodología
     n° 32, apartados 5.1 y 5.2). En SEPA, una clase como Pan y cereales tiene 4.800 galletitas dulces
     y 114 panes frescos en GBA: el promedio simple de todos los artículos le da a las galletitas el
     peso que el INDEC le da al pan.
   - **Los pesos de las variedades son propios, no del INDEC**: el INDEC no publica ponderadores por
     variedad. Son una aproximación a partir de la composición de la CBA y de la canasta del IPC, fijada
     antes de la prueba nacional y no ajustada con ella. Con pesos iguales entre variedades
     ("estrato_igual" en el diagnóstico) el resultado es parecido. Si el INDEC publica sus pesos, se
     reemplazan.
2. **D-13. Artículos populares.** Solo entran los códigos de barras que venden al menos 3 comercios
   distintos en la región en el período. Motivo: el encuestador del INDEC elige "el artículo más
   vendido" de cada variedad (apartado 3.3); los productos que vende una sola cadena (marcas propias,
   presentaciones raras) suben menos y tienen precios más quietos. Es el mismo umbral que ya se usaba
   para comparar cadenas.
3. **D-14. Comparación directa, sin encadenar.** La variación de un período es el cociente entre la
   comparación directa contra la base y la del período anterior contra la misma base:
   `ln R(t) = J(base→t) − J(base→t−1)`. La base es el último período de diciembre del año anterior
   dentro del mismo tramo; si el tramo no tiene un diciembre previo, su primer período. Motivo: el
   INDEC sigue una muestra fija de artículos desde la base; encadenar mes a mes con artículos que
   entran y salen acumula deriva (en la prueba, el encadenado medía 0,1 puntos por mes menos).
4. **D-09.** Se descartan relativos fuera de [0,33; 3]. Si una clase tiene menos de 8 artículos
   comparables en la región, usa la variación nacional de la clase; si tampoco alcanza, queda **sin
   dato** ese período (no se arrastra el nivel anterior ni se supone variación cero).

### 3.4 Agregación (D-10, D-11)

- **D-10. Ponderadores del INDEC**, base diciembre 2016 (ENGHo 2004/05): región (Cuadro 6), división y
  clase (Cuadro 7). Clases sin peso propio usan el de su grupo, nunca el de la división. La canasta
  ENGHo 2017/18 se anunció para enero de 2026 y el Gobierno la postergó (febrero de 2026): el INDEC
  sigue con la de 2004/05, así que se usa esa.
- **D-11. Ponderación "indec"**: los pesos se llevan al último mes publicado por el INDEC con el índice
  oficial de la serie más específica de cada rubro, y desde ahí con las variaciones propias. La
  variación de un agregado es la suma de las variaciones propias de cada clase con esos pesos; una
  clase sin dato sale del eslabón. En 2017-2018 da prácticamente lo mismo que actualizar los pesos con
  el nivel propio (0,695 contra 0,687 contra la réplica; con el método nuevo, 0,629 contra 0,625).
  **Decisión de Tadeo (13/11/2026): queda la ponderación "indec".**
- Nacional: regiones con su peso en el gasto por el peso cubierto en cada una.

### 3.5 Semanal, mes en curso y escenarios (D-17, D-18)

- **D-17.** Semana ISO (lunes a domingo), asignada al mes de su jueves. Mensualizada:
  `(1+v)^(30,44/7) − 1`. Promedio de 4 semanas: media geométrica de los 4 relativos.
- **D-37 (12 de noviembre de 2026). El índice semanal usa el método anterior** (Jevons encadenado de
  todos los artículos, sin variedades, sin filtro de populares y sin comparación directa), configurable
  en `indice.semanal`. Motivo: el método mejorado (D-12 a D-14) se validó solo contra el INDEC mensual;
  aplicado a las semanas de octubre y noviembre de 2026 bajaba alimentos de GBA, que con el método
  anterior daba 0,29% y 0,35% en las dos semanas cerradas, en línea con lo que publicaban las
  consultoras (Econviews: 0,3% y 0,4%). Con un tramo semanal que empieza el 24 de octubre, la base de
  la comparación directa es esa primera semana parcial, y el filtro de populares deja pocos artículos
  por variedad. El mensual sigue con el método mejorado. Se vuelve a evaluar cuando haya meses de
  2026 publicados por el INDEC para comparar ambos.
- **D-18.** Mes en curso: **relevado** (promedio de las semanas observadas contra el mes anterior).
  **Arrastre** (las semanas que faltan quedan en el último nivel) y **proyección** (crecen al ritmo
  del promedio de 4 semanas) son **escenarios rotulados**: nunca reemplazan al dato relevado.

### 3.6 Empalme con el INDEC y reglas sobre datos oficiales (D-19, D-20)

- **D-19.** Lo propio es provisorio: cubre los meses que el INDEC todavía no publicó (unos 45 días).
  Cuando sale el dato oficial, se usa ese dato y sus pesos.
- **D-20.** Nunca se estima información oficial ni se arrastran datos del pasado a períodos presentes.
  Un rubro sin datos queda sin datos. Las proyecciones y los ajustes son escenarios con su nombre.

## 4. Diagnóstico del sesgo a la baja (noviembre de 2026)

### 4.1 El problema

En la prueba 2017-01 a 2018-03 el método anterior medía 23,0% acumulado contra 28,4% de la réplica
del INDEC (mismas clases, mismos pesos) y 33,1% del nivel general: **0,3 puntos por mes menos que la
réplica y 0,5 menos que el nivel general**. Las dos brechas tienen causas distintas:

- **Cobertura** (réplica contra nivel general, unos 0,24 puntos por mes): no medimos servicios,
  tarifas, alquileres ni transporte, que en 2017 subieron mucho más que los bienes. Se resuelve
  sumando esos rubros (pendientes, sección 6) o comparando cada subíndice con su par del INDEC (D-16).
- **Método y fuente** (nuestro índice contra la réplica, unos 0,3 puntos por mes): es lo que se
  diagnosticó.

### 4.2 Qué se probó

`scripts/diagnostico_sesgo.py` recalcula cada clase de alimentos de una región de varias formas y la
compara con la misma clase del INDEC (resultados en `resultados/diagnostico_sesgo_*.json`). Error
mensual (puntos porcentuales) en alimentos y bebidas, 2017-01 a 2018-03:

| Forma | GBA sesgo | GBA error | Pampeana sesgo | Pampeana error | Hipótesis que prueba |
|---|---|---|---|---|---|
| Anterior (Jevons encadenado de todo) | −0,41 | 0,85 | −0,20 | 0,93 | |
| Estratificado con pesos | −0,39 | 0,79 | −0,16 | 0,88 | Variedades con muchos artículos pesan de más |
| Estratificado sin "otros" | −0,37 | 0,87 | −0,13 | 0,93 | Errores de clasificación |
| Solo populares (3 comercios o más) | −0,28 | 0,87 | −0,10 | 0,99 | Artículos poco vendidos suben menos |
| Sin artículos con precio quieto 3 meses | −0,36 | 0,84 | −0,13 | 0,97 | Precios desactualizados en SEPA |
| Sin cadenas quietas (más de 85% sin cambio) | −0,40 | 0,84 | −0,19 | 0,93 | Cadenas que no actualizan SEPA |
| Con promociones | −0,42 | 0,94 | −0,20 | 0,97 | Promociones |
| Directo contra diciembre | −0,31 | 0,81 | −0,14 | 0,94 | Deriva del encadenamiento |
| Directo + estratificado | −0,32 | 0,77 | −0,14 | 0,89 | |
| Directo + estratificado + populares | −0,16 | 0,82 | +0,02 | 0,85 | Todo junto |
| Valor unitario (precio por kilo de todo) | +2,5 | 17,6 | +1,5 | 13,2 | Entradas y salidas de productos: descartado, demasiado ruido |

Hallazgos:

1. **El sesgo es parejo en casi todas las clases** (Pan y cereales −0,51; Lácteos −0,34; Café y yerba
   −0,40; Azúcar y dulces −0,30 por mes en GBA). Aceites es la excepción (0,0). No es un problema de
   ponderación entre rubros: es del promedio dentro de cada rubro y de la fuente.
2. **Tres causas de método explican más de la mitad** y se corrigen (D-12 a D-14): el peso de las
   variedades con muchos artículos, los artículos poco vendidos y la deriva del encadenamiento.
3. **Tres comercios tienen 70% a 75% de sus precios sin cambios en tres meses** (ids 61, 64 y 65 en
   2017) y otros dos rondan 45%: son datos desactualizados en SEPA. Sacarlos casi no mueve el índice
   (ya pesan poco), pero se controla en `estancados_por_comercio`.
4. **Lo que queda, unos 0,15 puntos por mes en GBA, no es corregible con SEPA**: el INDEC releva también
   almacenes, panaderías, carnicerías y verdulerías (Metodología n° 32, apartados 3.1 y 5.1, con la
   proporción de cada tipo de negocio de la ENGHo), y en 2017 esos precios subieron más que los de las
   grandes cadenas. En SEPA hay 114 panes frescos contra 4.800 galletitas en GBA. Se necesitan fuentes
   de comercios tradicionales (sección 6).
5. **Frutas y verduras** son las peores clases (sesgo −1,8 y −0,7 por mes, error de 4 a 5 puntos): pocos
   frescos reales en SEPA y errores de clasificación (D-07).
6. **Promociones**: incluirlas empeora (D-06). **Media recortada y mediana**: empeoran.

### 4.3 Prueba nacional con el cálculo real (carrera de métodos)

Con `ipceer carrera --historico`, todas las regiones, 2017-01 a 2018-03 (sesgo / error en puntos
porcentuales por mes):

| Variante | Contra la réplica | Contra el nivel general | Alimentos GBA | Alimentos nacional |
|---|---|---|---|---|
| Anterior | −0,30 / 0,67 | −0,54 / 0,89 | −0,42 / 0,84 | −0,29 / 0,72 |
| Estratificado | −0,29 / 0,64 | −0,53 / 0,87 | −0,42 / 0,79 | −0,29 / 0,66 |
| Populares | −0,18 / 0,66 | −0,42 / 0,82 | −0,27 / 0,85 | −0,17 / 0,75 |
| Directo | −0,22 / 0,66 | −0,46 / 0,85 | −0,33 / 0,83 | −0,22 / 0,74 |
| **Mejorado (las tres)** | **−0,05 / 0,63** | **−0,30 / 0,75** | **−0,14 / 0,86** | **−0,05 / 0,72** |

Acumulado 2017-01 a 2018-03: anterior 23,0%, mejorado 27,4%, réplica del INDEC 28,4%, nivel general 33,1%.

- **D-15. Se adopta el método "mejorado"** (estratificar, populares = 3, directo) como publicado
  (`config/config.yaml`): baja el error contra la réplica (0,67 a 0,63) y contra el nivel general
  (0,89 a 0,75) y casi elimina el sesgo contra la réplica (−0,30 a −0,05). Cumple la regla de mejorar
  la dispersión. Advertencias: (a) son 15 meses de 2017-2018, con otra inflación y otros controles de
  precios; (b) el diagnóstico de GBA y Pampeana se vio antes de elegir la combinación, así que la prueba
  nacional no es del todo fuera de muestra. La validación de verdad son los meses de 2026 que publique
  el INDEC, empezando por noviembre (octubre no se puede medir: no hay septiembre). El método anterior
  sigue corriendo como variante "anterior".
- El sesgo contra el nivel general (−0,30) es la brecha de cobertura: no es un error del índice de
  bienes, y se cierra sumando servicios (sección 6), no ajustando los precios.

### 4.4 ¿Conviene limitar el índice a alimentos? (D-16)

No da considerablemente mejor. Contra su propia referencia del INDEC, alimentos nacional tiene error
0,72 y alimentos GBA 0,86, contra 0,63 del total contra la réplica y 0,75 contra el nivel general. GBA
solo es más ruidoso (menos artículos por clase y más peso de los comercios tradicionales). **D-16**: se
publican los tres (total, alimentos nacional y alimentos GBA), cada uno comparado con su par del INDEC;
el total no se presenta como nivel general.

## 5. Carrera de métodos, validación y comparación con consultoras (D-21, D-22, D-29, D-31)

- **D-21.** En cada corrida se calculan todas las variantes (`src/ipceer/carrera.py`), también las
  descartadas: publicado, anterior, estratificado, populares, directo, mejorado, ponderación propia,
  con promociones, media recortada, mediana, por sucursales, sin frutas ni verduras, sin frescos, con
  tiendas en línea, completo (tiendas, tarifas, combustibles y alquileres). Cada una se mide contra el
  nivel general y la réplica, y sus subíndices de alimentos contra la división 01 del INDEC (GBA y
  nacional). Lo que cada variante estimó para un mes queda en `resultados/pronosticos.csv` con la
  fecha del cálculo y no se reescribe. La firma de cada variante incluye el método vigente y las
  variedades: si cambian, la prueba histórica se rehace sola.
- **D-22.** Dos ajustes estadísticos (publicado más el sesgo medio; calibrado por regresión) se calculan
  como **experimentales**, con error medido dejando afuera de a un mes. No se publican como dato.
- **D-29. Consultoras.** Cada dato publicado se carga con enlace, fecha y nota en `config/externos.csv`
  y se compara con la medida propia equivalente (alimentos con alimentos, total con total, semanal con
  semanal). Antecedentes: EcoGo (RPM, scraping semanal con ponderadores del IPC de la Ciudad) midió 2,0%
  en septiembre de 2026 contra 1,9% del INDEC, y 2,4% en octubre de 2025 contra 2,3% del INDEC; LCG
  (8.000 alimentos de 5 supermercados en línea, un relevamiento los miércoles) es más volátil y en
  octubre de 2025 marcó más de 3% en alimentos. Las consultoras que relevan góndola en línea sobrestiman
  en semanas de ofertas al revés: LCG atribuyó su −0,2% de la primera semana de noviembre de 2026 al
  CyberMonday. Econviews publica su relevamiento en X, que no se puede leer de forma automática: se
  carga a mano cuando aparece en notas.
  Octubre de 2026 (INDEC, publicado el 12/11: nivel general 2,2% nacional y 2,0% en GBA; alimentos
  2,0% nacional y 1,9% en GBA). Error = estimación menos INDEC, en puntos porcentuales:

  | Consultora | Rubro y región | Estimó | INDEC | Error |
  |---|---|---|---|---|
  | Analytica | Total, nacional | 2,0 | 2,2 | −0,2 |
  | BBVA Research (modelo, no relevamiento) | Total, nacional | 2,0 | 2,2 | −0,2 |
  | EcoGo (RPM) | Total, nacional | 1,8 y 2,1 (dos notas) | 2,2 | −0,4 y −0,1 |
  | Equilibra | Total, nacional | 1,8 | 2,2 | −0,4 |
  | LCG | Total, nacional | 1,8 | 2,2 | −0,4 |
  | Fundación Libertad y Progreso | Total, nacional | 1,8 | 2,2 | −0,4 |
  | REM del BCRA (mediana) | Total, nacional | 1,8 | 2,2 | −0,4 |
  | C&T | Total, GBA | 2,0 y 1,9 | 2,0 | 0,0 y −0,1 |
  | C&T | Alimentos, GBA | 1,9 | 1,9 | 0,0 |
  | EcoGo | Alimentos, nacional | 2,4 | 2,0 | +0,4 |
  | Equilibra | Alimentos, nacional | 2,1 | 2,0 | +0,1 |
  | LCG (supermercados del AMBA) | Alimentos | 2,3 | 2,0 nacional; 1,9 GBA | +0,3; +0,4 |

  Lectura: casi todas subestimaron el nivel general (en 0,4 puntos la mayoría) y sobrestimaron
  alimentos; la que más se acercó fue C&T, que releva en GBA. FIEL (Ciudad) y las mediciones de Bahía
  Blanca no tienen dato del INDEC equivalente. El octubre propio no se puede medir: el tramo de datos
  actual no tiene septiembre completo para comparar (D-14), así que no hay variación mensual nuestra
  de octubre. El tablero calcula esta tabla sola con cada dato nuevo del INDEC
  (`externos.errores_consultoras`, con la variación que publica el INDEC).
- **D-31. Validación.** Réplica (mismas clases, mismos pesos) y nivel general, por región y por clase
  (`resultados/validacion_indec.csv`).

### 5.1 Regulados, salud y rubros sin precios propios (D-34 a D-41)

- **D-34. Normas de tarifas desde Infoleg.** El Boletín Oficial no permite robots (robots.txt), así
  que se usa Infoleg, que carga las mismas normas con sus anexos y no lo prohíbe. Infoleg numera las
  normas con un id correlativo: todos los días se revisan los ids nuevos de a uno, con un segundo de
  pausa e identificándose, hasta una racha de 60 vacíos. Se guardan las normas de los organismos y
  temas de `config/regulados/normas.yaml` (`data/otras/normas/normas.csv`) y se muestran en la
  pestaña Regulados para cargarlas. En las resoluciones del ente regulador sobre Edenor y Edesur se
  leen los anexos en PDF y se toman los cargos fijo y variable de R1 y R2 "sin subsidio", vigentes
  desde la fecha del cuadro hasta fin de ese mes. Un valor leído entra al registro de tarifas solo
  si su variación contra el último valor aceptado del mismo concepto está entre −30% y +60%; si no,
  queda "a revisar". Si el mismo concepto y fecha está cargado a mano, manda la carga manual. Gas,
  agua, transporte y peajes todavía se detectan pero no se leen solos: sus cuadros tienen formatos
  distintos por empresa y jurisdicción (los colectivos de la Ciudad y de la Provincia no salen en
  Infoleg). Los precios estacionales de la energía (Secretaría de Energía) también se detectan.
- **D-35. Prepagas desde la Superintendencia de Servicios de Salud.** Desde la Res. SSS 645/2025 las
  prepagas declaran el valor de cada plan, por edad y región, dentro de los 5 días hábiles después del
  dato del INDEC, y la Superintendencia lo publica (cuadrostarifarios.sssalud.gob.ar, desde julio de
  2025). La API devuelve también la cantidad de cápitas (afiliados) de cada celda. La variación del
  mes es la media geométrica de los relativos de los mismos planes, edades y regiones entre un mes y
  el anterior, ponderada por las cápitas del mes anterior (relativos fuera de [0,5; 2] se
  descartan). Se bajan las 13 entidades más grandes (`config/regulados/prepagas.yaml`), de a 50
  filas por pedido (con más, el servidor corta), hasta 3 meses por corrida, siempre los dos últimos
  de nuevo porque se pueden corregir. Va a la clase 06.4.1 en todas las regiones, en la variante
  "completo" de la carrera. Desde el 15/11/2026 entra al índice publicado (D-53, decisión de Tadeo);
  la comparación con la serie 06.4.1 de GBA del INDEC sigue pendiente.
- **Farmacias.** Farmacity, Farmaonline, Farmaplus y Farmacias del Pueblo ya se bajan todos los días
  con las tiendas en línea (unos 58.000 productos el 12/11/2026) y se clasifican en 06.1.1, 06.1.2 y
  06.1.3. Entran en las variantes "web" y "completo"; necesitan historia para probarse.
- **D-36. Rubros sin precios propios: qué los anticipa (sugerencias, nada adoptado).**
  `scripts/correlaciones_rubros.py` compara cada rubro del INDEC con indicadores disponibles antes
  que el IPC, con una regresión que se reestima cada mes con los 24 meses anteriores (fuera de
  muestra) contra el promedio de esos 24 meses (resultados en `resultados/correlaciones_rubros.json`).
  GBA, 2017-2026 (mejora del error fuera de muestra; correlación en julio 2024 a septiembre 2026):

  | Rubro | Mejor indicador | Mejora | Correlación reciente |
  |---|---|---|---|
  | Restaurantes (11.1) | Bienes del mismo mes | 61% | 0,62 |
  | Productos medicinales (06.1) | Bienes del mismo mes | 52% | 0,28 |
  | Servicios (total) | Nivel general del mes anterior; CER | 49%; 46% | 0,64; 0,79 |
  | Bienes y servicios varios (12) | Bienes del mismo mes | 46% | 0,50 |
  | Alquiler (04.1.1) | El mismo rubro del mes anterior; ICL | 40%; 26% | 0,87; 0,92 |
  | Telefonía e internet (08.3) | Nivel general del mes anterior | 35% | 0,33 |
  | Servicios recreativos (09.4) | Nivel general del mes anterior | 26% | 0,20 |
  | Ropa y calzado (03) | Bienes del mismo mes | 25% | 0,65 |
  | Prepagas (06.4.1) | Nivel general del mes anterior | 21% | 0,75 |
  | Transporte público (07.3) y tarifas (04.5) | Ninguno sirve | menos de 15% | cerca de 0 |
  | Educación (10) | El mismo mes del año anterior (marzo) | 7% | 0,83 |

  Lectura: los rubros que siguen al resto de los precios (restaurantes, medicamentos, servicios
  varios, ropa) se anticipan con los bienes que ya medimos; los indexados (alquiler, prepagas,
  servicios en general) con la inflación pasada o el ICL y el CER; los regulados (tarifas,
  transporte) no se anticipan con nada: dependen de decisiones que hay que leer en las normas
  (D-34). Advertencia: "bienes" acá es el del INDEC; con nuestro índice de bienes la relación va a
  ser más débil, porque el nuestro es más ruidoso.

- **D-38 (12 de noviembre de 2026). Gas leído solo, historia hacia atrás y base de regulados.**
  (a) En las resoluciones del ENARGAS sobre Metrogas y Naturgy BAN se lee la página "residenciales
  sin subsidios" del anexo: los 9 cargos fijos (R1, R2 1° a 3°, R3 1° a 4°, R4) de cada subzona
  (Metrogas: Ciudad y conurbano; Naturgy BAN: conurbano norte) y el primer cargo por m3 (R1-R2 1°,
  que en los cuadros de septiembre de 2026 es igual al de R2 2° y R2 3°; los demás se agrupan
  distinto según la empresa y no se toman). La fecha de vigencia sale del articulado ("entrarán en
  vigencia a partir del 1° de septiembre de 2026"). Las otras distribuidoras se registran pero no
  se leen (no son del AMBA). (b) Además de los ids nuevos, cada corrida revisa 900 ids hacia atrás
  hasta `historia_hasta_id` (402000, diciembre de 2023), para reconstruir la historia de las
  tarifas; lleva unas 30 corridas. (c) Como ahora se leen valores viejos, el control de
  plausibilidad compara contra el valor del mismo concepto más cercano en el tiempo (anterior o
  posterior) y permite entre −30% y +60% por cada mes de distancia. (d) El texto de cada anexo
  leído se archiva (`data/otras/normas/textos/`) para poder releerlo si cambia el método. (e) Todo
  valor se guarda con jurisdicción, servicio, empresa, categoría, subzona y componente, y
  `resultados/regulados_base.csv` junta carga manual y lectura automática (con su control), como
  base para medir más adelante la variación real de las tarifas por jurisdicción y la canasta
  completa. No se calcula ningún indicador nuevo con ella todavía. (f) El índice de regulados que
  va a la validación y a la variante "completo" usa solo los conceptos que ya estaban en la carga
  manual: lo leído solo le agrega meses, no conceptos (sumar conceptos sería un cambio de método
  sin probar). (g) La canasta de servicios valoriza el gas con Metrogas Ciudad R2 2° (60,5 m3 por
  mes son 726 al año, categoría R2 2°, de 651 a 800 m3) más 60,5 m3 al cargo por m3; antes faltaba
  el cargo fijo de R2.
- **D-39. Alquileres de GBA Norte, Oeste y Sur (Zonaprop).** Se bajan los informes mensuales de
  las tres zonas además del de la Ciudad y se lee el alquiler medio de un 2 ambientes y su variación
  (la frase de GBA es "El precio medio de alquiler de un departamento de 2 ambientes en GBA Norte se
  ubica en ..."). Se muestran en la pestaña Precios frescos y alquileres, pero el índice sigue
  usando solo la Ciudad hasta probar contra el INDEC si promediar las cuatro zonas (propuesta:
  media geométrica con 25% cada una) reduce el error de 04.1.1 en GBA.
- **D-40. Boletos y subte de la Ciudad y la Provincia, desde sus boletines.** Ciudad: la API pública
  del Boletín Oficial porteño devuelve cada edición entera (normas, sumarios y anexos) en un JSON;
  se recorre por número de edición (hacia adelante y 150 hacia atrás por corrida hasta diciembre de
  2023), con un segundo de pausa. Se registran las normas de tarifas (transporte, subte, taxis,
  estacionamiento, peajes, unidad tarifaria) y se leen: el cuadro mensual de colectivos de la
  Secretaría de Transporte (es una imagen: se lee con OCR, tesseract; secciones 0-3, 3-6, 6-12 y
  12-27 km de la tarifa plena; el mes sale de la referencia "Aprueba cuadros tarifarios - octubre
  2026") y el cuadro del subte de SBASE (texto; 1 a 20 viajes con SUBE registrada; el mes sale de la
  referencia "CUADROS TARIFARIOS NOVIEMBRE 2026" o, si no está, del 5° día hábil después de
  publicado). Provincia: en normas.gba.gob.ar se buscan "valores tarifarios" y "cuadro tarifario"
  desde 2024; se registran todas (colectivos, electricidad provincial, agua de ABSA, peajes de
  AUBASA, fluvial) y se lee la tabla de servicios urbanos de GBA (0-3 km, tarifa nueva y sin
  nominar) de las resoluciones del Ministerio de Transporte sobre autotransporte. Limitación: la
  Provincia actualiza mes a mes por fórmula sin una resolución nueva cada vez (entre 2025 y 2026 hay
  4 resoluciones: 81/25, 342/25, 66/26 y 122/26), así que los meses intermedios siguen en la carga
  manual. Los robots.txt de los dos sitios no restringen nada. Verificación: octubre de 2026 de
  colectivos de la Ciudad leído por OCR (0-3 km $920,48) igual a la carga manual; subte de
  noviembre $1.887,00 contra $1.888 de la nota periodística cargada a mano. Como la carga manual de
  noviembre (colectivo $956,38 y subte $1.888) venía de una nota periodística y no coincidía con los
  anexos oficiales ($956,69 y $1.887), se corrigió con el dato oficial. Si el anexo de colectivos no
  nombra el mes, se toma del articulado de la resolución ("a partir del 1° de julio de 2026"); si
  tampoco está, el valor queda registrado como "sin mes de vigencia" y no se usa. Las normas
  registradas que no se pudieron leer se reintentan en las corridas siguientes (también las de luz y
  gas de Infoleg detectadas antes de que existiera el lector de gas). Primera corrida (12/11/2026):
  colectivos de la Ciudad de junio, septiembre y octubre y subte de julio a noviembre de 2026; gas
  de octubre de Metrogas y Naturgy BAN; colectivos de la Provincia de mayo de 2026.
- **D-41. Precios de autos (Cámara del Comercio Automotor).** La guía oficial mensual de la CCA
  (PDF público, robots.txt sin restricciones) se archiva una vez por mes y se pasa a una tabla larga
  (marca, modelo, versión, año, valor, moneda) usando la posición de cada número en la página: cada
  valor va a la columna del año cuyo borde derecho tiene más cerca. Noviembre de 2026: 18.038
  valores, 70 marcas, 783 precios de 0 km (en dólares) y el resto usados (miles de pesos). Queda
  guardada para 07.1.1 (compra de vehículos); no entra a ninguna variante hasta tener al menos dos
  meses y compararla con el INDEC.

- **D-42. Carne vacuna con datos del INDEC (pestaña de frescos).** Dos gráficos que no salen del
  índice propio: (a) variación mensual del precio promedio de cinco cortes vacunos en GBA (asado,
  carne picada común, cuadril, nalga y paleta), del archivo de precios promedio del INDEC
  (`sh_ipc_precios_promedio.xls`, que ahora se baja con las demás series); (b) incidencia de
  "Carnes y derivados" (01.1.2) en la variación mensual del nivel general, para GBA y el total
  nacional: peso de la clase en la canasta base diciembre de 2016 por la diferencia de su índice
  entre t y t−1, sobre el índice del nivel general en t−1; el nacional suma las seis regiones con
  su peso. Control: con las 12 divisiones, la suma de las incidencias da exactamente la variación
  del nivel general (octubre de 2026 en GBA: 1,98% contra 1,98%). Muestran desde enero del año del
  último dato y llevan el logo ceer_ (no ipceer), porque son datos del INDEC.
  *Retirado en noviembre de 2026:* los dos gráficos pasaron a la página de coyuntura del CEER
  (publicaciones-ceer, pestaña Inflación), donde la carne se calcula también para el total del país.

- **D-43 (13 de noviembre de 2026). Tarifas en términos reales.** Para cada componente de la
  canasta de servicios (colectivos de la Ciudad y de la Provincia, subte, factura de luz de Edenor
  con 265 kWh y de gas de Metrogas con 60,5 m3) se arma la serie mensual del precio o de la factura
  y se deflacta con el IPC del INDEC de GBA (nivel general): índice real con base 100 en el primer
  mes con dato de cada tarifa, y variaciones del mes, del año, interanual y desde el inicio,
  nominales y reales. Un mes sin tarifa vigente todo el mes corta la serie; después del último IPC
  publicado queda solo la serie nominal. Está en la pestaña Rubros, sección regulados
  (`externos.tarifas_reales`). El agua no entra: AySA cobra un cargo fijo que depende de la
  superficie, la zona y la antigüedad del inmueble (coeficiente zonal y K) más el consumo medido
  si tiene medidor, y el IIEP solo dice que usa "un hogar de coeficiente zonal medio de la CABA"
  sin publicar los parámetros; hasta tener esos datos de un hogar tipo, no se puede valorizar la
  factura sin inventarlos. Tampoco hay total de la canasta: falta la cantidad de viajes de
  colectivo y subte de un hogar tipo, que el IIEP tampoco publica (solo el gasto total).
- **D-44. Rotación: movimiento promedio de los precios.** Además de la inflación (variación
  ponderada por la canasta), la rotación informa el promedio simple de la variación semanal de
  todos los precios apareados (los que no cambian cuentan como cero) y el promedio del cambio en
  valor absoluto. Cada precio pesa lo mismo: mide cuánto se mueven los precios, no la inflación.
  El gráfico de precios que subieron y bajaron tiene la opción "apilados": de los precios que se
  movieron, qué parte subió y qué parte bajó (suman 100).
- **D-45. Variante "todo" de la carrera.** Todo lo que todavía no está probado contra el INDEC,
  junto: la variante "completo" (tiendas en línea, incluidas farmacias, tarifas, combustibles,
  alquileres de la Ciudad y prepagas) más todas las tarifas leídas automáticamente (no solo los
  conceptos de la carga manual), alquileres de GBA como media geométrica de Ciudad, GBA Norte,
  Oeste y Sur (25% cada una, con las zonas que tengan dato ese mes) y autos (relativo de las mismas
  versiones y años de usados entre dos guías de la CCA, cuando haya dos). Corre en la carrera
  todos los días y se compara con EcoGo y el resto de las consultoras; no reemplaza al publicado.
  Prueba de alquileres hacia atrás: Zonaprop Ciudad tiene 9 meses con dato del INDEC y queda en
  promedio 0,9 puntos por mes por debajo del 04.1.1 de GBA (error absoluto medio 1,1 puntos),
  porque mide alquileres nuevos publicados y el INDEC el stock de contratos que se ajustan por
  índices; con las cuatro zonas hay un solo mes completo, así que todavía no se puede decir si el
  promedio mejora. Los informes más viejos no están en la dirección que usa la descarga (Zonaprop
  los sube en carpetas de otros meses). La guía de la CCA solo publica el mes vigente: no hay
  historia de autos para probar; se prueba con el IPC de noviembre (recordatorio para el 11 de
  diciembre de 2026).
- **D-46. Rubros sin precios propios: ¿imputarles bienes, el nivel general o un modelo?**
  `scripts/faltantes_vs_nivel_general.py` compara fuera de muestra (2019-2026, GBA) el error de
  tres formas de completar cada rubro: A, lo que hace hoy el índice al repartir el peso (equivale a
  imputarle la inflación de bienes del mismo mes); B, el nivel general del mismo mes; C, la mejor
  regresión con indicadores disponibles antes del IPC (D-36), con la prueba de Diebold y Mariano.
  Resultado (RMSE en puntos por mes):

  | Rubro | A: bienes | B: nivel general | C: mejor modelo | p de C contra A |
  |---|---|---|---|---|
  | Alquiler (04.1.1) | 4,31 | 3,73 | 1,90 (el mismo rubro, mes anterior) | 0,013 |
  | Electricidad y gas (04.5) | 9,72 | 9,06 | 8,39 (nivel general, 3 meses antes) | 0,32 |
  | Prepagas (06.4.1) | 4,76 | 4,25 | 4,52 | 0,53 |
  | Transporte público (07.3) | 8,81 | 8,43 | 8,41 | 0,37 |
  | Telefonía e internet (08.3) | 4,33 | 3,83 | 3,54 (nivel general, mes anterior) | 0,067 |
  | Servicios recreativos (09.4) | 3,48 | 2,94 | 2,91 (nivel general, mes anterior) | 0,22 |
  | Educación (10) | 7,25 | 6,89 | 6,84 (estacionalidad) | 0,80 |
  | Restaurantes (11.1) | 1,68 | 1,29 | 1,35 (bienes) | 0,10 |
  | Vehículos (07.1), ropa (03), medicamentos (06.1), varios (12) | igual o mejor que B y C | | | |

  Lectura: para los servicios, imputar la inflación general es mejor que imputar la de bienes
  (que es lo que se hace hoy), y la diferencia sale significativa en varios; ningún modelo propio
  supera al nivel general con significancia al 1% salvo, casi, el alquiler con su propio rezago
  (p = 0,013). Para los bienes que no medimos (vehículos, ropa, medicamentos, varios), los bienes
  del mismo mes son tan buenos o mejores. Como el nivel general del mes no se conoce en el momento,
  la versión aplicable es imputar a los servicios faltantes la inflación general del mes anterior
  (fila "nivel general, mes anterior", que da errores parecidos) y al alquiler su propio rezago.
  Es una propuesta: no se adopta hasta probarla contra el INDEC con la regla de dispersión.
- **D-47. Completar los servicios con el nivel general del mes anterior: prueba con el agregado.**
  `scripts/imputacion_servicios.py` simula con el IPC del INDEC (GBA, 2020-09 a 2026-10, 74 meses)
  un índice que mide perfecto lo que hoy medimos (47,8% del gasto) y prueba solo cómo completar el
  resto; el error queda contra el nivel general. Incidencias base dic-2016, controladas: suman el
  nivel general con un desvío máximo de 0,005 pp. RMSE en pp por mes (todo el período / últimos 24):
  hoy (lo no medido al ritmo de lo medido) 0,969 / 0,393; servicios con el nivel general t−1 y bienes
  no medidos con los bienes del mismo mes 0,874 / 0,287 (p = 0,11 contra hoy); servicios con la
  inflación de servicios t−1 0,848 / 0,381; cada servicio con su propio dato t−1 0,860 / 0,408.
  Alquiler, sobre la anterior: su dato t−1 0,846 / 0,276; promedio de t−1 y t−2 0,843 / 0,280; ICL
  del mismo mes 0,846 / 0,275 (sesgo +0,05 contra +0,09 del rezago); ninguna variante del alquiler
  difiere de las demás con significancia (p ≥ 0,18). Lectura: la propuesta baja el error un 10% en
  todo el período y un 27% en los últimos 24 meses; la del alquiler suma poco. No adoptado todavía:
  lo decide Tadeo (13/11/2026).
- **Regulados: de dónde salen las cantidades.** La metodología del IPC (INDEC, 2016, secciones 9.1,
  9.2, 9.5 y 9.9) no usa cantidades de la ENGHo para los regulados: en luz y gas arma una factura
  promedio por tipo de usuario y tramo con el consumo promedio de cada tramo, empresa y área (ENRE y
  ENARGAS, 2015) y pondera por participación de mercado; en colectivos pondera las 4 secciones por
  su participación; en trenes, promedio geométrico por ramal; en agua, la factura promedio de unas
  10.000 cuentas. La referencia para replicarlo son los usuarios y consumos por categoría del ENRE y
  del ENARGAS, no la ENGHo (que en servicios releva gasto, no cantidades).
- **D-48 (13/11/2026). Cuadros del ENRE y factura de luz contra el INDEC.** `ipceer.enre` baja el
  archivo público de cuadros tarifarios del ENRE (377 documentos, diciembre de 2017 a noviembre de
  2026, Edenor y Edesur; robots.txt lo permite, un pedido cada 1,5 segundos, con curl porque el
  servidor solo acepta cifrados viejos) y deja `resultados/enre_cuadros.csv` (6.649 cargos
  residenciales). `scripts/electricidad_vs_indec.py` arma la factura sin impuestos con cuatro
  juegos de cantidades y la compara con 04.5 del IPC de GBA (106 meses): 265 kWh sin subsidio
  (IIEP) R² 0,333; 265 kWh con 35% de usuarios subsidiados (ENRE, Res. 119 y 120/2025) R² 0,359;
  tramos de consumo (R1 y R2 = 60% de los usuarios según el sector; el resto, supuesto) R² 0,329;
  tramos con 35% subsidiados R² 0,345 y la mejor sincronía de los aumentos (62%). Las diferencias son
  chicas porque 04.5 junta luz y gas: falta la historia de los cuadros de gas (ENARGAS) para
  separar. Pendiente: cuadros de gas hacia atrás y la distribución de usuarios por categoría.
- **Revisiones del índice semanal cuando publica el INDEC.** Con la ponderación "indec" (D-11), los
  pesos de un período se llevan al último mes publicado por el INDEC antes de ese período. Cuando
  el INDEC publicó octubre (12/11/2026), las semanas de noviembre pasaron a ponderarse con los
  precios relativos de octubre en lugar de los de septiembre: por eso alimentos de GBA de la semana
  45 pasó de 0,352% a 0,346% sin que cambiaran los precios (los paneles de esa semana no se tocan
  desde el 9/11). Pasa una vez por mes y solo en las semanas del mes en curso.
- **Cobertura de la canasta.** `config/cobertura.yaml` marca cada clase como relevada e incluida,
  relevada sin incluir, estimada o sin relevar, y como bien o servicio; el gráfico de torta de la
  Metodología lo muestra con los pesos nacionales del INDEC.
- **D-49 (15/11/2026). El tablero se calcula también en GitHub, sin la PC.** El flujo `tablero.yml`
  corre después de procesar SEPA (y a las 8:17 y 14:17): trae los días ya procesados en GitHub
  (`proc_*.tar`, desde el 1/11/2026), los paneles de los períodos cerrados que GitHub no puede
  rehacer (rama `datos-base`: 2025-W17, 2025-W18, 2025-04, 2026-W43 a W45 y 2026-10), las otras
  fuentes y los precios web del release, y calcula con el mismo código (`ipceer github`). Lo que
  necesita toda la historia (validación 2016-2018, carrera de métodos, combustibles) sale del
  último `datos.json` de la PC, que la PC sube al release en cada corrida. Deja `tablero_github.html`
  y `datos_github.json`, y reemplaza el `tablero.html` que sirve Cloudflare solo si la PC está
  atrasada. Control del 15/11/2026: mismas variaciones que la PC hasta el cuarto decimal (W44 a
  W46, noviembre, todas las regiones). Un panel ya consolidado nunca se rehace con menos días.
- **D-50 (15/11/2026). Servicios en corridas cambiarias.** `scripts/servicios_corridas.py`, IPC de
  GBA. Corrida: el oficial sube más de 5 puntos sobre la inflación del mes anterior o el blue más de
  10 (2017-07, 2018-05/06, 2018-08/09, 2019-08, 2020-04/05, 2020-10, 2022-07, 2023-08, 2023-10,
  2023-12, 2024-06, 2025-07). Patrón: en meses normales los servicios suben 0,53 pp más que los
  bienes; en las corridas, 1,82 pp menos, y el mes siguiente siguen 1,49 pp abajo: no se pegan a los
  bienes, se atrasan. Modelos fuera de muestra (2020-02 a 2026-10, ventana de 36 meses), RMSE en pp:
  nivel general t−1 1,85 (corridas 2,87); rezago + bienes 2,05 (corridas 2,69); + tipo de cambio
  oficial 2,46; + brecha 2,48; regla que en corrida mezcla con bienes 1,89. El tipo de cambio y la
  brecha no mejoran: se queda el nivel general t−1, y lo que más mejora es sumar servicios medidos.
- **D-51 (15/11/2026). Un hilo por índice.** Se difunden dos índices por separado: alimentos y
  bebidas de GBA (el que se publica primero, por defecto en la pestaña Hilo) y el nivel general de
  bienes. Cada uno tiene su hilo (textos y placas: portada con el dato y todas sus semanas, semana a
  semana, rotación y la misma suba en cada región), en X (1600 × 900) e Instagram (1080 × 1440),
  azul y claro. Sale el tuit de cadenas. La rotación se calcula también para alimentos en cada región.
- **Registro de lo publicado.** `resultados/vintages.csv` guarda cada variación la primera vez que se
  publica y cada vez que cambia (también la proyección y el relevado del mes), con la fecha del
  cálculo; en GitHub se guarda en el release.
- **Comparación con consultoras (15/11/2026).** En la vista semanal se usa el dato original del
  ipceer de cada semana (el primero con la semana completa, de `vintages.csv`; lo publicado antes del
  registro, en `config/vintages_semilla.csv`), porque es lo que se conocía cuando publicaron las
  consultoras. El dot plot sigue al índice elegido en la página (nivel general o alimentos GBA) y
  arranca en la vista semanal. El gráfico de barras agrupa por índice comparable (rubro, región y
  medida) y muestra, del último período, cada consultora, su mediana y el ipceer redondeado a un
  decimal. En el dot plot, cuando se muestra el ipceer, su dato redondeado entra en la mediana.
- **Nivel general desde la semana 47 (15/11/2026).** El tablero muestra el nivel general (código
  TOTAL, en todas las regiones) recién desde la primera semana con variación de todo lo que se releva:
  las tiendas en línea (ropa, calzado, hogar, farmacias) empezaron el 11/11/2026, así que la semana 46
  es su base y la 47 (16 al 22/11) la primera variación; en el mensual, desde diciembre. Las semanas
  anteriores quedan en `vintages.csv` y en la validación. Configurable en
  `indice.nivel_general_desde_semana` y `_mes`. Mientras tanto la página arranca en alimentos de GBA.
- **D-52 (15/11/2026). Las tiendas en línea entran al índice publicado.** Decisión de Tadeo. Los
  precios de los catálogos web (ropa, calzado, hogar, farmacias y el resto de `config/web/`) se suman
  a los de SEPA en el índice publicado (`indice.web.usar`). Alimentos y bebidas (división 01) sigue
  solo con SEPA (`indice.web.excluir_divisiones`), para no mover la serie que se compara con las
  consultoras. Como el relevamiento web empezó el 11/11/2026, la semana 46 es la base: la primera
  variación con esos precios es la semana 47 y la primera mensual, diciembre, que se valida contra
  el INDEC en enero. Hasta ahí el nivel general no se muestra en el tablero.
- **D-53 (15/11/2026). Tarifas y prepagas en el índice publicado, por devengado.** Decisión de Tadeo.
  Las tarifas reguladas (cuadros y normas) y las cuotas de prepagas entran al nivel general en las
  clases sin precios propios (`indice.servicios`, `ipceer/servicios.py`). Criterio del INDEC
  (Metodología IPC 2016): el precio del mes es el promedio de lo relevado a lo largo del mes (20
  paneles; tarifas y empresas, todo el mes) y "los cambios tarifarios ... son considerados desde que
  entran en vigencia, adoptándose el criterio de devengado". En el mensual, el aumento del mes. En
  el semanal, el precio de cada día es el vigente y el de la semana el promedio de sus 7 días: un
  aumento del día 1 entra en la semana que lo contiene en la proporción de días que rige y el resto
  en la siguiente; las demás semanas del mes no cambian. Consecuencia: el nivel general semanal
  tiene un salto en la primera semana de cada mes; el promedio de 4 semanas y el mensual lo
  suavizan. **Alquiler: todavía no.** El INDEC lo releva como un precio más del mes (no detalla un
  tratamiento propio); con el criterio de devengado, el ajuste de cada contrato también caería en
  la semana en que vence, y el ICL (que es diario y suave) no representa eso. Se decide después de
  comparar ICL y avisos (Zonaprop) contra el 04.1.1 del INDEC.
- **D-54 (15/11/2026). Alternativa sin publicar: alimentos con los precios web.** Cada cálculo arma
  también alimentos y bebidas (división 01) sumando los frescos por kilo y demás alimentos de las
  tiendas en línea, al lado del oficial y del INDEC (`resultados/alimentos_web.json`). El índice
  publicado no cambia. Primera variación semanal comparable: semana 47; primer mes contra el INDEC:
  diciembre.
- **D-55 (16/11/2026). Educación y restaurantes entran al índice con un modelo.** Decisión de Tadeo.
  Sus estimadores se reemplazaron el 18/11/2026 por los de D-62.
  Son rubros sin precios propios que se estiman con el mejor indicador de D-36 y entran al índice
  publicado como "estimados con un modelo" (amarillo en la torta de la canasta):
  - **Restaurantes y comidas fuera del hogar (11.1, 8,6% de la canasta):** la variación de los bienes
    que medimos en el mismo período y región (primero se calcula el índice de bienes solo y con él se
    imputa 11.1). En D-36 los bienes del mismo mes mejoran 61% el error fuera de muestra (correlación
    reciente 0,62); en D-47, RMSE 1,35 pp por mes contra 1,29 del nivel general, que no se conoce a
    tiempo.
  - **Educación (10.1, 10.2, 10.3 y 10.5; 2,3%):** la variación del INDEC del mismo mes del año
    anterior, por región, porque las cuotas suben en los mismos meses (marzo, julio). En semanal, por
    devengado desde el día 1 (D-53). Es el mejor indicador disponible pero débil: RMSE 6,84 pp contra
    7,25 de imputar bienes, sin diferencia significativa (p = 0,80). Hay que reemplazarlo por cuotas
    relevadas (aranceles autorizados de colegios con subsidio estatal, que la Provincia y la Ciudad
    publican por resolución).
  Los dos se marcan como estimados en `config/cobertura.yaml` y se pueden apagar en
  `indice.servicios` (fuente `educacion` y `restaurantes: true`).
- **D-56 (16/11/2026). Alquiler y combustibles entran al índice.** Decisión de Tadeo.
  - **Alquiler (04.1.1, 3,4%): ICL del BCRA**, la preferencia de Tadeo, para todas las regiones:
    variación del promedio del mes contra el del mes anterior, solo con el mes completo. En semanal,
    por devengado (D-53): los alquileres se pagan por mes, así que el aumento entra en la semana del
    día 1 y las demás semanas no cambian. Zonaprop (avisos de GBA) se sigue calculando para comparar
    con el INDEC; si se acerca más, se cambia.
  - **Combustibles (07.2.2, 4,2%): índice de la Secretaría de Energía** (precios y volúmenes por
    estación, Res. 1104/2004), ponderado por volumen. Solo en el mensual: la fuente sale con unos dos
    meses de atraso y no hay precios diarios vigentes (la Res. 314/2016 de precios en surtidor se
    derogó en mayo de 2025), así que los últimos meses entran cuando Energía los publica (queda en
    `vintages.csv` como revisión) y el semanal no los incluye. Falta una fuente semanal (listas de
    precios de las petroleras).
  - GitHub no tiene el panel de Energía: toma el índice 07.2.2 del último `datos.json` de la PC.
- **D-57 (16/11/2026). Planes de telefonía e internet.** Pedido de Tadeo. Todos los días a las
  10:17 un workflow de GitHub (`telefonia.yml`, `ipceer telefonia`) lee las páginas públicas de
  planes de Claro, Movistar y Personal (respeta robots.txt, 3 s entre pedidos, nada que pida cuenta),
  guarda el HTML y una tabla con cada precio y el texto de su tarjeta (`telefonia.tar.gz` del
  release). Precio: el final con impuestos de lista (el tachado, o el mayor de los dos si hay lista y
  promoción); se descartan los "sin impuestos", legales, beneficios y regalos. La clase sale del
  texto de la tarjeta: megas o fibra -> internet (08.3.3); el resto de las páginas de celulares ->
  móvil (08.3.2); TV, afuera. Índice: mismo plan entre períodos (promedio del período), Jevons por
  empresa (con al menos 2 planes) y promedio de empresas, igual en todas las regiones (los planes
  son nacionales). El primer día (16/11) relevó unos 40 precios útiles: packs y planes de Movistar y
  Claro, fibra de Claro, Movistar y Personal. Entra al índice solo, con el segundo período (semana
  47 y diciembre). Pendiente: telefonía fija sola (08.3.1, ninguna empresa la publica aparte de los
  combos), los planes con factura de Personal (la página no responde) y las páginas que se arman con
  JavaScript (prepago e internet de Movistar).
- **D-58 (18/11/2026). Combustibles contra el INDEC, 2017 a 2026.** Con la serie de Energía desde
  2004 se comparó la variación mensual de 07.2.2 contra la apertura "Combustibles y lubricantes para
  vehículos" del INDEC en las seis regiones (117 meses). Tal cual: error medio 2,04 pp, correlación
  0,86, dirección correcta en el 82-97% de los meses desde 2024 según la región, con un sesgo de -0,3
  pp (medimos un poco menos). Corrida un mes, empeora (3,0 pp). Tomando el nivel del mes como la media
  geométrica del cierre del mes y del anterior (las estaciones informan el precio vigente al cierre;
  el INDEC promedia lo relevado en el mes), mejora: 1,96 pp en todo el período y 2,08 contra 2,34
  desde 2024, correlación 0,88. Se adopta en el índice publicado (mejora la dispersión).
- **D-59 (18/11/2026). TV paga, streaming, diarios y telefonía fija.** Pedido de Tadeo. El
  relevamiento de precios publicados (D-57, `telefonia.py`) suma:
  - **Servicios culturales (09.4.2, 2,3%):** abonos de TV de Claro, Movistar y Personal (Flow), que
    ya estaban en las páginas de planes (antes se descartaban) y planes de Max. Netflix y Disney+ no
    permiten robots en sus páginas de planes, así que no se leen. Faltan cine y teatro.
  - **Diarios (09.5.2, 0,5%):** suscripciones de Clarín y El Cronista. El precio es el de lista: el
    tachado o el que rige "luego" de la promoción. La Nación no tiene una página pública de planes
    que responda (la de suscripción está excluida en su robots.txt).
  - **Telefonía fija (08.3.1, 0,6%), con modelo:** ninguna empresa publica la línea fija sola; toma
    el aumento promedio de las mismas empresas en móvil e internet, que suben todo junto. Va como
    estimada en la torta.
  Entran solas con el segundo período, como telefonía.
- **Rotación en GitHub (18/11/2026).** La rotación de una semana compara el último día con el de la
  semana anterior y necesita los paneles diarios, que GitHub guarda solo de las últimas dos semanas:
  faltaba la semana 44 (contra el 25/10). Ahora el cálculo de GitHub completa con las semanas que
  calculó la PC los indicadores semanales que no puede calcular.
- **D-60 (18/11/2026). Combustibles con pesos por gasto y semanal; todo lo relevado al índice.**
  - **Error en la ponderación de combustibles.** Los productos se ponderaban por volumen, pero en
    los datos de Energía el GNC viene en m3 de gas y los líquidos en m3 (miles de litros): el GNC
    pesaba entre 50 y 95% del índice en vez de 1 a 6%. Ahora pesan por gasto (litros por precio).
    Contra el INDEC (702 meses-región, 2017-2026, con el promedio de cierres de D-58): error medio
    1,47 pp (antes 1,95), 1,50 desde 2024, correlación 0,92 y dirección correcta en el 96% de los
    meses desde 2024. Sesgo: +0,5 pp (medimos algo más que el INDEC).
  - **Semanal y meses recientes.** La serie de Energía sale con unos dos meses de atraso, así que
    no sirve para el dato del mes. El dataset "Precios en surtidor" se sigue publicando aunque la
    Res. 314/2016 se derogó, pero ya no es obligatorio: de unas 18.000 combinaciones de estación y
    producto, solo unas 3.400 se actualizaron en los últimos 75 días, casi todas de Shell, Axion,
    Puma y blancas; YPF (más de la mitad del mercado) casi no informa y además fija precios por
    estación y hora ("micropricing"). Con esas 3.400 se arma el semanal (precio medio de la semana
    por estación y producto, mismas estaciones, productos por gasto) y los meses que Energía todavía
    no publicó. GitHub archiva el dataset todos los días (`ipceer surtidor`, `surtidor.tar.gz`).
    Falta YPF: no publica precios en su sitio (los muestra la app).
  - **Todo lo relevado entra al índice**, pedido de Tadeo: autos (guía de la CCA; en semanal por
    devengado) y lo que se lee de las páginas (telefonía, internet, TV paga, streaming, diarios,
    cine) desde su segundo período.
  - **Cine (09.4.2):** precios vigentes de Cinemark Hoyts por complejo, formato y categoría
    (general, menores, mayores de 60, días de semana); los anunciados "a partir del" se descartan
    hasta que rigen. **Teatro y turismo, pendientes:** Alternativa Teatral arma la cartelera con
    JavaScript (y pide 10 minutos entre pedidos); Despegar rechaza a los robots.
- **D-61 (18/11/2026). Sin pérdida de datos, teatro y Netflix.**
  - **Avisos.** Cada flujo de GitHub (tablero, precios publicados, otras fuentes) abre un issue
    cuando falla, que llega por correo; nada del release se pisa cuando una corrida falla (los
    archivos acumulados se bajan con reintentos y, si no se pueden bajar, no se sube nada). Como una
    corrida que se queda sin memoria se corta sin poder avisar, el flujo `vigilancia.yml` revisa cada
    3 horas la última corrida de cada flujo y abre un issue si falló o si hace más de 30 horas que no
    termina bien. El runner del tablero suma 8 GB de swap (si pasa los 16 GB se pone lento en vez de
    caerse) y la consolidación de paneles es por partes. En la PC, `control.ps1` muestra un aviso de
    Windows si hay issues de fallas abiertos, y la corrida diaria trae de GitHub los precios
    publicados y el archivo de surtidor, así la PC calcula todo aunque GitHub falle.
  - **Teatro (09.4.2):** el Complejo Teatral de Buenos Aires publica "Valor de las localidades" en
    la página de cada obra (platea, pulman, tertulia, miércoles): se leen todos los días las obras
    enlazadas desde su portada (unas 20, unos 50 precios). Plateanet y Alternativa Teatral arman sus
    páginas con JavaScript y quedan pendientes.
  - **Netflix:** sus páginas no permiten robots; se toma el precio que publica impuestito.org en sus
    datos estructurados (8 planes). Interesa la variación, que es la misma en todos los planes.
  - **Turismo:** Despegar rechaza a los robots y Booking prohíbe el relevamiento automático en sus
    condiciones de uso; pendiente.
- **D-62 (18/11/2026). Restaurantes y educación con modelos propios, desde noviembre de 2026; reemplaza
  los estimadores de D-55.** Decisión de Tadeo (son los del PR #6, del 15/11, que no se había fusionado).
  Contra los de D-55, en los mismos meses de julio de 2024 a octubre de 2026 (GBA, RMSE en pp por mes):
  restaurantes 0,79 contra 1,43 (bienes del mes); educación 1,50 contra 7,52 (el mismo mes del año
  anterior). Como en D-55, son clases que no salen de precios ni de normas sino de un modelo
  (`ipceer/modelos.py`, parámetros en `indice.modelos`; con eso activo no corren los estimadores de
  D-55); es una excepción explícita a D-20, rotulada: cada variación lleva su fuente (`modelo_restaurantes`,
  `modelo_educacion`, `modelo_educacion_marzo` y las variantes `_sin_salario` y
  `_sin_paritarias`) y el detalle de cada mes queda en `resultados/modelos.json`. Cuando el INDEC
  publica el mes, manda su dato (D-19). Servicios médicos (06.2) se probó y se descartó.
  - **Restaurantes y comidas fuera del hogar (11.1)**, en %:
    `0,2183 × alimentos(t) + 0,5649 × nivel general sin estos rubros(t) + 0,2169 × S(t)`, con
    `S(t)` el promedio del aumento mensual del salario de convenio de gastronómicos (CCT 389/04, serie
    Representativa del boletín STEySS) de t−7 a t−2: los aumentos de paritaria pasan a precios con
    2 a 7 meses de rezago. Pesos ≥ 0 que suman 1, sin constante. Si falta el salario de algún mes,
    `0,1072 × alimentos + 0,8928 × nivel general sin estos rubros`.
  - **Educación (10.1, 10.2, 10.3 y 10.5)**. Marzo, en logaritmos:
    `ln(1+v) = 0,0799 + 0,4732 × ln(1 + nivel general acumulado de marzo a febrero) − 0,4052 ×
    ln(1 + educación acumulada de abril a febrero)`: marzo recupera la inflación del año que las
    cuotas todavía no trasladaron. Resto de los meses (MCO): `1,587 + 0,2098 × nivel general sin
    estos rubros(t) − 2,7595 × [enero] − 1,5547 × [diciembre] + 0,2889 × índice de paritarias(t−1)`;
    sin paritarias, `2,0137 + 0,4034 × NG sin rubros − 3,3851 × [enero] − 1,8745 × [diciembre]`.
    Lo acumulado de marzo usa el IPC del INDEC de la región; si falta un mes, el nivel general propio
    y la educación del modelo; si tampoco hay, marzo queda sin dato.
  - **Insumos.** Alimentos (grupo 01.1) y el nivel general sin estos rubros son los del propio
    IPCEER del período: se hace un primer cálculo del tramo actual sin los modelos y su total (las
    clases con dato, que no incluyen a estos rubros) hace de nivel general sin rubros. Salarios: el
    repositorio público `github.com/marcos-sacca/salarios` (CEER): Excel del índice de paritarias
    (27 convenios, boletín STEySS), acuerdos de los meses que el boletín todavía no publicó
    (`nowcast/acuerdos_*.csv`, relevados de prensa) y el último nowcast del índice
    (`estudio/nowcast_v*.csv`). Se baja cada 12 horas a `data/otras/salarios`; si GitHub no
    responde, se usa la copia. El índice de paritarias del repositorio difiere hasta 4,4 puntos de
    nivel del Excel con que se estimó (los salarios por convenio son idénticos); los coeficientes de
    educación se reestimaron con el del repositorio.
  - **Regiones y semanas.** Coeficientes estimados en GBA y aplicados en las seis regiones con los
    datos propios de cada una (no se probó fuera de GBA). Semanal: restaurantes con la misma fórmula
    sobre las variaciones semanales, con el término salarial semanalizado, `(1+S)^(7/30,44) − 1`;
    educación por devengado del mes (como las tarifas, D-53). Una semana que tiene días de un mes sin
    modelo queda sin dato.
  - **Evidencia** (IPC del INDEC, GBA; cada mes estimado solo con datos anteriores; referencias:
    nivel general t−1, el rubro t−1 y el nivel general sin rubros del mes):

    | | Restaurantes | Educación |
    |---|---|---|
    | RMSE 2021-01 a 2026-08 | 1,26 contra 1,58 (p = 0,04) | 3,49 contra 7,24 (p = 0,02) |
    | RMSE 2024-07 a 2026-08 | 0,74 contra 0,92 | 1,50 contra 3,19 |
    | R² fuera de muestra 2024-07 a 2026-08 | 0,59 (referencia 0,38) | 0,80 (referencia 0,09) |
    | MAPE / WAPE 2024-07 a 2026-08 | 21,5% / 19,0% (NG t−1: 24,2% / 22,7%) | 61% / 33% (mediana 42%; meses cerca de cero) |
    | Marzos 2022-2026 | | error medio 4,2 pp (antes 10,2; repetir el marzo previo 14,5) |
    | Sep-oct 2026 (no usados) | erró +0,7 y +1,3 pp | sep −0,1 pp; oct sin paritarias |

  - **Qué se descartó y por qué.** Restaurantes: ~30 variantes (rezagos de alimentos, servicios y
    núcleo, paritaria t+1, índice de salarios del INDEC, suavizados de 9 y 12 meses, estacionalidad,
    corrección de error, ventanas móviles, ponderación exponencial) y un modelo relativo al nivel
    general con el rubro t−1: ninguno domina en todos los períodos. Montecarlo de 10.052 pesos fijos,
    rezagos (0 a 8) y suavizados (1 a 12 meses) desde julio de 2024: el elegido está en el 3% mejor; la
    zona buena es 0,2 alimentos y 0,2 salario con suavizado de 6 a 12 meses y rezago de 1 a 3; las 100
    mejores combinaciones de la primera mitad pierden en la segunda contra el nivel general sin rubros
    (sobreajuste). Random forest, gradient boosting, ridge, lasso, elastic net y MCO con unas 50
    variables: ninguno le gana; el lasso sin la inflación núcleo (que contiene al rubro) elige la misma
    estructura. Educación: para marzo, paritarias e índice de salarios público acumulados, inflación
    de enero y febrero y paritarias de febrero a abril, peores. Scripts del estudio:
    `scripts/estudio_d55/`.
  - **Regla de revisión.** Los coeficientes quedan congelados. Se revisan solo con meses del INDEC
    posteriores a esta decisión (noviembre de 2026 en adelante), comparando el error contra las tres
    referencias; un cambio de especificación se prueba en meses que no se usaron para elegirlo.
    Pendientes: marzo y abril juntos (en 2026 parte del aumento de marzo cayó en abril), un salario
    docente, precios de menús propios.
- **Ponderación (confirmado el 13/11/2026).** El índice usa la ponderación "indec" (D-11): los
  pesos de diciembre de 2016 llevados al último mes publicado con los índices oficiales y desde ahí
  movidos con nuestras variaciones. Se encontró que el índice de Morón buscaba las series del
  INDEC en su propia carpeta (vacía) y caía a la ponderación "propia": ahora usa la carpeta común.

- **D-63 (18/11/2026). Prepagas: las entidades declaran tarde y algunas saltean meses.** Revisando
  la API de la Superintendencia entidad por entidad apareció que la descarga perdía datos sin
  avisar: Medicus no declaró noviembre de 2025 a enero de 2026 ni octubre y noviembre de 2026; Galeno
  faltó en agosto a octubre de 2026; Avalian y el Alemán no tienen octubre; Medifé y el Británico,
  noviembre. Como solo se volvían a bajar los dos últimos períodos, una entidad que declaraba tarde
  quedaba afuera para siempre, y una entidad que no respondía tiraba el período entero. Cambios:
  - Se guarda un archivo por período y entidad (`data/otras/prepagas/partes/`); el del período es su
    unión. Lo bajado antes se parte solo, sin volver a pedirlo.
  - En cada corrida se revisan los últimos 6 períodos con un pedido de una fila por entidad y se baja
    de nuevo la que apareció o cambió su cantidad de filas (los dos últimos, siempre). Una entidad que
    no responde queda anotada y se reintenta en la próxima corrida; no tira el período.
  - El índice informa la cobertura de cada mes (cápitas comparadas sobre las del mes anterior, en %)
    y qué entidades faltan. Nada se completa: el mes se calcula con las entidades que declararon en
    los dos meses (D-35) y se revisa solo cuando declara la que faltaba.
  - Sobre Medicus: no publica precios en su sitio (el cotizador pide datos personales) y su robots.txt
    excluye a los robots en general; su fuente es la Superintendencia.
- **D-64 (18/11/2026). Expensas, paquetes turísticos y alquiler (ICL de 6 meses), desde noviembre de
  2026.** Decisión de Tadeo. Criterio para entrar: mejorar a la vez RMSE, MAPE y R² contra lo que
  hacía el índice en julio de 2024 a octubre de 2026 (GBA, pronóstico fuera de muestra con ventana
  creciente). Expensas entra por decisión de Tadeo con la versión con aguinaldo.

  | Rubro | Hoy | Modelo | Entra |
  |---|---|---|---|
  | Expensas (04.1.3) | reparto: RMSE 7,02; MAPE 129%; R² 0,01 | 2,31; 30%; 0,89 | sí |
  | 09.3 y 09.6 (juguetes, mascotas y paquetes) | 6,25; 325%; −0,05 | 4,70; 201%; 0,41 | sí, en 09.6 (D-65 lo reemplaza) |
  | Alquiler (04.1.1) | ICL mes a mes: 3,15; 35%; 0,39 | ICL 6 meses: 1,54; 19%; 0,85 | sí |
  | Educación (10) | D-55: 7,52; 177%; −4,06 | D-62: 1,50; 61%; 0,80 | ya estaba (D-62) |
  | Hoteles (11.2) | 15,77; 136%; −0,02 | 8,71; 149%; 0,69 | no por el criterio (MAPE); entra por D-65 |

  - **Expensas (04.1.3)**, en %: `0,1556 + 0,1596 × NG sin rubros(t) + 0,7007 × paritaria de encargados(t) + 14,2859 × [junio o diciembre] − 11,9882 × [julio o enero]`.
    La paritaria (serie Representativa del boletín STEySS y acuerdos relevados del repositorio de
    salarios) va en el mismo mes: con uno o dos meses de rezago empeora, y en 2019, 2021 y 2022 cada
    aumento aparece en las expensas del INDEC ese mismo mes. El aguinaldo: desde 2025 las expensas del
    INDEC suben en junio (15,0% y 16,8%) y bajan en julio, como en diciembre y enero; antes de 2025
    junio casi nunca saltaba. El efecto se estima con los diciembres y eneros desde 2017 y se aplica
    igual a junio y julio; los junios y julios anteriores a 2025 quedan fuera de la estimación (esa
    regla sale de mirar 2025 y 2026: se revisa con junio de 2027). Contra el reparto, desde 2025:
    RMSE 0,54 contra 5,68 (Diebold-Mariano p = 0,05). Sin paritaria del mes (el boletín sale con
    atraso), la variante sin ese término: `1,0942 + 0,6601 × NG sin rubros + 10,4365 × [jun o dic] − 9,6813 × [jul o ene]`
    (julio de 2024 a octubre de 2026: RMSE 3,00, R² 0,81, MAPE 130%, peor en MAPE que el reparto).
  - **Paquetes turísticos (09.6)**: el INDEC no publica 09.6 solo sino junto con 09.3 (el residuo
    09 − 09.1 − 09.4 − 09.5). El modelo de esa mezcla (NG sin rubros y mes calendario, 2019 a 2026)
    se aplica a 09.6; 09.3 sigue con precios propios. Es una aproximación: no se puede validar 09.6
    por separado, y como en la mezcla 09.6 pesa un tercio, el modelo probablemente subestima sus
    saltos de enero y julio.
  - **Alquiler (04.1.1)**: los contratos ajustan cada varios meses por el acumulado del ICL y están
    escalonados, así que el stock sube cada mes el promedio de las variaciones mensuales del ICL de
    los últimos 6 meses, tomado con un mes de rezago (`indice.servicios.alquiler_icl`). Elegido en
    julio de 2021 a diciembre de 2023 y probado en 2024 a 2026; mejora en las seis regiones. Los
    meses anteriores a noviembre de 2026 quedan como se publicaron (D-56). Como usa hasta el mes
    anterior, el dato del mes se conoce el día 1.
  - Semanal: expensas y paquetes por devengado de la variación del mes, como educación.

- **D-65 (18/11/2026). Hoteles, servicios médicos y paquetes turísticos, desde noviembre de 2026.**
  Decisión de Tadeo (hoteles entra aunque su MAPE empeora: 149% contra 136% del reparto, inflado por
  meses con variación cerca de cero; RMSE 8,71 contra 15,77 y R² 0,69 contra −0,02). Julio de 2024 a
  octubre de 2026, GBA, fuera de muestra:
  - **Hoteles (11.2)**: nivel general sin rubros y mes calendario (2019 a 2026).
  - **Servicios médicos (06.2)**: `0,618 × NG sin rubros(t) + 0,382 × IPCBA servicios para pacientes
    externos(t−2)` (combinación convexa, 2022-05 a 2026-10). Contra el reparto: RMSE 1,31 contra
    1,91; MAPE 36% contra 40%; R² 0,40 contra −0,26. El IPCBA (IDECBA, `ipcba.py`) se usa solo como
    insumo, con dos meses de rezago (se conoce antes del mes a estimar); no se compara con el INDEC.
    Se baja de la página del IPCBA y, si no se puede, se usa la copia más nueva (`config/ipcba`).
    Sin el IPCBA de dos meses antes, el mes queda sin modelo (reparto).
  - **Paquetes turísticos (09.6), desarrollado**: el INDEC publica 09.3 y 09.6 juntos. En D-64 el
    modelo de la mezcla se aplicaba a 09.6, pero en el índice 09.3 va con precios propios, así que
    los saltos de 09.6 quedaban diluidos. Ahora se modela el 09.6 implícito del INDEC: (mezcla −
    0,68 × bienes) / 0,32 (pesos de GBA; bienes del INDEC como aproximación de 09.3), con nivel
    general sin rubros y mes calendario. Evaluado como entra al índice (09.3 con bienes y 09.6
    modelado, contra la mezcla del INDEC): RMSE 4,80 contra 5,43 del modelo de D-64 y 6,27 del
    reparto; MAPE 170% contra 246% y 289%; R² 0,38 contra 0,20 y −0,06. El IPCBA de paquetes
    turísticos se probó y no mejora (del mismo mes no se conoce a tiempo; del anterior empeora).
  - **Pendiente (salarios, para revisar con el ISCEER)**: las expensas usan la paritaria de
    encargados del mismo mes, que el boletín publica con atraso; casi siempre corre la variante sin
    paritaria (peor en MAPE que el reparto). Revisar con el índice de salarios del CEER si se puede
    tener la paritaria del mes a tiempo (actas firmadas, como la de SUTERH de septiembre de 2026 que
    fija sin aumento de octubre a febrero).
- **D-66 (18/11/2026). Consultoras: datos de sus páginas y un dato por consultora.** EcoGo publica
  cada informe del RPM en su sitio: se leen la lista y los informes nuevos (`consultoras.py`, respeta
  robots.txt, pausa de 3 s) y se guardan en `data/otras/consultoras/ecogo.csv`, solo cuando el texto
  trae el dato con una frase inequívoca ("El RPM subió 0,37% en la segunda semana", "Noviembre se
  encamina a 1,9% mensual", "registró un incremento del 2,1% mensual en el nivel general"). Si el
  mismo dato está cargado a mano, vale el de la página. Correcciones: el 0,5% semanal de alimentos de
  EcoGo para la primera semana de noviembre era el supuesto de su proyección ("con 0,5% semanal para
  alimentos en las semanas que faltan"), no una medición, y se sacó; el 1,8% de octubre que El
  Cronista atribuyó a EcoGo era su proyección previa (el RPM de octubre dio 2,1%). En los gráficos,
  cada consultora aparece una sola vez por período: el dato mensual publicado y, si no hay, su última
  proyección. X y LinkedIn prohíben la lectura automática (robots.txt): lo que una consultora publica
  solo ahí se carga a mano.
- **D-67 (18/11/2026). El ipceer con la semana de cada consultora (comparación aparte).** LCG y EcoGo
  cierran la semana el miércoles y Econviews el jueves; el ipceer va de lunes a domingo. Con el índice
  diario de alimentos se rearma la variación con esas semanas, con el mismo devengado (promedio de los
  siete días contra los siete anteriores) y solo con las dos semanas completas. Rehace la semana ISO
  publicada con diferencias de 0,01 a 0,02 pp. Primer resultado (semana cerrada el miércoles 11/11,
  Nacional): 0,24% contra 0,15% de la semana ISO; LCG midió 0,8%. El ipceer publicado no cambia. En
  GitHub, los días de fines de octubre que no tiene se toman del índice diario de la PC, llevado a la
  base de GitHub.
- **D-69 (19/11/2026). Tablas por consultora y carga manual.** En Consultoras, dos tablas (semanal y
  mensual) con las consultoras en filas y los períodos en columnas; cada número lleva a donde se
  publicó. Lo que no se puede leer solo (X, LinkedIn, notas sueltas) se carga desde la misma tabla:
  "Cargar o corregir" abre GitHub con el dato listo en un issue; si lo abre la dueña del repositorio,
  el workflow `dato_consultora.yml` lo valida, lo guarda en `config/externos_manual.csv`, rearma la
  página y cierra el issue (si lo abre otra persona no pasa nada). Lo cargado a mano vale sobre la
  carga automática y sobre `externos.csv`; "Borrar dato" deja una fila que lo tapa.
- **D-70 (19/11/2026). El hilo se publica desde la página de publicaciones del CEER.** La pestaña Hilo sale del tablero: el hilo semanal y sus placas están en publicaciones-ceer (pestaña IPCEER, dentro de Inflación), que baja el tablero publicado y dibuja las mismas placas. El ipceer sigue armando el hilo (`D.hilo`); solo cambia dónde se muestra. Las placas llevan el logo unificado `ceer_ipceer`.
- **D-71 (25/11/2026). Dos PC como nodos idénticos.** La HP15 y la ThinkPad corren la misma tarea
  diaria. Cada PC tiene un nombre de nodo (variable de usuario `IPCEER_NODO`; sin ella es `hp15`). Lo
  que sube cada una es idempotente y no pisa: paneles diarios a `datos-base` solo si faltan, zips de
  SEPA al release solo si faltan (así cada día queda en PC y GitHub, también los que hoy solo tiene la
  HP15), latido `estado_<nodo>.json`, y el tablero y los datos de la ThinkPad como
  `tablero_thinkpad.html` y `datos_thinkpad.json` (la HP15 sigue con `tablero.html` y `datos_pc.json`).
  `vigilancia.yml` abre un issue si un nodo pasa 30 h sin latido y uno urgente si pasan los dos. El nodo
  nuevo se arma con `scripts/nodo_nuevo.ps1`, que trae el historial cerrado de `datos-base` y del release
  y marca las reglas de clasificación como aplicadas para no reconsolidar con historia parcial. No cambia
  el método: no altera ningún número publicado.
- **D-72 (25/11/2026). Recuperación de SEPA acotada a los días recientes.** La descarga va primero al
  portal y después a la Wayback Machine, y tanto la Wayback como el respaldo del release se limitan a
  los últimos `descarga.ventana_recuperacion_dias` (15). Motivo: la ThinkPad, sin `wayback.csv`, se puso
  a bajar capturas de 2025 durante horas y nunca llegó a pedirle al portal los días nuevos. No cambia
  ningún número publicado.
- **D-73 (25/11/2026). Tareas con la sesión del usuario en equipos con dominio.** En la ThinkPad las
  tareas registradas con usuario y contraseña nunca corrieron (resultado 267011, "todavía no se
  ejecutó"). `scripts/reparar_tareas.ps1` las pasa a correr con la sesión del usuario (también con la
  PC bloqueada), sin esperar la detección de red, y deja la PC sin suspenderse con el cargador puesto.
  Límite: si se cierra la sesión o se apaga la PC no corren; lo cubre la HP15 y lo avisa la vigilancia.
- **D-74 (25/11/2026). Relevador automático de consultoras y revisión contra sus cuentas de X.**
  `consultoras_auto.py` corre en `otras_fuentes.yml` (todos los días a las 9:41) y suma dos lecturas a
  la de la página de EcoGo (D-66), con frases inequívocas y el enlace a cada dato:
  (1) las cuentas de las consultoras en X **por la API oficial**, solo si está el secret
  `X_BEARER_TOKEN` (pago por uso, unos USD 0,005 por tuit; se guarda el último tuit visto de cada
  cuenta). x.com no se lee directo: su robots.txt lo prohíbe y pide sesión iniciada. Cuentas y lector de
  cada formato en `config/consultoras.yaml` (EcoGo, Econviews, Analytica); (2) notas de prensa por RSS
  (Infobae, Perfil, El Economista, Ámbito; El Cronista no, su robots.txt lo prohíbe): solo frases que
  nombran a una única consultora, traen una sola cifra y dicen la semana o el mes. Prioridad: carga desde
  el tablero > página o cuenta de X de la consultora > `externos.csv` > prensa automática.
  Revisión del 25/11 contra las cuentas de X (cargada en `externos.csv` con el enlace al tuit): EcoGo
  alimentos semanal 1.ª, 2.ª y 3.ª de octubre (0,08%, 1,03%, 0,59%), alimentos mensual de agosto, septiembre
  y octubre (1,1%, 2,1%, 2,5%; el 2,4% de octubre era de una nota previa al cierre) y la 2.ª de noviembre
  en 0,26% (no 0,24%); Econviews 3.ª y 4.ª de septiembre, 3.ª de octubre y octubre mensual (2,2%), con
  las fechas y enlaces reales de las semanas ya cargadas; Analytica 2.ª y 3.ª de octubre (tuits de
  Liliana Franco); C&T y Equilibra de septiembre (1,9% ambas, dicho en sus tuits de octubre); FIEL en
  CABA, 2.ª de noviembre (tuit de M. Kanenguiser); Infla Argy (@inflargy, alimentos y bebidas semanal, W43 a W47; su proyección viene como rango y no se carga). No se cargó el tuit de Econviews del 6/10 que repite el
  rótulo "cuarta semana de septiembre" con otro valor (0,5%). Pendiente de revisar: LCG y Analytica
  rotulan "cuarta semana de octubre" en W44, pero con el criterio de `semana_del_mes` es W43 (octubre de
  2026 tiene cinco jueves). No cambia el método del índice.
  Ampliación (30/11/2026): lectores de C&T (IPC mensual de GBA), IPC Online (mensual de Bahía Blanca), cierre
  mensual de Infla Argy y "en el mes" de Econviews; datos de la 4.ª semana y de noviembre cargados con su tuit.
  Ampliación (2/12/2026): BluePrices (relevamiento en línea que replica al INDEC: semanal total y alimentos,
  mensual y proyección), Equilibra y CREEBBA con lector propio; FIEL de noviembre por tuit de M. Kanenguiser;
  Invecq, Almaceneros de Córdoba y Analytica de noviembre por el tuit de Guille López (Cadena 3). El 1,8% que ese
  tuit atribuye a EcoGo no reemplaza su proyección del RPM (1,9%, de su página): se espera el RPM de noviembre.
- **D-75 (26/11/2026). Comparación con consultoras.** El "promedio de 4 semanas" que publican las
  consultoras es el acumulado de sus últimas 4 semanas: se compara con nuestras 4 semanas encadenadas (antes
  se comparaba con el promedio simple semanal, unas 4 veces menor). El tablero suma la inflación acumulada
  por consultora desde la semana que se elija; una semana sin dato de una consultora no suma y se indica.
  No cambia ningún número del índice. (Corregida en D-94: no es un acumulado, es el promedio de cuatro semanas
  contra el de las cuatro anteriores.)
- **D-76 (27/11/2026). El relevamiento de tiendas en línea pasa a la ThinkPad.** La tarea diaria de la
  ThinkPad corre todos los días a las 08:00 y a las 13:00 (`scripts/nodo_scrapeo.ps1`) y, con
  `IPCEER_SCRAPEO=1`, releva ella misma las tiendas en línea (`ipceer web`) además de SEPA. Lo propio se
  guarda como `data/web/AAAA-MM-DD.parquet` y se sube al release como `web_thinkpad_<fecha>.parquet`;
  lo de GitHub (`gh_`) sigue llegando y, para un mismo artículo, gana lo de la PC. El relevamiento de
  GitHub Actions se apaga recién cuando varios días seguidos den lo mismo (artículos y precios por
  tienda). Otras fuentes y telefonía se mueven después, de a una. La HP15 sigue igual, como respaldo.
- **D-78 (28/11/2026). Fail-safe de SEPA en cada PC y en GitHub.** Diagnóstico del 27 y 28/11: las dos
  PC quedaron sin latido; la ThinkPad bajó SEPA pero nunca lo subió, porque la subida era el último
  paso y la corrida se colgaba antes, en el backup de repos a OneDrive. Cambios: (1) SEPA sube a GitHub
  apenas se baja (`scripts/subir_sepa.ps1`, paso "SEPA a GitHub"), con latido mínimo; (2) tarea de
  Windows "IPCEER guardia" cada 2 horas y al iniciar sesión (`scripts/guardia.ps1`): si no hay una
  actualización corriendo, baja y procesa SEPA y lo sube; si la hay, sube lo que ya bajó; si la última
  actualización completa terminó hace más de 20 h, la relanza; deja `logs/guardia.csv` y avisa en
  Windows si falla; (3) el backup de repos va al final, con tope de 20 minutos, y solo en la HP15;
  (4) `vigilancia.yml` (cada 3 h) abre un issue si a partir del mediodía el zip de SEPA de ayer no está
  en el release. No cambia ningún número.
- **D-79 (28/11/2026). Intervalo de confianza al 95% del semanal de alimentos (experimental).**
  `src/ipceer/ic.py`. El semanal de alimentos (Jevons encadenado, solo SEPA) se replica exacto desde
  los paneles; la incertidumbre se mide remuestreando con reposición los comercios que informan a SEPA
  dentro de cada región (bootstrap por conglomerados, 400 réplicas) y recalculando clase, región y
  nacional con los ponderadores de la canasta. IC = variación publicada ± 1,96 errores estándar.
  También se informa el error remuestreando productos (supone comercios independientes, da menos).
  Primeros resultados: error estándar de 0,06 a 0,07 pp en GBA y 0,03 pp en el nacional (S44 y S45).
  Queda en `datos.json` (clave "ic") y `resultados/ic_semanal.csv`; NO entra al hilo ni a los
  gráficos hasta que Tadeo lo decida.
- **D-80 (28/11/2026). Las tiendas en línea vuelven a relevarse solo en GitHub.** Prueba de D-76 en la
  ThinkPad (red del Municipio), 27/11: 52 tiendas bien y 8 que cortan la conexión (Easy, Electrolux,
  Liliana, Mundo del Juguete, OnCity, Pardo, SBS, Whirlpool), todas bien desde GitHub ese mismo día;
  la corrida de las 13 h perdió la red a mitad de camino (58 tiendas en cero) y la del 28 se cortó en
  ese paso. GitHub relevó 65 de 66 tiendas (594 mil artículos). Se apaga el relevamiento en la PC
  (`indice.web.relevar_en_pc: false`); la PC sigue trayendo lo de GitHub. La ThinkPad queda para SEPA.
- **D-81 (30/11/2026). Un período con menos de la mitad de sus días no sirve de base.** El panel
  mensual de octubre de 2026 tiene 8 de 31 días (del 24 al 31: antes no hay paneles diarios). Con el
  devengado, noviembre contra esos 8 días compara el promedio de noviembre con el nivel de fines de
  octubre, y daba 0,51% en alimentos GBA cuando sus cuatro semanas encadenadas suman 0,94%. Regla: si
  un período tiene menos de la mitad de sus días con datos, al principio de la serie se saca (la serie
  arranca en el primero completo, base 100) y en el medio deja sin dato la variación del siguiente.
  Noviembre queda como base y diciembre es la primera variación mensual. Lo mismo vale para las
  semanas (la 43 tiene 2 de 7 días).
- **D-82 (30/11/2026). Arrastre y aumento del mes.** La variación mensual (promedio del mes contra
  promedio del anterior, con las semanas) se separa en dos partes que suman el total: el arrastre del
  mes anterior (nivel de su última semana contra su promedio: lo que el mes gana aunque los precios
  no se muevan) y el aumento del mes (el resto). El mes en curso aparece desde el primer día, aunque
  todavía no tenga días propios (entonces es todo arrastre). Gráfico: arrastre y aumento apilados,
  total con un punto. Si el mes anterior está incompleto (D-81) y el mes tiene todas sus semanas, se
  muestra su variación con las semanas encadenadas, en gris y rotulada (noviembre de 2026: 0,94%). Los PC suben ahora todos los paneles diarios que GitHub no tenga, para
  completar octubre si alguno lo guardó.
- **D-68 (18/11/2026). Rotación sin ponderar.** Además de la parte de la canasta (ponderada) cuyos
  precios cambiaron, subieron y bajaron, se publica la parte de los precios relevados que cambió,
  contando cada precio igual (y cuántos son).

- **D-83 (07/12/2026). Lo que queda sin relevar se omite; la dirección entra en las evaluaciones.**
  Lo que no se mide ni se modela (3,6% de la canasta nacional, 3,9% en GBA: peluquería, reparación de
  la vivienda, taller y otros servicios del auto, seguros y otros servicios, gimnasios y clubes,
  pasajes aéreos y menores) se comparó con el resto del nivel general del INDEC (GBA, jul-24 a oct-26;
  donde el INDEC los publica mezclados con bienes, el servicio se despeja restando los bienes del INDEC
  con su peso). Todos juntos le restan al nivel general 0,02 pp por mes y le agregan un error de
  0,04 pp; corregir por la brecha de los últimos 12 meses lo deja en 0,037 pp. Se mantiene el reparto
  (no se imputa nada propio). Además, toda evaluación de modelos informa el acierto de dirección: el
  porcentaje de meses en que el modelo acierta si el rubro se acelera o se desacelera respecto del mes
  anterior, con una prueba binomial sobre los meses en que dos modelos difieren. Un modelo que erra
  apenas más pero acierta más la dirección se muestra y se considera (caso del alquiler: ICL de 6
  meses, RMSE 1,54 y 64% de acierto, contra una red elástica con 1,90 y 75%). Pruebas en Julia
  (`scripts/julia`): modelo estructural con filtro de Kalman, con regresores, red elástica y 500
  simulaciones por mes; solo la red elástica de restaurantes le gana al modelo del índice (RMSE 0,66
  contra 0,79; dirección 73% contra 65%), con un sesgo de +0,26 pp significativo. Queda como candidata,
  sin adoptar.

- **D-84 (08/12/2026). Salarios: el repositorio de paritarias pasó a privado.** Desde fines de
  noviembre `marcos-sacca/salarios` es privado y las descargas sin credencial daban 404, así que los
  modelos de restaurantes, educación y expensas corrían con sus variantes sin salario sin que nadie lo
  viera (solo un aviso en el log). Ahora se baja por la API de GitHub probando, en orden, la variable
  `IPCEER_SALARIOS_TOKEN`, `GH_TOKEN` o `GITHUB_TOKEN`, la sesión de `gh` y la credencial con la que
  git ya sube a GitHub en la PC. Si nada funciona, se usa la copia de `config/salarios` (Excel,
  acuerdos y último nowcast al 08/12/2026), que hay que actualizar a mano si el acceso se pierde.

## 6. Qué medimos, qué estimamos y qué falta (actualizado el 18/11/2026; detalle en D-55 a D-68)

Peso en la canasta nacional del INDEC (clases de `config/ponderadores_clase.csv` ponderadas por
región), según `config/cobertura.yaml`, que es la misma clasificación del gráfico de torta del tablero:

| Estado | Bienes | Servicios | Total |
|---|---|---|---|
| Relevados e incluidos en el índice | 63,1% | 18,1% | 81,2% |
| Sin relevar, estimados con un modelo | | 15,2% | 15,2% |
| Sin relevar | 0,1% | 3,5% | 3,6% |

**Relevados e incluidos.**
- Supermercados (SEPA): alimentos y bebidas, limpieza, cuidado personal, mascotas, útiles.
- Tiendas en línea (D-52, desde la semana 47): ropa y calzado, hogar, electrodomésticos, farmacia,
  motos y bicicletas, repuestos, teléfonos, electrónica, juguetes, deporte, libros.
- Tarifas por norma (D-53): electricidad y gas, agua, servicio doméstico, colectivos y subte.
- Prepagas (D-53): cuotas de la Superintendencia de Servicios de Salud.

- Alquiler con el ICL (D-56) y combustibles: dataset de Energía (Res. 1104) ponderado por gasto. Los
  precios vigentes del surtidor cubren lo que Energía todavía no publicó solo si las estaciones siguen
  informando; desde la semana 46 de 2026 no pasa (D-91).

- Desde D-60, también autos (guía de la CCA), telefonía móvil, internet, TV paga, streaming (Max y
  Netflix), cine (Cinemark Hoyts), teatro (Complejo Teatral de Buenos Aires) y diarios (Clarín, El
  Cronista); los relevados desde noviembre de 2026 entran desde su segundo período.

**Estimados con un modelo.** Restaurantes (11.1, 8,6%) con alimentos, el nivel general sin estos rubros
y el salario de convenio gastronómico; educación (10, 2,3%) con un modelo propio para marzo y, el resto
del año, el nivel general sin estos rubros y las paritarias (D-62); servicios médicos y odontológicos
(06.2, 1,6%) con el nivel general sin estos rubros y el IPC de la Ciudad de esos servicios de dos meses
antes; expensas (04.1.3, 1,2%) con el nivel general sin estos rubros, la paritaria de encargados de
edificio y el aguinaldo de junio y diciembre; paquetes turísticos (09.6, 0,5%) y hoteles (11.2, 0,4%)
con el nivel general sin estos rubros y el mes del año (D-64 y D-65). Todos desde noviembre de 2026.
Telefonía fija (08.3.1, 0,6%) con el aumento de las mismas empresas en móvil e internet (D-59).

**Sin relevar, de mayor a menor peso.** Peluquería (0,7%), servicios recreativos y deportivos (0,6%;
gimnasios, clubes), reparación de la vivienda (0,6%), otros servicios del auto (0,4%; estacionamiento,
peajes), seguros (0,4%) y el resto con menos de 0,3% cada uno (otros servicios, tintorería, talleres
mecánicos, pasajes aéreos, telas, correo). Para estos el índice reparte el peso entre lo medido (no
imputa nada propio).

**Lo que está incompleto dentro de lo incluido.**
- Alimentos: carnes (8,9% de la canasta), verduras (2,7%) y frutas (1,3%) salen solo de
  supermercados, donde la muestra de frescos es chica. Los frescos por kilo de la web se calculan
  aparte (D-54); faltan comercios tradicionales (carnicerías, verdulerías, panaderías).
- Bebidas alcohólicas y tabaco (02): el tabaco no se mide (listas de precios de las tabacaleras).
- Tiendas en línea: sin historia hasta la semana 47; la primera validación contra el INDEC es con
  diciembre, en enero.
- Tarifas: electricidad y gas solo de las distribuidoras leídas (Edenor, Edesur, Metrogas, Naturgy
  BAN), sin las cantidades por categoría (pedido a ENARGAS pendiente); agua (AySA) cargada a mano;
  colectivos y subte solo de GBA, con meses de la Provincia sin resolución; faltan colectivos y
  trenes nacionales.
- Prepagas: las 13 entidades más grandes; varias declaran tarde o saltean meses (Medicus, Galeno,
  Avalian): el mes se calcula con las que declararon y se revisa cuando declaran (D-63).
- Combustibles semanal: sin fuente desde la semana 46 de 2026; las estaciones dejaron de informar al
  surtidor (D-91). El mensual entra con el dato de Energía, unos 20 días después de cerrado el mes.
- Telefonía, internet, TV y streaming: planes publicados de las principales empresas (Claro, Movistar,
  Personal, Telecentro; Max y Netflix); Disney+ no se puede leer (robots.txt).
- Cine y teatro: Cinemark Hoyts y el Complejo Teatral de Buenos Aires (público); falta el teatro
  comercial (Plateanet y Alternativa Teatral cargan los precios por JavaScript).
- Diarios: suscripciones digitales de Clarín y El Cronista; La Nación no publica la página de planes.
- Autos: guía de la CCA, entra cuando hay dos meses de la guía.
- Semanal: los servicios suben una vez por mes, así que el nivel general semanal salta la primera
  semana de cada mes (D-53).

## 7. Indicadores que el INDEC no mide (D-30)

Rotación de precios (parte que sube y baja, tamaño medio, difusión ponderada), precios por cadena y
por región (modelo de efectos fijos producto-cadena), inflación por cadena, canasta básica por cadena,
mapa por provincia y partido, índice diario contra un día base para eventos, hilo semanal. Detalle de
cada uno en la pestaña Metodología del tablero.

## 8. Dónde corre cada parte (D-32, D-33)

- **D-33. Plan A (11 de noviembre de 2026): bajar, procesar y almacenar en internet; la PC solo calcula.**
  - `respaldo_sepa.yml` baja los zips de SEPA a las 04:47, 08:17 y 20:17 y los guarda en el release
    `sepa-archivo`.
  - `procesar_sepa.yml` corre después de cada respaldo (y a las 06:37 y 12:37): baja cada zip que no
    tiene su `proc_AAAA-MM-DD.tar`, lo procesa con el mismo código que la PC
    (`lectura.procesar_zip_diario`: panel diario, mapa por departamento y municipios) y sube el
    `.tar`. Procesa hasta 4 días por corrida, empezando por los más nuevos, desde 3 días antes del
    último día que tiene la PC (no reprocesa la historia). Los límites de departamentos los baja
    una vez de Georef, la misma fuente que usa la PC, y los guarda en el release.
  - La PC, en el paso "SEPA: procesamiento", primero trae los `.tar` y los desarma en `data/` (solo
    acepta las rutas esperadas). Procesa por su cuenta un zip solo si GitHub no lo procesó después
    de 2 días (`descarga.procesar_local_tras_dias`); así, si GitHub falla, el dato llega igual con un
    día de demora. Sigue bajando y guardando los zips (el archivo propio de SEPA), que no consume
    procesador.
  - `otras_fuentes.yml` (todos los días 09:41) baja Cañuelas, Mercado Central, Zonaprop (Ciudad y
    GBA), PAMI, BCRA, prepagas, normas de Infoleg, boletines de la Ciudad y la Provincia (con OCR) y
    la guía de autos de la CCA, y deja `otras.tar.gz`. La PC lo trae (`ipceer otras --desde-github`) en lugar
    de bajarlo; si GitHub no responde, lo baja ella.
  - `precios_web.yml` baja las tiendas en línea en cuatro partes; la PC trae el resultado.
  - En la PC quedan: la base de unos 15 GB (paneles), la consolidación semanal y mensual, la
    carrera, el cálculo, el tablero y el respaldo.
- Opciones siguientes (para decidir): B, todo el cálculo en GitHub con la base en Cloudflare R2;
  C, un servidor gratuito de Oracle Cloud (hoy 2 procesadores y 12 GB, con riesgo de que lo
  recuperen si está inactivo); D, otras máquinas como recolectoras.

- **D-83 (07/12/2026). Tercer nodo en Oracle Cloud (opción C de la sección 8).** Un servidor gratuito
  (Ampere A1, Ubuntu, región San Pablo) con `scripts/nodo_oracle.sh`: trae el código, prueba si el
  portal de SEPA le responde (a GitHub y a la nube de Claude les da 403), baja y procesa SEPA, sube
  zips y paneles que falten y deja `estado_oracle.json` en el release con el final del registro. No
  hace falta entrar al servidor para mantenerlo: cada corrida baja el código nuevo de `main`. Si el
  portal también lo rechaza, el servidor queda para cálculo y scrapers (siguiente paso).

- **D-84 (08/12/2026). Núcleo, estacionales y regulados; bienes y servicios.** Cada clase del IPC se
  asigna a la categoría del INDEC de la mayoría de su gasto (`categorias.py`): estacionales (frutas,
  verduras, prendas de vestir, transporte aéreo, paquetes turísticos, hoteles), regulados (tabaco, agua,
  electricidad y gas, prepagas, combustibles, transporte público, correo, telefonía, educación formal) y
  núcleo (el resto). Bienes y servicios siguen la CCIF (electricidad, gas y agua son bienes). Se agregan
  igual que el nivel general (Laspeyres encadenado con los ponderadores de la canasta) y arrancan con él
  (semana 47 de 2026). Es una aproximación: el INDEC clasifica por producto, no por clase.
- **D-85 (08/12/2026). Factores que explican la variación (incidencias).** Para el nivel general (por
  división) y para alimentos (por clase), en el país y en GBA, semanal y mensual: incidencia = peso en la
  canasta x nivel del período anterior x variación, sobre la suma de pesos x niveles de los componentes
  con datos. Es la misma fórmula del índice, así que las incidencias suman la variación del agregado.

**D-86. Estética de los gráficos igual a la del bot de publicaciones.** Todos los gráficos del tablero pasan por un mismo ajuste al dibujarse (`estiloBot` en `web/template.html`): números de los ejes en Cascadia Code de 12 px, nombres de categorías en Inter, grilla solo en el eje de valores con el cero marcado, sin bordes de eje, leyendas con cuadrados de 12 px y, en los gráficos de barras de una sola serie con hasta 14 barras, el valor escrito en cada barra (los negativos de las barras horizontales, del lado del cero, para no pisar la etiqueta). Si dos rayas del eje quedan con el mismo rótulo por el redondeo, se agregan decimales. Es el estilo de los gráficos estáticos de los apartados "Datos" del bot de publicaciones.

Ajuste a D-85: la incidencia de cada división en el nivel general es la suma de las incidencias de sus clases (las filas de división no traen ponderación propia y daban vacío). Lo que no explican las clases con precios propios (rubros estimados con modelo, servicios de otras fuentes) va como "Rubros sin precios propios", para que las incidencias sumen la variación publicada; los NaN de clases sin precios cuentan como faltantes. En la tarjeta de bienes y servicios, si una serie no tiene variación semanal (los servicios se relevan por mes) se aclara arriba del gráfico con su último dato mensual.

**D-87. Factores explicativos y categorías en la pestaña Series.** Los factores de la inflación (D-85) y las aperturas por categoría (D-84) se mudan a la pestaña Series, arriba de todo; el resumen queda con la inflación semanal y la mensual. Los factores se calculan para el nivel general y para alimentos, semanales (últimas 12 semanas) y mensuales (últimos 6 meses), del país y de GBA, y se puede elegir el período. Cada período trae: la incidencia por división (o por clase en alimentos), la incidencia de núcleo, estacionales y regulados, la de bienes y servicios, las 10 clases que más empujaron para arriba y para abajo, y la difusión (qué parte de la canasta con precios propios subió y cuál bajó, ponderada por peso, con un umbral de 0,005%). Todas las aperturas suman la variación publicada: lo que no explican las clases con precios propios va como "Rubros con dato mensual o modelo" (servicios con dato mensual, como alquileres, prepagas y tarifas, que entran enteros en la primera semana del mes, y rubros estimados con modelo). Solo se muestran los períodos con variación publicada (D-81). Las variaciones por categoría tienen vista semanal (líneas) y mensual (barras por categoría). De la pestaña Series salen la tabla semanal, la serie mensual y la empalmada, y la tabla de eventos; queda solo el índice diario.

**D-88. Paneles de tiendas en línea día por día (operación, sin cambio de método).** Desde el 15/12/2026 el tablero de GitHub no terminaba: armar los paneles web juntaba todos los días relevados en una sola tabla, la clasificaba fila por fila en Python y la abría en las seis regiones antes de agregar; con 34 días superaba los 16 GB del runner y GitHub lo daba de baja sin log. Ahora cada día se clasifica por separado (las clases ya resueltas se reutilizan), se guarda reducido en una carpeta temporal y cada período agrega por artículo antes de abrirse en regiones. Con cuatro días reales el pico bajó de 5,5 GB a 1 GB y los paneles mensual y semanal salen idénticos fila por fila. El índice no cambia.

**D-89 (23/12/2026). Archivo público de SEPA desde agosto de 2024 (dato para probar, no entra al índice).** El portal guarda solo siete días y el archivo propio empieza el 12/11/2026, así que el método se había elegido con 2017-2018. El proyecto Preciazo (`github.com/catdevnull`) archiva desde el 19/8/2024 el zip que publica el portal cada día, reempaquetado en `.tar.zst` con los mismos csv, y mantiene un índice público (`sepa-precios-metadata/index.json`). Al 23/12/2026 tiene 727 de los 857 días: faltan abril, mayo y junio de 2026 enteros, 14 días de marzo, 8 de septiembre y 17 sueltos. `lectura.procesar_zip_diario` lee ese formato con el mismo código que los zips (test: el mismo panel, fila por fila). La ThinkPad lo baja sola a `Documents\SEPA\historico` (`ipceer archivo-publico`, `scripts/sepa_historico.ps1`). De enero de 2022 a agosto de 2024 no hay copia pública: el proyecto de santiagoriverti cita archivos semestrales que tiene en un Drive propio.

**D-90 (23/12/2026). Tres errores del cálculo semanal: semanas sin aumento, promociones y clases sin datos.** Alimentos no cambia y el mensual tampoco.
  - **Semanas sin aumento.** Lo que entra por devengado (tarifas, alquiler, prepagas y autos, D-53) solo tenía dato en la semana del aumento. En las otras tres la clase quedaba como faltante y el agregado le ponía el promedio de las demás, así que un servicio que sube una vez por mes subía también el resto del mes. Ahora esas semanas van en cero, y solo si está el dato del mes: una semana que ya toca un mes sin dato publicado sigue faltando (`servicios._a_semanas`).
  - **Promociones de telefonía y TV.** El precio de un plan es el de lista (tachado) si la página lo muestra. El 18/12 Movistar sacó el "Antes $31.530" de Movistar TV Max y dejó los mismos $15.765: el cálculo lo leyó como una baja del 50% y restaba 0,20 puntos al nivel general de GBA de la semana 51 y 0,13 al de la 52. Ahora, cuando el precio de lista aparece o desaparece, también se compara el visible contra el visible y vale el cambio más chico (`telefonia.precio_comparable`).
  - **Clases sin datos (0/0).** Una clase sin precios en su primera semana daba 0/0 y ese resultado se arrastraba a todas las siguientes: en GBA, 34 de 68 clases tenían variación semanal; ahora 66. No movía el nivel general, pero las dejaba afuera de los factores explicativos, la difusión y las clases que más suben y bajan.
  - **Efecto en el nivel general de GBA:** semana 47, de 0,40% a 0,31%; 48, de 0,19% a 0,15%; 49 y 50, igual; 51, de 0,06% a 0,20%; 52 (parcial, al 22/12), de −0,05% a 0,06%. Las cuatro semanas de noviembre pasan de 1,88% a 1,71% (INDEC: 1,8%) y las cuatro de diciembre, de 1,57% a 1,82%.

**D-91 (23/12/2026). Combustibles: Energía mudó el dataset y el surtidor casi no se actualiza.**
  - **Mensual.** En noviembre Energía rearmó el portal y el dataset de precios y volúmenes (Res. 1104/2004) cambió de id: el viejo da 404 y la serie había quedado en octubre. Se usa el nuevo (`precios-eess---resolucion-1104-04`), que ya trae noviembre: entre 3.560 y 3.700 estaciones por producto líquido, +0,5% contra octubre en el país y +0,6% en CABA y Buenos Aires. Los años cerrados ya bajados con los ids viejos no se vuelven a bajar.
  - **Semanal.** Las estaciones dejaron de informar en "Precios en surtidor": al 2/11, el 17% de los precios vigentes se había actualizado en la última semana y el 58% en los últimos 30 días; en la semana 46, el 0,8%, y desde la 47, menos del 0,5%. Esos precios quietos entraban como variación cero. No lo son: de los que figuran vigentes con fecha de septiembre u octubre, el 57% ya tenía otro precio en las declaraciones de noviembre de la Res. 1104. Desde ahora un período vale solo si se actualizó al menos el 5% de los precios en la semana o el 30% en el mes (`indice.servicios.surtidor`); si no, queda sin dato. Hoy no pasa ninguna semana desde la 46: combustibles vuelve a no tener fuente semanal y entra al mensual cuando Energía publica (noviembre salió el 21/12).
  - **Avisos.** GitHub no llega al portal de Energía y el paso terminaba bien igual, así que nadie se enteró de que la última copia era del 18/11. Ahora la PC sube sus copias a `datos-base` (`subir_paneles.py`), `ipceer combustibles` y `ipceer surtidor` terminan con error si falla una fuente (la corrida lo anota y avisa) y el flujo de telefonía abre un issue si la última copia tiene más de 4 días.

**D-92 (23/12/2026). El método contra 23 meses del INDEC (septiembre de 2024 a noviembre de 2026).** No cambia el índice publicado. Se procesó el archivo público de SEPA (D-89) con miércoles y sábados de cada mes y se comparó alimentos GBA con el INDEC y con EcoGo, LCG y Econviews en los mismos meses. Faltan en origen abril a junio de 2026, y julio queda afuera porque se compararía contra marzo. Series, programas y resultados en `docs/diagnosticos/2026-12/`.

| Alimentos GBA contra el INDEC | Error medio | Error cuadrático | Sesgo | Correlación |
|---|---|---|---|---|
| Mensual publicado (D-15) | 1,10 | 1,56 | −0,11 | −0,29 |
| Semanal publicado (D-37), sobre meses | 1,02 | 1,47 | −0,37 | −0,08 |
| Mensual, frescos solo por kilo | 0,91 | 1,25 | −0,12 | 0,37 |
| Ídem, verduras: promedio de SEPA por especie y mayorista | 0,79 | 1,06 | −0,13 | 0,62 |
| Mensual con verduras, frutas y carnes del INDEC (límite) | 0,23 | 0,29 | −0,04 | 0,98 |
| EcoGo | 1,00 | 1,27 | 0,37 | 0,42 |
| LCG | 1,00 | 1,41 | −0,04 | 0,33 |
| Econviews (16 meses) | 0,74 | 1,00 | −0,05 | 0,76 |

  - **Todo el error está en los frescos.** Los envasados se miden bien; el índice publicado casi no registra los movimientos de verduras (desvío de 0,8 puntos contra 12,4 del INDEC) y se queda corto en carnes y frutas.
  - **Peso por sucursales: no se adopta.** No mejora el semanal (error cuadrático 1,44 contra 1,47; nacional 1,43 contra 1,42) y empeora el mensual (1,67 contra 1,56; nacional 1,56 contra 1,48).
  - **Mayorista: sirve para verduras y no para frutas.** En los últimos 12 meses con dato, el error cuadrático en verduras fue 7,2 puntos con el método publicado, 4,8 con SEPA por especie y 3,6 con el traspaso mayorista estimado fuera de muestra. En frutas, SEPA por kilo es mejor que el mayorista.
  - **Frescos: queda pendiente** hasta que salga el INDEC de diciembre (a pedido de Tadeo). Ese mes separa bien los métodos: con días hasta el 19/12, alimentos GBA da +1,4% con el mensual publicado y −1,1% con frescos por kilo y verduras por especie y mayorista. Si se adopta, el semanal tiene que pasar al mismo criterio: con el método de D-37 los envasados quedan 0,3 puntos por mes abajo del INDEC, y con el filtro de populares, 0,1.
  - **Advertencia.** La combinación de frescos se eligió mirando estos mismos meses, así que en los próximos va a rendir algo menos.

**D-93 (24/12/2026). La historia completa de EcoGo y LCG.** No cambia el índice. Se cargaron en `config/externos.csv` 444 datos con enlace:
  - **EcoGo, desde enero de 2023:** alimentos semanal, cierre del mes (alimentos y nivel general) y última proyección de cada mes. Salen de los informes del RPM de su página y se cruzaron con los tuits de su cuenta: solo difiere la tercera semana de junio de 2026 (0,3% en la página, 0,2% en el tuit; queda la página). El nivel general mensual falta en los meses en que no lo publicaron ni en la página ni en X.
  - **LCG, alimentos:** la serie semanal desde el 22/1/2025 sale de los números impresos en los gráficos de sus informes, publicados en X por Pablo Wende y Juan Pablo Marino; no se midió ninguna barra. Los gráficos de distintas fechas coinciden entre sí, así que LCG no revisa. El promedio de 4 semanas va de noviembre de 2024 a febrero de 2026 completo y después solo donde se publicó.
  - **Semanas de LCG.** El gráfico trae la fecha del miércoles de cierre. Los datos de la segunda y la tercera semana de octubre de 2026 estaban una semana antes (W41 y W42): pasan a W42 y W43.
  - **Lectura automática.** El RPM cambió de formato en octubre: arranca con el nivel general y nombra alimentos en el texto ("alimentos bajó 0,22%", "alimentos (0,68%)"). El lector no lo tomaba y faltaban las semanas 50 y 51. Ahora lo lee y avisa si un informe no trae alimentos. No se toma el supuesto semanal de la proyección.
  - **Tablero.** El detalle de Consultoras va de lo más reciente a lo más viejo. La tabla de errores contra el INDEC sigue desde junio de 2026, para que el error medio no quede dominado por una sola consultora y por los meses de inflación de dos dígitos.

**D-94 (24/12/2026). Comparación mes a mes con EcoGo, LCG y Econviews en el tablero.** No cambia el índice. La pestaña Consultoras abre con alimentos y bebidas no alcohólicas de GBA desde septiembre de 2024: el INDEC, el ipceer, la mediana y el rango de las tres, el error en los mismos meses, el ipceer contra cada una y la diferencia media entre estimaciones (`externos.comparacion`).
  - **Qué es el mes de cada consultora.** Su dato mensual o, si no lo publica (LCG y casi siempre Econviews), el promedio de cuatro semanas que cierra más cerca del fin de mes, a no más de siete días. Sin eso, el mes queda sin dato: no se completa con la proyección. En el mes que el INDEC todavía no publicó va, como provisorio, el último promedio de cuatro semanas.
  - **Qué es el ipceer de cada mes.** Hasta noviembre de 2026, la reconstrucción de D-92 (método mensual vigente con el archivo público de SEPA, `config/ipceer_alimentos_historico.csv`); desde diciembre, lo publicado, y en el mes en curso, la proyección del tablero. Abril, mayo y junio de 2026 no están en el archivo y julio no tiene mes anterior: no se estiman.
  - **Cuentas.** Todo redondeado a un decimal, como publican las consultoras, y solo sobre los meses que tienen todas las comparadas: 14 con Econviews y 22 sin ella. La diferencia de error entre dos se prueba con una permutación exacta de signos.
  - **Resultado a noviembre de 2026.** Error medio: Econviews 0,62; EcoGo 0,97; LCG 1,01; ipceer 1,16 (14 meses). Sin Econviews: EcoGo 0,96; LCG 0,98; ipceer 1,09 (22 meses). Contra EcoGo y LCG la diferencia puede ser azar (valor p de 0,51 y 0,58); contra Econviews, no (0,01). El sesgo del ipceer es chico (−0,2) y la correlación, −0,26.
  - **Historia de Econviews.** Se cargaron 96 datos de sus tuits (semanal y promedio de cuatro semanas, de agosto de 2024 a octubre de 2026) y dos de LCG publicados en la prensa.
  - **Corrige D-75.** El "promedio de 4 semanas" de LCG y Econviews no es el acumulado de cuatro semanas: es el promedio de las últimas cuatro contra el de las cuatro anteriores. Rehecho con sus propias semanas, el error medio de encadenarlas es de 0,76 puntos en LCG (71 semanas) y 0,39 en Econviews (18); con el promedio contra promedio, 0,06 y 0,05. La columna "ipceer" de las filas de cuatro semanas usa ahora esa cuenta y necesita ocho semanas propias (desde la 51 de 2026 en alimentos).

**D-95 (24/12/2026). La carrera de métodos se calcula en GitHub.** No cambia el índice. Corrige D-21 y D-49.
  - **Qué pasaba.** El tablero de GitHub tomaba la carrera del último `datos.json` de la HP15, que no la corre desde el 6/12/2026. La tabla de la pestaña INDEC quedó en ese día y no incorporó el INDEC de noviembre.
  - **Otro problema.** La fila "Publicado" era solo SEPA con el método vigente, sin tiendas en línea, tarifas, alquileres ni modelos. Coincidía con lo publicado en alimentos, no en el nivel general.
  - **Qué cambia.** `ipceer github` corre la carrera en cada cálculo completo, después del índice y en un proceso aparte. De la PC sale solo la prueba 2017-2018, que necesita los paneles de esos años. El registro de estimaciones (`pronosticos.csv`) se guarda en el release. Si la carrera falla, el tablero sale igual con la última de la PC y se abre un issue.
  - **Filas.** "Publicado" es ahora el nivel general mensual del tablero, desde diciembre de 2026. La que se llamaba así pasa a "Solo SEPA, con el método vigente". Los dos ajustes experimentales (D-22) parten de esa.
  - **Registro.** Arranca de `config/pronosticos_inicial.csv`, que junta las estimaciones de la HP15, la corrida de la ThinkPad del 13/12 y los valores publicados cada día (`vintages.csv`) hasta el 24/12. Los días en que no corrió la carrera quedan sin dato en los demás métodos: no se rehacen.

**D-96 (24/12/2026). Aportes con los pesos del índice.** Autorizado por Tadeo. No cambia ninguna variación publicada: cambia cómo se reparte entre rubros. Corrige D-85 y D-87.
  - **Qué pasaba.** El índice ya usaba los pesos actualizados por precios (con el INDEC), pero la tabla de factores repartía con los pesos de 2016 por el nivel propio. Exageraba ropa y bebidas, achicaba restaurantes y salud, y la diferencia salía como "Rubros con dato mensual o modelo".
  - **Qué cambia.** `indice.calcular` devuelve el peso y el aporte de cada clase, por región y país, y la tabla usa esos. La suma es la variación del nivel general.
  - **Control.** Aplicando las dos fórmulas a los índices del INDEC de GBA (12 divisiones, diciembre de 2024 a noviembre de 2026), el error cuadrático baja de 0,028 a 0,003 puntos y el error relativo medio, de 11,5% a 1,0%.

**D-97 (24/12/2026). Revisión de regulados.** Pedido de Tadeo. Cambia el índice desde diciembre de 2026: el mensual parcial baja de 1,78% a 1,60% en GBA y de 1,41% a 1,27% en el país; la semana 49, de 1,198% a 1,132% y de 0,931% a 0,895% (calculado con los mismos datos). Alimentos no cambia.
  - **Transporte público (07.3).** Se medía con el colectivo de la Ciudad y el subte, y en diciembre solo con el subte: la resolución de los colectivos porteños se había leído pero se descartó porque el anexo no nombra el mes. Se suman los colectivos provinciales y nacionales y los trenes. Promedio simple de las tres jurisdicciones de colectivos (no hay un peso publicado que se pueda usar) y de subte y tren, con los pesos del INDEC para cada grupo (3,32 y 0,40). Contra el 07.3 de GBA, enero a noviembre de 2026: error medio de 1,77 a 1,26, error cuadrático de 2,20 a 1,64, correlación de 0,19 a 0,71. En esa prueba los trenes van sin aumento y la Provincia, con su regla de actualización (IPC más 2 puntos). En noviembre solo, el error sube (2,6% contra 4,4% del INDEC).
  - **Prepagas (06.4).** Se usa el aumento que declara cada empresa a la Superintendencia, no la variación del precio de los planes. Contra el INDEC, agosto de 2025 a noviembre de 2026: error medio de 0,44 a 0,18 y sesgo de 0,29 a 0,04.
  - **Agua (04.4) y combustibles (07.2.2).** Diciembre no tenía dato y quedaba con el promedio del resto. Agua: +1,55% informado por AySA. Combustibles: precio de la nafta súper de YPF en la Ciudad, solo hasta que Energía publique el mes, que lo reemplaza.
  - **Categorías.** El transporte público entra con el código del grupo (07.3) y caía en el núcleo. Pasa a regulados.
  - **Luz y gas (04.5): sin cambios, y es lo que peor se predice.** Entre abril y noviembre de 2026 el error cuadrático contra el INDEC es de 3,0 puntos. Se armaron facturas con y sin subsidio con los cuadros de Edenor, Edesur y Metrogas: la mejor de 12 combinaciones da 2,6, y usar el nivel general, 2,4. No alcanza para cambiar.
  - **Tabaco (02.2): pendiente.** Massalin subió 7,1% el 12/12; falta confirmar la lista de BAT. En el mensual sigue sin dato propio.
  - **Fuera de GBA.** Luz, gas, agua y transporte público siguen sin fuente propia.
  - **Avisos.** La corrida de GitHub abre un issue desde el día 5 si falta la tarifa del mes de algún concepto.

**D-98 (25/12/2026). Frescos por componente: en revisión.** No cambia el índice. Decisión de Tadeo: esperar al INDEC de diciembre, que sale el 14/1/2027. Completa D-92. Alimentos GBA, 23 meses. Las piezas se eligieron con septiembre de 2024 a agosto de 2025, por el error de cada una contra su propia clase del INDEC, y se probaron con septiembre de 2025 a noviembre de 2026.

| | Error medio | Sesgo | RMSE | MAPE | MAPE sin nov-26 | Signo | RMSE 1ª mitad | RMSE 2ª mitad |
|---|---|---|---|---|---|---|---|---|
| Vigente | 1,10 | −0,11 | 1,56 | 90% | 67% | 16/23 | 1,83 | 1,21 |
| Carnes por kilo | 1,01 | −0,04 | 1,40 | 92% | 67% | 14/23 | 1,59 | 1,16 |
| **Frescos SEPA** | 0,85 | −0,15 | 1,15 | 62% | 50% | 17/23 | 1,23 | 1,05 |
| Frescos | 0,86 | −0,11 | 1,13 | 56% | 52% | 18/23 | 1,27 | 0,95 |
| Mediana de EcoGo, LCG y Econviews | 0,72 | 0,13 | 1,04 | 57% | 36% | 19/23 | 1,19 | 0,84 |

  - **Método de Frescos SEPA (la candidata).** Los envasados no cambian.
    - *Carnes (01.1.2) y frutas (01.1.6):* en papa, hortalizas, fruta, carne vacuna, pollo y cerdo entran solo los artículos vendidos por kilo con código interno de la cadena. A esos artículos no se les pide estar en tres cadenas, porque el código es propio de cada una.
    - *Verduras (01.1.7):* papa, tomate redondo, cebolla, zapallo anco, lechuga y batata. Para cada especie, media geométrica de los relativos por cadena, con precio con promoción, y después el promedio simple de las cadenas. Las especies se ponderan por su gasto: kilos por habitante por el precio promedio del INDEC del mes anterior. Si las especies con dato no llegan al 70% del gasto, el mes queda sin dato.
    - No usa coeficientes estimados.
  - **Frescos** es lo mismo, con el promedio de SEPA y el traspaso mayorista en verduras. No se propone: con el traspaso estimado solo con meses anteriores, el RMSE pasa de 1,08 a 1,13, y en la primera mitad hay 5 meses para evaluarlo.
  - **Carnes por kilo** sola no se propone: mejora poco y empeora el signo.
  - **Advertencias.** La mejora no es concluyente (valor p de 0,10 en Frescos SEPA y 0,06 en Frescos). En la segunda mitad, sin enero de 2026, Frescos SEPA pierde contra el vigente. En octubre de 2026 dio 4,3% contra 1,9% del INDEC.
  - **Diciembre, con SEPA hasta el 23/12:** vigente 1,46%; Frescos SEPA −1,33%. Si el INDEC da más de 0,1%, acierta mejor el vigente; si da menos, Frescos SEPA. El umbral es el punto medio y se recalcula con el mes cerrado. Un mes solo no decide: se vuelven a mirar los 24.
  - **Límites.** El panel histórico es solo de GBA, así que no se sabe cuánto mejora el país. El semanal no está listo: con Frescos SEPA la proyección da −1,87%, más abajo que su propio mensual.
  - Programas `frescos_componentes.py` y `frescos_informe.py`, y los 23 meses en `frescos_mes_a_mes.csv`, en `docs/diagnosticos/2026-12/`.

**D-99 (25/12/2026). Autos, alquileres, tiendas y variante "todo" con el INDEC de noviembre.** No cambia el índice. Es la prueba pendiente de D-45, D-53 y D-56, con recordatorio para el 11/12/2026 que venció sin resultado.
  - **Autos (07.1.1): no se puede probar con noviembre.** La primera guía de la CCA es la de noviembre, así que la primera variación es la de diciembre: −2,2%, solo usados. Ya entra al índice de diciembre por D-60, sin prueba contra el INDEC, y resta 0,08 puntos al mensual de GBA. El INDEC dio 0,1% en 07.1 en noviembre. Se prueba el 14/1/2027.
  - **Alquiler (04.1.1, GBA): queda el ICL de 6 meses con uno de rezago (D-64).**

| Contra el 04.1.1 del INDEC | Error medio, 23 meses | RMSE, 23 meses | Error medio, últimos 12 | RMSE, últimos 12 | Noviembre (INDEC 1,91) |
|---|---|---|---|---|---|
| ICL 6 meses, rezago 1 (vigente) | 0,89 | 1,26 | 0,70 | 0,84 | 2,62 |
| ICL del mes anterior | 1,14 | 1,73 | 0,49 | 0,67 | 1,96 |
| ICL del mes | 1,29 | 1,73 | 0,65 | 0,75 | 1,78 |
| Repetir el dato anterior del INDEC | 1,01 | 1,40 | 0,60 | 0,74 | 2,43 |

El vigente gana en el período largo y pierde en el reciente, así que no alcanza para cambiarlo. Se vuelve a medir todos los meses.
  - **Zonaprop: no se adopta.** En los 5 meses con dato (junio a octubre de 2026) el error medio es de 1,45 puntos con la Ciudad y 1,56 con las zonas que tienen dato, contra 0,79 del vigente. Siempre queda abajo: mide avisos nuevos y no contratos en curso.
  - **Ropa (03) y medicamentos (06.1): sin variación mensual de noviembre.** El relevamiento empezó el 11/11. La primera es la de diciembre.
  - **Variante "todo", nivel general del país en noviembre:** 0,97%, contra 0,98% de "completo", 1,52% del INDEC y 1,7% de EcoGo. No mejora.
  - **Seguimiento.** Todo lo que espera un dato, con su criterio y su fecha, está en `docs/EN_REVISION.md`. Programa: `docs/diagnosticos/2026-12/alquileres_vs_indec.py`.

## 9. Limitaciones

- Solo grandes cadenas; sin comercios tradicionales (sección 4.2, hallazgo 4).
- Pesos de variedades propios (D-12); pesos de clases de la ENGHo 2004/05 (igual que el INDEC).
- Sin ajuste por reduflación: un cambio de presentación es un producto nuevo.
- Estacionalidad dentro del mes: una semana sola mensualizada engaña; el indicador principal es el
  promedio de 4 semanas.
- Clasificación por reglas, con errores conocidos en frescos (D-07).
- El método se eligió con la prueba de 2017-2018. Contra los 23 meses de 2024 a 2026 (D-92) los envasados se
  miden bien y los frescos no: el índice de alimentos casi no acompaña los movimientos mensuales del INDEC.

- **D-100 (30/12/2026). Respaldo de SEPA cada hora.** El portal de SEPA le da 403 a GitHub casi siempre, pero no siempre: el 28/12 respondió y el respaldo bajó 5 días seguidos con las dos PC apagadas. Para aprovechar esas ventanas, `respaldo_sepa.yml` suma un intento cada hora (minuto 41) a los tres horarios fijos. Cuando el portal responde, baja todos los días que falten de los 7 que guarda. Los intentos de cada hora no comentan en el issue de aviso, para no llenarlo: solo lo hacen los horarios fijos y las corridas manuales. No se usan intermediarios para saltear el bloqueo del portal. La garantía sigue siendo que una PC en Argentina se prenda dentro de los 7 días.
