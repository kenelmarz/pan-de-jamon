# Implementación del almacén y control de costes — Pan de jamón

## 1. Instrucciones para Codex

Integra un módulo de almacén de materias primas en el proyecto existente de pan de jamón. Antes de modificar archivos, inspecciona la estructura, tecnología, datos y convenciones del proyecto. Reutiliza lo existente; no crees otro proyecto ni sobrescribas la receta o registros previos. Si no existe persistencia, implementa una solución local persistente compatible con el proyecto (preferiblemente SQLite si se trata de una aplicación local). No inventes pesos, unidades por paquete, caducidades ni consumos. Conserva los datos originales y permite corregirlos mediante movimientos auditables. No borres datos existentes.

## 2. Objetivo

Gestionar compras, existencias por lote, consumos reales por pan y por remesa, mermas, costes y futuras necesidades de compra. El objetivo es optimizar las compras y conocer el coste unitario real de producción, no repartir automáticamente todo el ticket entre los panes.

## 3. Datos iniciales: compras del 26/11/2026

Proveedor: Mercadona, El Ortigal, San Cristóbal de La Laguna. Moneda: EUR. Dos tickets independientes. Identificadores internos propuestos: C001 y C002. Los precios son importes pagados, con impuestos incluidos.

| Ingrediente | Compra | Envases/unidades comprados | Precio por envase (€) | Importe (€) |
|---|---|---:|---:|---:|
| Huevos grandes L | C001 | 1 caja de 12 | 3,40 | 3,40 |
| Jamón cocido P2 | C001 | 2 | 3,35 | 6,70 |
| Queso gouda en lonchas | C001 | 2 | 1,75 | 3,50 |
| Beicon en lonchas | C001 | 4 | 2,10 | 8,40 |
| Azúcar blanco | C001 | 1 | 1,15 | 1,15 |
| Aceitunas sin hueso | C001 | 2 | 2,00 | 4,00 |
| Leche entera | C001 | 1 | 2,07 | 2,07 |
| Alcaparras | C001 | 1 | 1,35 | 1,35 |
| Harina de fuerza | C001 | 2 | 0,90 | 1,80 |
| Mantequilla | C002 | 1 | 2,20 | 2,20 |
| Pasas sultanas | C002 | 1 | 1,65 | 1,65 |
| Levadura fresca | C002 | 1 | 0,50 | 0,50 |

- C001: 32,37 €; ticket 3855-016-998634 (11:46).
- C002: ticket 3855-016-998633 (11:44), total familiar 113,62 €; solo 4,35 € corresponden a los tres ingredientes seleccionados.
- Total de compras asignadas al proyecto: **36,72 €**.
- Excluir el jamón extrafino del segundo ticket y demás artículos familiares, salvo confirmación posterior.
- La sal no aparece en los tickets. Crear ingrediente con stock y coste pendientes; no asignarle coste cero por defecto.
- Los pesos y las lonchas por envase están pendientes de medición, excepto la caja de 12 huevos. El término P2 se conserva como descripción del ticket, sin deducir cuántos paquetes interiores contiene.
- No asumir que todas las compras siguen intactas o se destinarán íntegramente a producción: confirmar existencias y registrar usos ajenos al proyecto.

## 4. Receta y producción prevista

La receta personal NO lleva jamón serrano. Una remesa de masa produce 4 panes; hoy se harán 2 remesas, 8 panes previstos. Crear producción P001 del 26/11/2026, con remesas R001 y R002 y panes numerados P001-01 a P001-08. Los rendimientos y consumos son previsiones hasta que se confirmen.

| Ingrediente | Una remesa (4 panes) | Dos remesas (8 panes) | Unidad |
|---|---:|---:|---|
| Leche (masa) | 250 | 500 | g |
| Mantequilla (incluye pincelado interior) | 100 | 200 | g |
| Azúcar | 50 | 100 | g |
| Levadura fresca | 25 | 50 | g |
| Harina de fuerza | 500 | 1000 | g |
| Sal | 1 | 2 | cucharadita |
| Huevos para pintar | 1 | 2 | ud. |
| Leche para pintar | pendiente | pendiente | g |

### Relleno provisional por pan

| Ingrediente | Por pan | 4 panes | 8 panes | Unidad |
|---|---:|---:|---:|---|
| Queso cuadrado de sándwich (gouda comprado) | 3 | 12 | 24 | lonchas |
| Jamón cocido | 4 | 16 | 32 | lonchas |
| Beicon ahumado | 6 | 24 | 48 | lonchas |
| Aceitunas | 37,5 | 150 | 300 | g escurridos |
| Alcaparras | 11,25 | 45 | 90 | g escurridos |
| Pasas | 18,75 | 75 | 150 | g |

