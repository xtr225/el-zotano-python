"""Carga de configuración y contenidos editoriales al componer la aplicación."""
import json
from pathlib import Path


class RepositorioContenido:
    def __init__(self, directorio: Path):
        self.directorio = directorio

    def leer(self, nombre: str):
        return json.loads((self.directorio / nombre).read_text(encoding="utf-8"))
