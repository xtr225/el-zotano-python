"""Cada unidad representa un traje físico, con identidad y estado propios."""
import re
from dataclasses import dataclass, replace, asdict
from modelos.gestion import ESTADOS_UNIDAD
from modelos.validacion import cadena, entero, identidad


@dataclass(frozen=True, slots=True)
class UnidadInventario:
    codigo: str
    producto_id: str
    talla: str
    estado: str = 'disponible'
    notas: str = ''
    id: int | None = None
    version: int = 1
    actualizado: str = ''
    producto: str = ''

    def __post_init__(self):
        identidad(self.id)
        entero(self.version, 'Versión', 1)
        if not isinstance(self.codigo, str):
            raise ValueError('Indica un código de unidad válido.')
        object.__setattr__(self, 'codigo', self.codigo.strip().upper())
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9._/-]{1,39}', self.codigo):
            raise ValueError('Utiliza un código de unidad de 2 a 40 letras, números, puntos o guiones, sin espacios.')
        cadena(self.producto_id, 'producto', 40)
        cadena(self.talla, 'talla', 60)
        cadena(self.notas, 'notas', 500, False)
        if self.estado not in ESTADOS_UNIDAD:
            raise ValueError('Selecciona un estado válido de la unidad.')

    def cambiar_estado(self, estado):
        # Los cuatro estados son editables; no se inventa una reserva por fechas.
        return replace(self, estado=estado)

    def editar(self, codigo, producto_id, talla, notas):
        return replace(self, codigo=codigo, producto_id=producto_id, talla=talla, notas=notas)

    def a_datos(self):
        return asdict(self)
