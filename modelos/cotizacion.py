"""Modelos y valores de una consulta comercial."""
import re
from dataclasses import dataclass, replace, asdict
from modelos.gestion import ESTADOS_COTIZACION, TRANSICIONES
from modelos.validacion import cadena, entero, identidad
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

SERVICIOS = {'alquiler': 'Alquiler', 'venta': 'Venta', 'confeccion': 'Confección a medida'}

ENTREGAS = {'tienda': 'Recojo en tienda', 'coordinar': 'Consultar entrega en mi ciudad'}

COMUNES = ('servicio', 'fecha', 'recojo', 'devolucion', 'ciudad', 'entrega', 'agrupacion', 'notas')

MAX_MODELOS = 12

CAMPOS = ('referencia', 'talla', 'cantidad', *COMUNES)

def hoy_peru() -> date:
    return datetime.now(timezone(timedelta(hours=-5))).date()

def campo_linea(campo: str, numero: int) -> str:
    return campo if numero == 1 else f'{campo}_{numero}'

@dataclass(frozen=True)
class ModeloCotizado:
    referencia: str
    nombre: str
    talla: str
    cantidad: int
    imagen_url: str

    def __post_init__(self):
        cadena(self.referencia, 'referencia', 40)
        cadena(self.nombre, 'nombre de modelo', 120)
        cadena(self.talla, 'talla', 60)
        entero(self.cantidad, 'Cantidad', 1, 9999)

@dataclass(frozen=True)
class SolicitudCotizacion:
    modelos: tuple[ModeloCotizado, ...]
    servicio: str
    fecha: str
    recojo: str
    devolucion: str
    ciudad: str
    entrega: str
    agrupacion: str
    notas: str

    def __post_init__(self):
        if not isinstance(self.modelos, (tuple, list)) or not 1 <= len(self.modelos) <= MAX_MODELOS:
            raise ValueError(f'La solicitud debe contener entre 1 y {MAX_MODELOS} modelos.')
        if any(not isinstance(m, ModeloCotizado) for m in self.modelos):
            raise ValueError('Revisa los modelos de la solicitud.')
        object.__setattr__(self, 'modelos', tuple(self.modelos))
        if self.servicio not in SERVICIOS or self.entrega not in ENTREGAS:
            raise ValueError('Revisa el servicio y la modalidad de entrega.')

    @property
    def nombre(self) -> str:
        return self.modelos[0].nombre if len(self.modelos) == 1 else f'{len(self.modelos)} modelos para tu agrupación'

    def campos(self) -> dict[str, str]:
        valores = {campo: getattr(self, campo) for campo in COMUNES}
        valores['lineas'] = str(len(self.modelos))
        for n, modelo in enumerate(self.modelos, 1):
            for campo in ('referencia', 'talla', 'cantidad'):
                valores[campo_linea(campo, n)] = str(getattr(modelo, campo))
        return valores

    def mensaje(self) -> str:

        def fecha_legible(valor):
            return date.fromisoformat(valor).strftime('%d/%m/%Y') if valor else 'Por definir'
        lineas = ['Hola, quisiera consultar con Bordados El Zótano:', f'Servicio: {SERVICIOS[self.servicio]}', f'Fecha del evento: {fecha_legible(self.fecha)}', f'Ciudad: {self.ciudad}', f'Modalidad: {ENTREGAS[self.entrega]}']
        if self.servicio == 'alquiler':
            lineas += [f'Recojo o entrega solicitada: {fecha_legible(self.recojo)}', f'Devolución solicitada: {fecha_legible(self.devolucion)}']
        if self.agrupacion:
            lineas.append(f'Agrupación: {self.agrupacion}')
        for modelo in self.modelos:
            lineas += ['', f'Modelo: {modelo.nombre}', f'Referencia: {modelo.referencia.upper()}', f'Talla(s): {modelo.talla}', f'Cantidad: {modelo.cantidad}']
            if modelo.imagen_url:
                lineas.append(f'Fotografía de referencia: {modelo.imagen_url}')
        lineas += ['', f'Total de trajes solicitados: {sum((m.cantidad for m in self.modelos))}']
        if self.notas:
            lineas.append(f'Detalles: {self.notas}')
        lineas += ['', '¿Podrían confirmar precio, disponibilidad, piezas incluidas y condiciones?']
        return '\n'.join(lineas)

def enlace_whatsapp(telefono: str, mensaje: str='') -> str:
    if not re.fullmatch('[1-9][0-9]{7,14}', telefono):
        raise ValueError('El número de WhatsApp debe incluir el código de país y solo dígitos.')
    base = f'https://wa.me/{telefono}'
    return f"{base}?{urlencode({'text': mensaje})}" if mensaje else base


@dataclass(frozen=True, slots=True)
class LineaCotizacion:
    numero: int
    producto_id: str
    nombre: str
    talla: str
    cantidad: int
    precio: int | None = None

    def __post_init__(self):
        entero(self.numero, 'Número de línea', 1, MAX_MODELOS)
        cadena(self.producto_id, 'producto', 40)
        cadena(self.nombre, 'nombre del modelo', 120)
        cadena(self.talla, 'talla', 60)
        entero(self.cantidad, 'Cantidad', 1, 9999)
        if self.precio is not None:
            entero(self.precio, 'Precio en céntimos')

    def subtotal(self) -> int | None:
        return None if self.precio is None else self.cantidad * self.precio

    def con_precio(self, precio):
        return replace(self, precio=precio)


