"""Lectura de referencias desde JSON, sin reglas HTTP ni HTML."""
import json
from pathlib import Path
from modelos.catalogo import ReferenciaCatalogo

class RepositorioReferencias:

    def __init__(self, archivo: Path):
        self.archivo = archivo

    def listar(self) -> tuple[ReferenciaCatalogo, ...]:
        datos = json.loads(self.archivo.read_text(encoding='utf-8'))
        return tuple((ReferenciaCatalogo(**registro) for registro in datos['referencias']))

    def obtener(self, identificador: str) -> ReferenciaCatalogo | None:
        return next((r for r in self.listar() if r.identificador_local == identificador), None)
