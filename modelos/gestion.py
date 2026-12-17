"""Estados y permisos de la gestión interna."""
ESTADOS_UNIDAD = {'disponible': 'Disponible', 'alquilado': 'Alquilado', 'mantenimiento': 'En mantenimiento', 'baja': 'Fuera de uso'}
ESTADOS_COTIZACION = {'pendiente': 'Pendiente', 'en_revision': 'En revisión', 'cotizada': 'Cotizada', 'aceptada': 'Aceptada', 'rechazada': 'Rechazada', 'cancelada': 'Cancelada'}
TRANSICIONES = {'pendiente': {'en_revision', 'cancelada'}, 'en_revision': {'cotizada', 'rechazada', 'cancelada'},
                'cotizada': {'en_revision', 'aceptada', 'rechazada', 'cancelada'},
                'aceptada': {'cancelada'}, 'rechazada': {'en_revision'}, 'cancelada': {'en_revision'}}
ROLES = {'administrador': 'Administrador', 'ventas': 'Ventas', 'almacen': 'Almacén'}
PERMISOS = {
    'administrador': {'productos.ver', 'productos.editar', 'inventario.ver', 'inventario.editar', 'cotizaciones.ver', 'cotizaciones.editar', 'usuarios.editar'},
    'ventas': {'productos.ver', 'inventario.ver', 'cotizaciones.ver', 'cotizaciones.editar'},
    'almacen': {'productos.ver', 'inventario.ver', 'inventario.editar'},
}


class Conflicto(ValueError):
    """Otro cambio impide guardar el borrador actual sin recargar."""


class AccesoDenegado(ValueError):
    pass


class LimiteAcceso(AccesoDenegado):
    pass


class NoEncontrado(LookupError):
    pass
