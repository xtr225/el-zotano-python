"""Producto administrable: identidad, ficha de catálogo y publicación."""
from dataclasses import dataclass, replace, asdict
from modelos.catalogo import ReferenciaCatalogo
from modelos.validacion import entero, cadena


@dataclass(frozen=True, slots=True)
class Producto:
    ficha: ReferenciaCatalogo
    activo: bool = True
    version: int = 1
    actualizado: str = ''

    def __post_init__(self):
        if not isinstance(self.ficha, ReferenciaCatalogo):
            raise ValueError('El producto necesita una ficha de catálogo.')
        cadena(self.ficha.nombre, 'nombre del producto', 120)
        cadena(self.ficha.identificador_local, 'identificador', 40, False)
        if not isinstance(self.ficha.coleccion, str) or self.ficha.coleccion not in {'estrenos', 'general'}:
            raise ValueError('Selecciona una colección válida.')
        if type(self.activo) is not bool:
            raise ValueError('La publicación debe ser un valor booleano.')
        entero(self.version, 'Versión', 1)

    @property
    def id(self) -> str:
        return self.ficha.identificador_local

    @property
    def nombre(self) -> str:
        return self.ficha.nombre

    def publicar(self):
        return replace(self, activo=True)

    def archivar(self):
        return replace(self, activo=False)

    def actualizar_ficha(self, ficha):
        if ficha.identificador_local != self.id:
            raise ValueError('No puedes cambiar la identidad del producto.')
        return replace(self, ficha=ficha)

    def a_datos(self):
        return {**asdict(self.ficha), 'id': self.id, 'activo': self.activo,
                'version': self.version, 'actualizado': self.actualizado}
