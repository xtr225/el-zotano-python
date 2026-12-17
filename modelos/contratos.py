"""Contratos de lectura para desacoplar los servicios del formato JSON."""
from typing import Protocol
from modelos.catalogo import ReferenciaCatalogo


class RepositorioReferencias(Protocol):
    def listar(self) -> tuple[ReferenciaCatalogo, ...]: ...
    def obtener(self, identificador: str) -> ReferenciaCatalogo | None: ...
