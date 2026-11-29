#!/bin/zsh
cd -- "${0:A:h}" || exit 1
export PYTHONDONTWRITEBYTECODE=1
print 'Abre http://127.0.0.1:8765 en el navegador. Mantén esta ventana abierta.'
/usr/bin/python3 almacen/server.py
