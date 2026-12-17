"""Datos del catálogo; no representa inventario confirmado."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ReferenciaCatalogo:
    identificador_local: str
    nombre: str
    coleccion: str
    danza: str | None = None
    imagen: str = ''
    imagen_original: str = ''
    miniatura: str = ''
    imagen_mediana: str = ''
    personaje: str = ''
    descripcion: str = ''
    piezas: tuple[str, ...] = ()
    accesorios: tuple[str, ...] = ()
    medidas: str = ''
    colores: tuple[str, ...] = ()
    servicios: tuple[str, ...] = ()
    plazo_confeccion: str = ''
    galeria: tuple[str, ...] = ()
    video: str = ''

    def __post_init__(self):
        # JSON guarda listas; el dominio conserva colecciones inmutables.
        for campo in ('piezas', 'accesorios', 'colores', 'servicios', 'galeria'):
            valor = getattr(self, campo)
            if not isinstance(valor, (list, tuple)) or any(not isinstance(v, str) for v in valor):
                raise ValueError(f'La lista de {campo} no es válida.')
            object.__setattr__(self, campo, tuple(valor))
