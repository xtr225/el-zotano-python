"""Ficha cultural y paleta de una danza."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Danza:
    slug: str
    nombre: str
    subtitulo: str
    resumen: str
    detalle: str
    paleta_nombre: str
    inspiracion: str
    paleta: dict[str, str]
    fuentes: list[dict[str, str]]
