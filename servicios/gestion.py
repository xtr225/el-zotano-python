"""Validaciones y casos de uso del catálogo, unidades y propuestas comerciales."""
import json
import re
import secrets
import time
import hmac
from dataclasses import fields, replace
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from modelos.catalogo import ReferenciaCatalogo
from modelos.gestion import ESTADOS_UNIDAD, ESTADOS_COTIZACION, Conflicto
from modelos.producto import Producto
from modelos.inventario import UnidadInventario
from modelos.cotizacion import Cotizacion
from modelos.contratos_gestion import CatalogoProductos, LecturaProductos, Inventario, Cotizaciones
from modelos.cotizacion import SERVICIOS
from servicios.catalogo import normalizar


def texto(datos, campo, limite, obligatorio=False):
    valor = str(datos.get(campo, '')).strip()
    if (obligatorio and not valor) or len(valor) > limite or any((ord(c) < 32 and c not in '\n\r\t') or 0xD800 <= ord(c) <= 0xDFFF for c in valor):
        raise ValueError(f'Revisa {campo.replace("_", " ")}: máximo {limite} caracteres.')
    return valor


def version(datos):
    valor = str(datos.get('version', '1'))
    if not re.fullmatch(r'[1-9][0-9]{0,8}', valor):
        raise ValueError('Recarga el formulario para obtener una versión válida.')
    return int(valor)


def importe(valor):
    valor = str(valor).strip().replace(',', '.')
    if not re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,2})?', valor):
        raise ValueError('Introduce importes positivos en soles, con hasta dos decimales.')
    return int(Decimal(valor) * 100)


def soles(centimos):
    return 'Por cotizar' if centimos is None else f'S/ {centimos // 100:,}.{centimos % 100:02d}'


class ServicioProductos:
    def __init__(self, repositorio: CatalogoProductos, danzas, raiz):
        self.repositorio, self.danzas, self.raiz = repositorio, danzas, Path(raiz)

    def imagenes(self):
        return tuple('/estaticos/' + p.relative_to(self.raiz/'estaticos').as_posix() for p in sorted((self.raiz/'estaticos'/'img').rglob('*.webp')) if 'optimizadas' not in p.parts)

    def guardar(self, datos, autor, identificador=None):
        producto_anterior = self.repositorio.producto(identificador) if identificador else None
        anterior = producto_anterior.a_datos() if producto_anterior else {}
        campos = {f.name: anterior.get(f.name, f.default) for f in fields(ReferenciaCatalogo) if f.name != 'identificador_local'}
        for campo, limite, requerido in (('nombre',120,True), ('descripcion',800,False), ('personaje',100,False), ('medidas',600,False), ('plazo_confeccion',300,False)):
            campos[campo] = texto(datos, campo, limite, requerido)
        campos['coleccion'] = datos.get('coleccion', '')
        if campos['coleccion'] not in {'estrenos', 'general'}:
            raise ValueError('Selecciona una colección válida.')
        danza = datos.get('danza', '')
        if danza and not self.danzas.obtener(danza):
            raise ValueError('Selecciona una danza válida o déjala por identificar.')
        campos['danza'] = danza or None
        imagen = datos.get('imagen', '')
        if imagen not in self.imagenes():
            raise ValueError('Selecciona una fotografía local existente para el producto.')
        if imagen != anterior.get('imagen'):
            campos.update(imagen_original='', miniatura='', imagen_mediana='')
        campos['imagen'] = imagen
        for campo in ('piezas', 'accesorios', 'colores'):
            valor = texto(datos, campo, 1000)
            elementos = tuple(e.strip() for e in re.split(r'[\n,]', valor) if e.strip())
            if len(elementos) > 30 or any(len(e) > 120 for e in elementos):
                raise ValueError(f'Reduce la lista de {campo}: hasta 30 elementos de 120 caracteres.')
            campos[campo] = elementos
        campos['servicios'] = tuple(s for s in SERVICIOS if datos.get('ofrece_' + s) == '1')
        video = texto(datos, 'video', 500)
        partes = urlsplit(video)
        if video and (partes.scheme != 'https' or not partes.hostname or partes.username or partes.password):
            raise ValueError('El video debe ser un enlace HTTPS válido.')
        campos['video'] = video
        galeria = tuple(v.strip() for v in texto(datos,'galeria',1500).splitlines() if v.strip())
        if len(galeria) > 8 or any(v not in self.imagenes() for v in galeria):
            raise ValueError('Usa hasta ocho rutas de fotografías locales en la galería.')
        campos['galeria'] = galeria
        referencia = ReferenciaCatalogo(identificador_local=identificador or '', **campos)
        producto = producto_anterior.actualizar_ficha(referencia) if producto_anterior else Producto(referencia)
        producto = producto.publicar() if datos.get('activo') == '1' else producto.archivar()
        return self.repositorio.guardar_producto(replace(producto, version=version(datos)), autor)

    def listar(self, consulta):
        buscar = texto(consulta, 'buscar', 120)
        estado = consulta.get('estado', 'todos')
        if estado not in {'todos', 'activos', 'archivados'}:
            raise ValueError('Selecciona un estado de producto válido.')
        return [p.a_datos() for p in self.repositorio.productos() if (estado == 'todos' or p.activo == (estado == 'activos')) and normalizar(buscar) in normalizar(p.id + ' ' + p.nombre)]

    def obtener(self, identificador) -> Producto:
        return self.repositorio.producto(identificador)

    def opciones(self):
        return [p.a_datos() for p in self.repositorio.productos()]

    def referencias_publicas(self):
        return tuple(p.ficha for p in self.repositorio.productos() if p.activo)


