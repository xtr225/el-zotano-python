"""Comprueba la configuración antes de iniciar el servicio Linux."""
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def comprobar(entorno):
    url = entorno.get('EZ_URL_PUBLICA','')
    try:
        p = urlsplit(url)
        if p.port is not None and not 1 <= p.port <= 65535:
            raise ValueError
    except ValueError:
        raise ValueError('EZ_URL_PUBLICA no es válida.') from None
    if (p.scheme != 'https' or not p.hostname or p.username or p.password
            or p.path or p.query or p.fragment
            or p.hostname.endswith(('.example','.invalid'))):
        raise ValueError('Configura el origen HTTPS real, sin rutas ni dominio de ejemplo.')
    if entorno.get('EZ_INDEXAR','0') not in {'0','1'}:
        raise ValueError('EZ_INDEXAR debe ser 0 o 1.')
    privado = Path(entorno.get('EZ_DATOS_PRIVADOS',''))
    if not privado.is_absolute() or not privado.is_dir():
        raise ValueError('EZ_DATOS_PRIVADOS debe ser un directorio persistente absoluto existente.')
    proyecto = Path(__file__).resolve().parents[1]
    if privado.is_relative_to(proyecto):
        raise ValueError('En publicación, guarda SQLite fuera del código del proyecto.')
    with tempfile.TemporaryFile(dir=privado):
        pass
    return True


if __name__ == '__main__':
    try:
        comprobar(os.environ)
    except (ValueError,OSError) as error:
        sys.exit(str(error))
    print('Configuración de publicación válida.')
