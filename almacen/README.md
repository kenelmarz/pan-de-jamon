# Almacén y producción de pan de jamón

Aplicación local integrada en la carpeta existente. Python 3.9 o posterior, biblioteca estándar y SQLite; no requiere instalar paquetes ni conexión a Internet. Los tres Word y la foto original se conservan y pueden abrirse desde «Recetas y evidencia».

## Abrir

1. Haz doble clic en `../Abrir almacén.command`.
2. Abre http://127.0.0.1:8765 en el navegador. Mantén abierta la ventana de Terminal. Para detener el servidor, Control-C.
3. Si ya está funcionando, usa esa dirección. No hace falta iniciar una segunda instancia.

Alternativa desde la carpeta `pan de jamon`:

```sh
/usr/bin/python3 almacen/server.py
```

La persistencia real está en `../datos/almacen.sqlite3`. Se crea e importa una sola vez. Reiniciar no vuelve a insertar compras, ventas ni observaciones. No abras `index.html` directamente: los formularios necesitan el servidor.

Para el móvil, detén el servidor local y abre `../Abrir almacén en red.command`. En la misma wifi visita `http://IP-DEL-MAC:8765`; la clave está en «Copias y acceso» del ordenador. El Mac debe permanecer encendido. Este modo solo está pensado para una red doméstica de confianza, sin publicar puertos en Internet. La clave no se envía en la URL. La interfaz incluye una alternativa de generación de identificadores para navegadores móviles sobre HTTP local.

## Registro incorporado y procedencia

- Compras C001 y C002 del 26/11/2026: 12 líneas, 19 envases, 32,37 + 4,35 = **36,72 €**. El total familiar de C002 se conserva como referencia y no se imputa a los panes. No se incluye el jamón extrafino familiar.
- No hay sal comprada documentada: su stock y coste quedan pendientes. Puede registrarse una compra o existencia documentada cuando se conozca su coste; no se asigna precio cero.
- Se conserva la receta personal v1, junto a una referencia histórica de los Word. No se incorpora jamón serrano a la receta personal.
- La observación posterior del usuario genera v2: **2,5 lonchas de queso por pan**, **5–6 de beicon como intervalo**, sin convertirlo en 5,5 ni en gramos. Los demás rellenos siguen siendo previsiones.
- Producción P001, R001/R002, P001-01 a P001-08: **8 panes elaborados el 28/11/2026**, 4 en cada remesa. La fecha prevista 26/11 del requisito se conserva en la auditoría; se aplica la fecha de «acabo de terminar» del mensaje posterior.
- Ventas agrupadas: **3 de R001 y 2 de R002**. Precios pendientes. Se pueden completar mediante «Precio de venta», sin repetir las ventas.
- Los dos envases de jamón cocido comprados se declararon agotados para los ocho panes: **6,70 € de consumo documentado agregado**. Los gramos, equivalencias y distribución individual no se inventan.
- Quedan aceitunas de los dos botes, y muchas pasas y alcaparras. Son observaciones cualitativas: hay que pesar los sobrantes para determinar cantidades disponibles.
- Un pan infantil solo llevaba jamón, queso y beicon. Como no se indicó cuál, queda sin identificar. Al identificarlo en Producción se confirman ceros de aceitunas, pasas y alcaparras para ese pan. Si ya tiene consumos positivos, hay que corregirlos con motivo primero.
- La foto original muestra el relleno sobre masa. Sirve como referencia visual, no como báscula ni prueba del peso de los sobrantes.
- No se añaden bebidas ni alcohol.

## Completar lo que ya se elaboró

1. **Almacén → Medir envase:** registra contenido inicial y saldo actual, lote, fechas y unidades reales. Introduce el contenido utilizable sin tara. Para aceitunas y alcaparras, gramos escurridos. No se transforma leche en litros a gramos sin medición.
2. Si ya se consumió en P001, selecciona **Consumido en esta producción** al explicar la diferencia. Así se registra una salida física retrospectiva y su coste, pendiente de atribuir a panes. Las mediciones posteriores se atribuyen primero a ese consumo: **no descuentan dos veces el mismo contenido**.
3. Si corresponde a casa, merma fuera del proyecto o diferencia sin aclarar, clasifícalo expresamente. No asumas que todo lo que falta fue producción.
4. **Producción → Masa y pintado reales:** introduce ingredientes compartidos por remesa. **Masa y rendimiento** registra masa total, porciones, sobrantes y pérdidas; estos pesos no vuelven a descontar ingredientes.
5. Abre cada pan y registra gramos reales y lonchas si existen. Las lonchas solo se convierten si eliges un lote con equivalencia medida. Las lonchas sin gramos/equivalencia siguen en borrador y no bloquean confirmar otros ingredientes con gramos.
6. Guarda borradores. Se recuperan en el navegador; «Guardar borrador» los persiste en SQLite para otro dispositivo. Copiar desde otro pan solo propone valores, nunca confirma ni descuenta automáticamente.
7. Confirma cero solo cuando sepas que no se usó ese ingrediente. Vacío significa pendiente. No reconstruyas pesos que ya no se pueden recuperar: puedes mantener abierta la producción o cerrarla parcialmente.
8. Registra aptitud, gastos externos y proporción imputable. «No corresponde» es una declaración explícita; una tarifa vacía no se trata como gasto cero definitivo.

