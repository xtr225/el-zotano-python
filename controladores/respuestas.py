"""Respuesta de aplicación que el adaptador HTTP puede entregar al navegador."""
import json
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Respuesta:
    cuerpo: bytes
    estado: int = 200
    tipo: str = 'text/html; charset=utf-8'
    cabeceras: dict[str, str] = field(default_factory=dict)

    @classmethod
    def json(cls, datos, estado=200):
        return cls(json.dumps(datos, ensure_ascii=False).encode('utf-8'), estado, 'application/json; charset=utf-8')
