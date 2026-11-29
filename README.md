# Pan de jamón

Registro local de compras, almacén por lotes FIFO/FEFO, mediciones por pan y remesa, costes reales, ventas y planificación de compras.

**Abrir en Mac:** doble clic en `Abrir almacén.command` y visita http://127.0.0.1:8765. Requiere Python 3.9 o posterior, sin paquetes adicionales. Mantén abierta la ventana de Terminal.

```sh
python3 almacen/server.py
```

[Instrucciones, datos iniciales, decisiones y pruebas](almacen/README.md).

Se conservan los documentos originales y la foto. Las 12 líneas de compra (36,72 €) y las observaciones de la elaboración de ocho panes se cargan una sola vez al iniciar. Cinco panes tienen venta registrada y el precio pendiente. Los gramos desconocidos y las cantidades de los sobrantes quedan pendientes; la foto no se usa para inventarlos.

`datos/` guarda la base SQLite, comprobantes y clave móvil **solo en el ordenador**. Están excluidos de Git. El repositorio permite reconstruir los datos iniciales documentados, pero las nuevas mediciones y ventas necesitan sus propias copias mediante «Copias y acceso».

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s almacen/tests -v
```

Los ejemplos de pruebas utilizan bases temporales independientes del almacén real.