La compra de 36,72 € no es el coste de los panes. Inicialmente se conocen 6,70 € de jamón utilizado, mientras el resto del coste queda incompleto. El reparto igual de ese importe por pan es documental/provisional, no una medición individual. El ajuste de céntimos se muestra y se aplica al último pan para cuadrar el total.

## Inventario y cálculo

- Cantidades en texto decimal y dinero en céntimos/`Decimal`. No se emplea coma flotante para la contabilidad; JavaScript solo formatea los importes recibidos.
- Saldo físico y valor derivados de movimientos. Los envases sin contenido confirmado no se consumen automáticamente ni tienen €/g calculado.
- FIFO por fecha/hora de entrada e ID; FEFO por fecha más cercana, registrando el lote y coste físicos reales. Caducados excluidos del consumo normal; su retirada con motivo sí está permitida.
- Salidas repartidas entre lotes cuando es necesario. Falta de stock revierte la transacción completa. Confirmaciones idempotentes; una corrección conserva la medición anterior en la auditoría, revierte las salidas/atribuciones y registra las nuevas.
- Consumo documental de envases y mediciones por gramos se concilian para evitar duplicidades. Un envase consumido retrospectivamente no se puede revertir mientras tenga atribuciones activas a mediciones.
- Masa y pintado compartidos: reparto por peso de porción cuando todos los pesos existen, o reparto igual expresamente provisional. Con balance de masa completo, el sobrante reservado se excluye del coste de los panes y la pérdida se valora aparte.
- Mermas de almacén y usos domésticos quedan separados de costes de producción. Una merma puede asociarse a una producción; se reparte entre sus panes por el mismo criterio compartido.
- Costes externos: electricidad, transporte, mano de obra, embalaje, otros. Importe directo o cantidad × tarifa, y proporción expresamente introducida.
- El cierre completo exige mediciones, balance de masa, rendimiento, aptitud, identificación del pan infantil cuando corresponda y gastos completos. El cierre parcial conserva las carencias. Reabrir exige motivo.

## Futuras compras

«Próxima compra» permite elegir versión y número de panes, restar stock utilizable, incluir seguridad configurada y comparar formatos por g/ud. La v2 está parcialmente definida: su vista previa aparece provisional. Para consolidar una pauta, crea una versión confirmada desde «Recetas y evidencia». Cantidades o equivalencias desconocidas permanecen pendientes, incluso en una versión confirmada.

La alternativa «Media de producciones completas» solo utiliza producciones cerradas completas de la misma versión, identificadas en el informe. Una sola observación no cambia automáticamente la receta. Los envases se sugieren completos, con coste y sobrante esperado, solo si hay formato medido. Puedes añadir precios observados manualmente. Son referencias históricas con fecha; no son precios actuales verificados ni se realizan compras automáticas.

## Archivos, migraciones y copias

- `domain.py`: reglas, persistencia, importación, cálculos y auditoría.
- `server.py`: servidor HTTP local, API, documentos originales y exportación.
- `static/`: interfaz responsive sin dependencias externas.
- `migrations/001.sql`: esquema base, compras, lotes, movimientos, mediciones y costes.
- `migrations/002.sql` y `migrate_facts`: observaciones posteriores, ventas, rendimientos y consumos documentales. Las columnas se incorporan comprobando si ya existen.
- `migrations/003.sql`: atribuciones de mediciones a envases consumidos retrospectivamente. Se conserva el movimiento físico original.
- `REQUISITOS.md`: copia del archivo proporcionado; la información posterior del usuario prevalece sobre las previsiones iniciales.
- `tests/`: pruebas con SQLite temporales; sus lotes y cantidades nunca se introducen en la base real.

«Copias y acceso» exporta una copia SQLite consistente aunque el servidor siga abierto, JSON completo y CSV de movimientos. Para una copia completa guarda también los Word, foto y `datos/comprobantes`. La clave móvil está en `datos/clave_movil.txt`; no se muestra en logs ni exportaciones.

Para restaurar: detén el servidor, conserva una copia de la carpeta `datos` actual y usa la copia descargada como `datos/almacen.sqlite3` en una carpeta de datos nueva. No mezcles archivos `-wal`/`-shm` de la base anterior con la restaurada. Copia también los comprobantes y originales, y vuelve a iniciar. No hay importador de JSON ni sincronización en la nube.

## Verificación

```sh
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s almacen/tests -v
node --check almacen/static/app.js
```

25 pruebas automatizadas: importación única y conciliación; observaciones y cinco ventas; FIFO 100 g/2 € + 200 g/6 €, salida 150 g/3,50 €, saldo 150 g/4,50 €; FEFO con coste físico; reparto multilot; insuficiencia y rollback; caducados; desconocido frente a cero; equivalencias; correcciones auditadas; mermas/casa; idempotencia; envases agotados sin doble salida ni doble coste; cierre completo/parcial/reapertura; masa sobrante; planificación y seguridad; persistencia, CSV/JSON, respaldo SQLite íntegro y protección HTTP de origen/rutas.

Revisión visual y de formularios en navegador con base aislada en `/tmp`, incluida recuperación de borrador tras recarga. Los precios de venta, caducidades, pesos y sobrantes pendientes siguen sin rellenarse. Las medias y compras se harán más precisas a medida que se incorporen mediciones recuperables y futuras elaboraciones.