class ServicioInventario:
    def __init__(self, repositorio: Inventario, productos: LecturaProductos):
        self.repositorio, self.productos = repositorio, productos

    def guardar(self, datos, autor, identificador=None):
        valores = {c: texto(datos,c,n,True) for c,n in (('codigo',40),('producto_id',40),('talla',60))}
        self.productos.producto(valores['producto_id'])
        notas = texto(datos, 'notas', 500)
        if identificador is None:
            unidad = UnidadInventario(**valores, notas=notas, estado=datos.get('estado',''), version=version(datos))
        else:
            unidad = self.repositorio.obtener_unidad(identificador)
            unidad = unidad.editar(**valores, notas=notas).cambiar_estado(datos.get('estado',''))
            unidad = replace(unidad, version=version(datos))
        return self.repositorio.persistir_unidad(unidad, autor)

    def listar(self, consulta):
        estado, producto = consulta.get('estado','todos'), consulta.get('producto','')
        buscar = normalizar(texto(consulta,'buscar',120))
        if estado not in {'todos', *ESTADOS_UNIDAD}:
            raise ValueError('Selecciona un estado válido de inventario.')
        return [u.a_datos() for u in self.repositorio.unidades() if (estado=='todos' or u.estado==estado) and (not producto or u.producto_id==producto) and buscar in normalizar(f'{u.codigo} {u.producto} {u.talla}')]

    def obtener(self, identificador) -> UnidadInventario:
        return self.repositorio.obtener_unidad(identificador)

    def historial(self, identificador):
        return self.repositorio.historial('unidad', identificador)

    def resumen(self):
        return self.repositorio.resumen()


class ServicioGestionCotizaciones:
    def __init__(self, repositorio: Cotizaciones, cotizacion, acceso):
        self.repositorio, self.cotizacion, self.acceso = repositorio, cotizacion, acceso

    def contacto(self, datos):
        valores = {'contacto': texto(datos,'contacto',100,True), 'telefono': texto(datos,'telefono',30,True), 'correo': texto(datos,'correo',150)}
        return valores

    def token_publico(self, solicitud):
        valor = f'{int(time.time())}.{secrets.token_urlsafe(24)}'
        contenido = json.dumps(solicitud.campos(),sort_keys=True,ensure_ascii=False)
        return valor + '.' + self.acceso.sello('solicitud|' + valor + '|' + contenido)

    def validar_token(self, solicitud, token):
        try:
            marca, azar, firma = token.split('.')
            if not re.fullmatch(r'[A-Za-z0-9_-]{32}',azar) or not re.fullmatch(r'[0-9a-f]{64}',firma) or not 0 <= time.time()-int(marca) <= 86400:
                raise ValueError
            contenido = json.dumps(solicitud.campos(),sort_keys=True,ensure_ascii=False)
            esperado = self.acceso.sello('solicitud|' + marca + '.' + azar + '|' + contenido)
            if not hmac.compare_digest(firma,esperado): raise ValueError
        except (AttributeError,ValueError):
            raise ValueError('La consulta caducó o cambió. Prepara de nuevo el mensaje antes de registrarla.') from None

    def registrar(self, datos, origen='panel', autor=None):
        solicitud, errores = self.cotizacion.validar(datos)
        if errores:
            raise ValueError('Revisa la consulta: ' + ' '.join(errores.values()))
        contacto = self.contacto(datos)
        cotizacion = Cotizacion.registrar(solicitud, **contacto, origen=origen, usuario_id=autor)
        token = None
        if origen == 'web':
            if datos.get('autorizar') != '1':
                raise ValueError('Confirma que deseas registrar tus datos para atender la consulta.')
            token = datos.get('token_solicitud','')
            self.validar_token(solicitud, token)
        else:
            token = datos.get('token_registro','')
            if not self.acceso.preacceso_valido(token):
                raise ValueError('El formulario de registro caducó. Recarga o vuelve a guardar para obtener uno nuevo.')
            token = 'panel:' + token
        return self.repositorio.registrar_entidad(cotizacion, token)

    def actualizar(self, identificador, datos, autor):
        actual = self.repositorio.obtener_cotizacion(identificador)
        if actual.version != version(datos):
            raise Conflicto('La cotización cambió en otra ventana. Recarga antes de guardar.')
        precios = {l.numero: importe(datos.get(f'precio_{l.numero}', '')) if str(datos.get(f'precio_{l.numero}', '')).strip() else None for l in actual.lineas}
        propuesta = actual.actualizar_propuesta(datos.get('estado',''), precios,
                                                importe(datos.get('costo_entrega','0')),
                                                importe(datos.get('descuento','0')),
                                                texto(datos,'notas_internas',1000))
        self.repositorio.guardar_propuesta(propuesta, autor)

    def listar(self, consulta):
        buscar = normalizar(texto(consulta,'buscar',120))
        estado = consulta.get('estado','todos')
        if estado not in {'todos', *ESTADOS_COTIZACION}:
            raise ValueError('Selecciona un estado de cotización válido.')
        return [c.a_datos() for c in self.repositorio.listar_cotizaciones() if (estado=='todos' or c.estado==estado) and buscar in normalizar(f'{c.codigo} {c.contacto} {c.telefono}')]

    def obtener(self, identificador) -> Cotizacion:
        return self.repositorio.obtener_cotizacion(identificador)

    def historial(self, identificador):
        return self.repositorio.historial('cotizacion', identificador)
