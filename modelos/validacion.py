"""Invariantes compartidas del dominio, independientes de HTTP y SQLite."""
def cadena(valor, campo, limite, obligatorio=True):
    if (not isinstance(valor, str) or len(valor) > limite
            or (obligatorio and not valor.strip())
            or any((ord(c) < 32 and c not in '\n\r\t') or 0xD800 <= ord(c) <= 0xDFFF for c in valor)):
        raise ValueError(f'Revisa {campo}: máximo {limite} caracteres.')


def entero(valor, campo, minimo=0, maximo=None):
    if type(valor) is not int or valor < minimo or (maximo is not None and valor > maximo):
        raise ValueError(f'{campo} debe ser un número entero válido.')


def identidad(valor):
    if valor is not None:
        entero(valor, 'Identificador', 1)
