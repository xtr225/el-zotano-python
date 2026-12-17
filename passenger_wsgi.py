"""Entrada de produccion para Plesk/Passenger con Python estandar."""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

# Los nuevos datos privados pertenecen solo al usuario del proceso.
os.umask(0o077)
os.environ.setdefault('EZ_DATOS_PRIVADOS', str(RAIZ.parent / f'.{RAIZ.name}-datos'))

from wsgi import application
