"""Acceso a las fichas culturales y sus fuentes."""
import json
import re
from dataclasses import asdict
from pathlib import Path
from modelos.danza import Danza

class RepositorioDanzas:

    def __init__(self, archivo: Path):
        self.archivo = archivo

    def listar(self) -> tuple[Danza, ...]:
        datos = json.loads(self.archivo.read_text(encoding='utf-8'))
        danzas = tuple((Danza(**registro) for registro in datos['danzas']))
        for danza in danzas:
            if not re.fullmatch('[a-z]+(?:-[a-z]+)*', danza.slug):
                raise ValueError('Identificador de danza no valido.')
            if set(danza.paleta) != {'principal', 'secundario', 'detalle', 'fondo', 'tinta'}:
                raise ValueError('La paleta necesita sus cinco colores.')
            if not all((re.fullmatch('#[0-9A-Fa-f]{6}', color) for color in danza.paleta.values())):
                raise ValueError('Color no valido en la paleta.')
        if len({danza.slug for danza in danzas}) != len(danzas):
            raise ValueError('Identificadores de danza duplicados.')
        return danzas

    def obtener(self, slug: str) -> Danza | None:
        return next((danza for danza in self.listar() if danza.slug == slug), None)

    def exportar(self) -> dict:
        danzas = self.listar()
        return {'total': len(danzas), 'paletas': 'propuestas_de_diseno_no_colores_oficiales', 'danzas': [asdict(danza) for danza in danzas]}