@dataclass(frozen=True, slots=True)
class Cotizacion:
    solicitud: SolicitudCotizacion
    lineas: tuple[LineaCotizacion, ...]
    contacto: str
    telefono: str
    correo: str = ''
    id: int | None = None
    codigo: str = ''
    estado: str = 'pendiente'
    entrega: int = 0
    descuento: int = 0
    notas_internas: str = ''
    origen: str = 'panel'
    usuario_id: int | None = None
    version: int = 1
    creado: str = ''
    actualizado: str = ''

    def __post_init__(self):
        identidad(self.id)
        identidad(self.usuario_id)
        entero(self.version, 'Versión', 1)
        if not isinstance(self.solicitud, SolicitudCotizacion):
            raise ValueError('La cotización necesita una solicitud válida.')
        if not isinstance(self.lineas, (tuple, list)) or not 1 <= len(self.lineas) <= MAX_MODELOS:
            raise ValueError(f'Incluye entre 1 y {MAX_MODELOS} líneas.')
        object.__setattr__(self, 'lineas', tuple(self.lineas))
        if any(not isinstance(l, LineaCotizacion) for l in self.lineas):
            raise ValueError('Revisa las líneas de cotización.')
        if tuple(l.numero for l in self.lineas) != tuple(range(1, len(self.lineas) + 1)):
            raise ValueError('Las líneas deben estar numeradas en orden, sin repetirse.')
        originales = tuple((m.referencia, m.nombre, m.talla, m.cantidad) for m in self.solicitud.modelos)
        actuales = tuple((l.producto_id, l.nombre, l.talla, l.cantidad) for l in self.lineas)
        if actuales != originales:
            raise ValueError('Las líneas deben conservar los modelos de la solicitud original.')
        if self.estado not in ESTADOS_COTIZACION or self.origen not in {'panel', 'web'}:
            raise ValueError('Revisa el estado y origen de la cotización.')
        cadena(self.contacto, 'contacto', 100)
        cadena(self.telefono, 'teléfono', 30)
        if not re.fullmatch(r'[0-9]{7,15}', re.sub(r'[\s()+-]', '', self.telefono)):
            raise ValueError('Indica un teléfono de contacto válido, con código de país si corresponde.')
        cadena(self.correo, 'correo', 150, False)
        if self.correo and not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+', self.correo):
            raise ValueError('Revisa el correo de contacto o déjalo vacío.')
        cadena(self.notas_internas, 'notas internas', 1000, False)
        self.recalcular_total()

    @classmethod
    def registrar(cls, solicitud, contacto, telefono, correo='', origen='panel', usuario_id=None):
        lineas = tuple(LineaCotizacion(n, m.referencia, m.nombre, m.talla, m.cantidad)
                       for n, m in enumerate(solicitud.modelos, 1))
        return cls(solicitud, lineas, contacto, telefono, correo, origen=origen, usuario_id=usuario_id)

    def recalcular_total(self) -> int | None:
        entero(self.entrega, 'Entrega en céntimos')
        entero(self.descuento, 'Descuento en céntimos')
        if any(l.precio is None for l in self.lineas):
            if self.entrega or self.descuento:
                raise ValueError('Completa primero los precios de todos los modelos para calcular entrega y descuento.')
            if self.estado in {'cotizada', 'aceptada'}:
                raise ValueError('Completa los precios de todos los modelos antes de cotizar o aceptar.')
            return None
        total = sum(l.subtotal() for l in self.lineas) + self.entrega - self.descuento
        if total < 0:
            raise ValueError('El descuento no puede superar el importe de productos y entrega.')
        return total

    @property
    def total(self):
        return self.recalcular_total()

    def actualizar_propuesta(self, estado, precios, entrega=0, descuento=0, notas_internas=''):
        if estado not in {self.estado, *TRANSICIONES[self.estado]}:
            raise ValueError('Ese cambio de estado no está permitido. Revisa el flujo de la cotización.')
        if self.estado in {'aceptada', 'rechazada', 'cancelada'} and estado == self.estado:
            raise ValueError('Esta cotización está cerrada. Usa una transición permitida antes de editar su propuesta.')
        if set(precios) != {l.numero for l in self.lineas}:
            raise ValueError('Incluye los precios de todas las líneas de la cotización.')
        lineas = tuple(l.con_precio(precios[l.numero]) for l in self.lineas)
        return replace(self, lineas=lineas, estado=estado, entrega=entrega, descuento=descuento, notas_internas=notas_internas)

    def cambiar_estado(self, estado):
        return self.actualizar_propuesta(estado, {l.numero: l.precio for l in self.lineas},
                                        self.entrega, self.descuento, self.notas_internas)

    def emitir_propuesta(self):
        return self.cambiar_estado('cotizada')

    def aceptar(self):
        return self.cambiar_estado('aceptada')

    def a_datos(self):
        datos = asdict(self)
        datos['total'] = self.total
        datos['lineas'] = [{**asdict(l), 'cotizacion_id': self.id} for l in self.lineas]
        return datos
