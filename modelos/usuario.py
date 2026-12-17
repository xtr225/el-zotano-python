"""Usuario y sesión; los objetos del dominio no exponen contraseñas."""
import re
from dataclasses import dataclass, field, replace, asdict
from modelos.gestion import PERMISOS, ROLES
from modelos.validacion import cadena, entero, identidad


@dataclass(frozen=True, slots=True)
class Usuario:
    usuario: str
    nombre: str
    rol: str
    activo: bool = True
    id: int | None = None

    def __post_init__(self):
        identidad(self.id)
        if not isinstance(self.usuario, str) or not re.fullmatch(r'[a-z0-9][a-z0-9._-]{2,39}', self.usuario):
            raise ValueError('Indica un usuario de 3 a 40 letras sin tildes, números, puntos o guiones.')
        cadena(self.nombre, 'nombre', 80)
        if any(ord(c) < 32 for c in self.nombre):
            raise ValueError('Indica un nombre sin caracteres de control.')
        if self.rol not in ROLES:
            raise ValueError('Selecciona un rol válido.')
        if type(self.activo) is not bool:
            raise ValueError('El estado del acceso debe ser booleano.')

    def tiene_permiso(self, permiso: str) -> bool:
        return self.activo and permiso in PERMISOS[self.rol]

    def cambiar_actividad(self, activo: bool):
        # La regla del último administrador requiere consultar otros usuarios
        # y se mantiene dentro de la transacción del repositorio.
        return replace(self, activo=activo)

    def a_datos(self):
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Sesion:
    token_hash: str = field(repr=False)
    usuario_id: int
    expira: int
    creado: int

    def __post_init__(self):
        if not isinstance(self.token_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', self.token_hash):
            raise ValueError('La sesión necesita una huella válida.')
        entero(self.usuario_id, 'Usuario', 1)
        entero(self.creado, 'Inicio de sesión')
        entero(self.expira, 'Expiración', self.creado + 1)

    def esta_vigente(self, ahora: int) -> bool:
        return self.creado <= ahora < self.expira
