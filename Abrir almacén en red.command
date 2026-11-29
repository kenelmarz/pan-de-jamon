#!/bin/zsh
cd -- "${0:A:h}" || exit 1
export PYTHONDONTWRITEBYTECODE=1
print 'Acceso local: http://127.0.0.1:8765. Mantén esta ventana abierta.'
print 'Móvil: misma wifi, dirección IP del Mac y puerto 8765; clave en Copias y acceso.'
print 'Si ya hay un servidor local abierto, ciérralo con Control-C antes de abrir este.'
/usr/bin/python3 almacen/server.py --lan