El queso (3 lonchas por pan) es la pauta explícita. Las demás cifras son referencias provisionales de conversaciones anteriores, no mediciones. No convertirlas en consumos efectivos ni sustituir la receta existente sin confirmación. Registrar variantes de receta con fecha, versión y rendimiento; conservar la original. No multiplicar nuevamente estas cantidades por un factor de relleno.

## 5. Flujo de medición de hoy (prioridad principal)

Crear una pantalla o formulario rápido, usable desde el móvil, para:

1. Registrar cada envase: peso neto, peso escurrido si procede, unidades/lonchas reales, tara si se pesa con recipiente, lote del fabricante, fecha de caducidad/consumo preferente y fecha de apertura. Permitir dividir una compra en varios lotes si tienen distinta caducidad.
2. Pesar la masa total de cada remesa y cada porción de masa antes del relleno. Registrar sobrantes y pérdidas de masa por separado. Evitar contabilizar dos veces los ingredientes de masa y la porción de masa como salidas de almacén.
3. Para cada uno de los 8 panes, introducir gramos reales de jamón cocido, queso, beicon, aceitunas, alcaparras y pasas. Para los tres primeros permitir también contar lonchas; guardar ambas medidas cuando existan. Permitir confirmar cero si no se usa un ingrediente, y distinguirlo de pendiente.
4. Registrar peso del pan antes y después del horneado (opcional), peso de sobrantes, incidencias y unidades aptas/no aptas.
5. Registrar huevo y leche de pintado realmente consumidos, y cualquier merma. Los consumos compartidos se asignan a los panes de la remesa proporcionalmente a su peso de masa cuando esté medido; si no, a partes iguales, indicando el método.
6. Guardar borradores y recuperar una medición interrumpida. Permitir copiar las medidas de un pan anterior como sugerencia, pero exigir confirmación para convertirlas en consumo real.
7. Al cerrar la producción, mostrar diferencias entre previsión y realidad, saldo físico, coste y medias por pan. No cerrar automáticamente si faltan mediciones necesarias; permitir cierre parcial claramente identificado.

## 6. Modelo de datos mínimo

| Entidad | Campos principales |
|---|---|
| Ingrediente | ID, nombre, variante, unidad base (g o ud.), unidad auxiliar, activo, stock mínimo configurable |
| Compra | ID, fecha, proveedor, ticket, total ticket, importe asignado, notas, adjunto opcional |
| Línea de compra | compra, ingrediente, número de envases, precio unitario, importe, presentación |
| Lote de stock | ID, línea de compra, fecha/hora entrada, lote fabricante, caducidad, apertura, cantidad inicial en unidad base, coste total, cantidad disponible |
| Movimiento | ID, fecha/hora, ingrediente, lote, tipo, cantidad, coste asignado, referencia a producción/pan, motivo, estado |
| Receta y versión | ID, versión, fecha, rendimiento, ingredientes y cantidades previstas |
| Producción/remesa | ID, fecha, versión receta, estado, panes previstos y reales, pesos, notas |
| Pan individual | ID, remesa, pesos, estado, observaciones |
| Medición | pan/remesa, ingrediente, cantidad real, unidad, lonchas opcionales, fecha, confirmación |
| Coste externo | producción, categoría, cantidad, tarifa, importe, método de reparto, evidencia |

Usar cantidades decimales y dinero con precisión decimal o céntimos; no usar coma flotante binaria para contabilidad. Guardar costes unitarios con precisión suficiente y redondear a céntimos en presentación, conciliando posibles diferencias de redondeo. La unidad base debe ser coherente entre entradas y salidas; no convertir lonchas a gramos sin medición o equivalencia documentada del lote. Para aceitunas y alcaparras utilizar peso escurrido utilizable cuando corresponda.

## 7. Reglas de inventario y FIFO/FEFO

- Cada entrada genera lotes trazables. El stock se deriva de movimientos confirmados (entrada, consumo, merma, devolución, ajuste, uso doméstico).
- FIFO financiero: consumir primero los lotes más antiguos disponibles, por fecha/hora e ID como desempate.
- FEFO físico: recomendar primero el lote con caducidad más próxima. Si se consume físicamente otro lote por FEFO, registrar ese lote real y su coste real; no falsear la trazabilidad. Mostrar la desviación respecto a FIFO si interesa un informe contable separado.
- No recomendar lotes caducados. Permitir registrar retirada o merma, con motivo. Alertar si falta caducidad en perecederos.
- Si un consumo supera el saldo del lote, repartirlo entre lotes elegibles y registrar cada salida. Impedir saldos negativos salvo corrección explícita mediante entrada/ajuste auditado.
- Un lote con peso inicial desconocido puede registrarse como compra pendiente de completar, pero no puede valorarse por gramo ni consumirse automáticamente hasta completar la equivalencia.
- Confirmar movimientos de forma transaccional e idempotente para evitar duplicados. Corregir consumos confirmados mediante reversión y nuevo movimiento, conservando el historial.
- Coste unitario lote = importe de adquisición asignado / cantidad inicial utilizable. Coste de salida = cantidad consumida × coste unitario del lote. Valor de stock = suma del valor pendiente de los lotes. Registrar mermas con su coste.
- Conciliar compras, existencias, consumos de producción, mermas y otros usos; no imputar sobrantes al coste del pan.

## 8. Pantallas y experiencia de uso

- **Resumen:** valor de inventario conocido, productos pendientes de medir, alertas de caducidad, próximas compras, coste por pan confirmado y provisional claramente separados.
- **Almacén:** ingrediente, lotes, entradas, consumos, saldo, unidad, precio por g/ud., valor restante, caducidad y acción de ajuste. Buscar y filtrar.
- **Compras:** registrar tickets y envases, adjuntar comprobantes si el proyecto lo permite, historial de precios por proveedor y formato.
- **Producción:** crear remesas, checklist de mediciones por pan, registrar consumos y visualizar diferencias respecto a receta.
- **Historial:** movimientos con fecha, referencia, lote y coste; filtros y exportación CSV.
- **Planificación de compras:** indicar número de panes/remesas, calcular necesidades, restar stock utilizable, sugerir envases completos y mostrar coste estimado y sobrante previsto. Si no se conoce el formato del envase, dejar la sugerencia pendiente. Permitir configurar stock de seguridad y comparar precio por unidad base, no solo precio por paquete. No efectuar compras automáticamente.

## 9. Coste y optimización

Separar desembolso de compra (36,72 € iniciales) del coste de consumo efectivo. Registrar electricidad (kWh y tarifa), combustible/transporte (importe o km y tarifa), mano de obra (horas y tarifa), embalaje y otros costes. No asumir tarifas ni imputar todo el trayecto familiar al proyecto. Permitir indicar la proporción imputable.

- Coste de ingredientes por pan = consumos directos + parte asignada de consumos compartidos.
- Coste de producción = ingredientes consumidos + mermas de producción imputables + costes externos, sin duplicidades.
- Coste medio por pan apto = coste total de producción / número de panes aptos, si se conoce y es mayor que cero.
- Mostrar coste por ingrediente, por remesa y por pan; medias, mínimo y máximo de cantidades reales; evolución de precios y coste por versión de receta.
- La planificación debe usar receta confirmada o media de mediciones reales de producciones comparables, seleccionable por el usuario. No actualizar automáticamente la receta con una sola medición.
- Mostrar indicadores de datos incompletos; no presentar costes parciales como definitivos.

## 10. Criterios de aceptación

- Cargar las 12 líneas de ingredientes de los dos tickets una única vez y conciliar 32,37 + 4,35 = 36,72 €.
- Crear las dos remesas y ocho panes previstos sin descontar stock hasta confirmar consumos.
- Permitir medir cada pan individualmente en gramos y lonchas cuando proceda.
- Excluir jamón serrano de la receta personal y de sugerencias de compra.
- Verificar FIFO con dos lotes del mismo ingrediente con distinto precio, y FEFO cuando el lote más reciente caduca antes.
- Probar consumo repartido entre lotes, falta de stock, pesos desconocidos, corrección de medición, merma y doble envío.
- Ejemplo de prueba independiente de los tickets: lote A 100 g por 2 €, lote B 200 g por 6 €. Consumo FIFO de 150 g: coste 3,50 €, saldo 150 g del lote B valorado en 4,50 €. No insertar este ejemplo como inventario real.
- Comprobar persistencia tras cerrar y reabrir la aplicación, exportación y conciliación de existencias y costes.
- Entregar resumen de cambios, archivos afectados, instrucciones de uso, migraciones y pruebas ejecutadas. Documentar decisiones técnicas y limitaciones. Priorizar una versión funcional de captura de mediciones hoy antes de informes avanzados.
