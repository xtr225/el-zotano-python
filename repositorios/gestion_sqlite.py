"""Inventario físico, solicitudes e historial en transacciones SQLite."""
import hashlib
import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from modelos.gestion import Conflicto, NoEncontrado
from modelos.inventario import UnidadInventario
from modelos.cotizacion import Cotizacion, LineaCotizacion, SolicitudCotizacion, ModeloCotizado
from repositorios.base_sqlite import ahora, registrar


class RepositorioGestion:
    def __init__(self, base):
        self.base = base

    def resumen(self):
        with self.base.conexion() as con:
            return {'productos': con.execute('SELECT COUNT(*) FROM productos WHERE activo=1').fetchone()[0],
                    'unidades': dict(con.execute('SELECT estado,COUNT(*) FROM unidades GROUP BY estado').fetchall()),
                    'cotizaciones': dict(con.execute('SELECT estado,COUNT(*) FROM cotizaciones GROUP BY estado').fetchall())}

    def unidades(self) -> tuple[UnidadInventario, ...]:
        with self.base.conexion() as con:
            return tuple(UnidadInventario(**dict(r)) for r in con.execute('SELECT u.*,p.nombre AS producto FROM unidades u JOIN productos p ON p.id=u.producto_id ORDER BY u.id DESC'))

    def obtener_unidad(self, identificador: int) -> UnidadInventario:
        with self.base.conexion() as con:
            fila = con.execute('SELECT u.*,p.nombre AS producto FROM unidades u JOIN productos p ON p.id=u.producto_id WHERE u.id=?', (identificador,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos esa unidad.')
            return UnidadInventario(**dict(fila))

    def inventario(self):
        return [u.a_datos() for u in self.unidades()]

    def unidad(self, identificador):
        return self.obtener_unidad(identificador).a_datos()

    def guardar_unidad(self, datos, autor, identificador=None):
        unidad = UnidadInventario(**{k: datos[k] for k in ('codigo','producto_id','talla','estado','notas','version') if k in datos}, id=identificador)
        return self.persistir_unidad(unidad, autor)

    def persistir_unidad(self, unidad: UnidadInventario, autor: int | None) -> int:
        datos, identificador = unidad.a_datos(), unidad.id
        try:
            with self.base.conexion(True) as con:
                valores = (datos['codigo'], datos['producto_id'], datos['talla'], datos['estado'], datos['notas'], ahora())
                if identificador is None:
                    identificador = con.execute('INSERT INTO unidades(codigo,producto_id,talla,estado,notas,actualizado) VALUES(?,?,?,?,?,?)', valores).lastrowid
                    anterior, accion = '', 'registrada'
                else:
                    anterior = con.execute('SELECT estado FROM unidades WHERE id=?', (identificador,)).fetchone()
                    if not anterior:
                        raise NoEncontrado('No encontramos esa unidad.')
                    anterior = anterior['estado']
                    cursor = con.execute('UPDATE unidades SET codigo=?,producto_id=?,talla=?,estado=?,notas=?,actualizado=?,version=version+1 WHERE id=? AND version=?', (*valores, identificador, datos['version']))
                    if cursor.rowcount != 1:
                        raise Conflicto('La unidad cambió en otra ventana. Recarga antes de guardar.')
                    accion = 'actualizada'
                registrar(con, 'unidad', identificador, accion, autor, f'{anterior or "alta"} -> {datos["estado"]}')
                return identificador
        except sqlite3.IntegrityError:
            raise ValueError('El código de unidad ya existe o el producto no es válido.') from None

    def historial(self, entidad, referencia):
        with self.base.conexion() as con:
            return [dict(r) for r in con.execute('SELECT h.*,COALESCE(u.nombre,\'Web / sistema\') AS autor FROM historial h LEFT JOIN usuarios u ON u.id=h.usuario_id WHERE entidad=? AND referencia=? ORDER BY h.id DESC LIMIT 50', (entidad, str(referencia)))]

    @staticmethod
    def _cotizacion(fila, lineas):
        solicitud = json.loads(fila['solicitud'])
        solicitud['modelos'] = tuple(ModeloCotizado(**m) for m in solicitud['modelos'])
        campos = {k: fila[k] for k in ('id','codigo','contacto','telefono','correo','estado','descuento','entrega','notas_internas','origen','usuario_id','version','creado','actualizado')}
        entidad = Cotizacion(solicitud=SolicitudCotizacion(**solicitud),
                             lineas=tuple(LineaCotizacion(**{k: l[k] for k in ('numero','producto_id','nombre','talla','cantidad','precio')}) for l in lineas), **campos)
        if entidad.total != fila['total']:
            raise ValueError('El total guardado no coincide con las líneas de la cotización.')
        return entidad

    def listar_cotizaciones(self) -> tuple[Cotizacion, ...]:
        with self.base.conexion() as con:
            agrupadas = {}
            for linea in con.execute('SELECT * FROM lineas_cotizacion ORDER BY numero'):
                agrupadas.setdefault(linea['cotizacion_id'], []).append(linea)
            return tuple(self._cotizacion(f, agrupadas.get(f['id'], ())) for f in con.execute('SELECT * FROM cotizaciones ORDER BY id DESC'))

    def obtener_cotizacion(self, identificador: int) -> Cotizacion:
        with self.base.conexion() as con:
            fila = con.execute('SELECT * FROM cotizaciones WHERE id=?', (identificador,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos esa cotización.')
            lineas = con.execute('SELECT * FROM lineas_cotizacion WHERE cotizacion_id=? ORDER BY numero', (identificador,)).fetchall()
            return self._cotizacion(fila, lineas)

    def cotizaciones(self):
        return [c.a_datos() for c in self.listar_cotizaciones()]

    def cotizacion(self, identificador):
        return self.obtener_cotizacion(identificador).a_datos()

    def registrar_cotizacion(self, solicitud, contacto, origen, autor=None, token=None):
        return self.registrar_entidad(Cotizacion.registrar(solicitud, **contacto, origen=origen, usuario_id=autor), token)

    def registrar_entidad(self, cotizacion: Cotizacion, token: str | None = None) -> int:
        if cotizacion.id is not None or cotizacion.estado != 'pendiente' or any(l.precio is not None for l in cotizacion.lineas):
            raise ValueError('Solo puedes registrar una nueva solicitud pendiente, sin precios.')
        solicitud, origen, autor = cotizacion.solicitud, cotizacion.origen, cotizacion.usuario_id
        contacto = {c: getattr(cotizacion, c) for c in ('contacto','telefono','correo')}
        contenido = json.dumps(asdict(solicitud), ensure_ascii=False, sort_keys=True)
        huella = hashlib.sha256((contenido + json.dumps(contacto, sort_keys=True)).encode()).hexdigest()
        token_hash = hashlib.sha256(token.encode()).hexdigest() if token else None
        with self.base.conexion(True) as con:
            if token_hash:
                existente = con.execute('SELECT id,huella FROM cotizaciones WHERE token_hash=?', (token_hash,)).fetchone()
                if existente:
                    if existente['huella'] != huella:
                        raise Conflicto('Esta consulta ya se registró con otros datos. Prepara una consulta nueva.')
                    return existente['id']
            momento = ahora()
            identificador = con.execute('INSERT INTO cotizaciones(contacto,telefono,correo,solicitud,origen,token_hash,huella,usuario_id,creado,actualizado) VALUES(?,?,?,?,?,?,?,?,?,?)',
                                       (contacto['contacto'], contacto['telefono'], contacto['correo'], contenido, origen, token_hash, huella, autor, momento, momento)).lastrowid
            fecha = datetime.now(timezone(timedelta(hours=-5))).strftime('%Y%m%d')
            codigo = f'COT-{fecha}-{identificador:06d}'
            con.execute('UPDATE cotizaciones SET codigo=? WHERE id=?', (codigo, identificador))
            for n, modelo in enumerate(solicitud.modelos, 1):
                con.execute('INSERT INTO lineas_cotizacion(cotizacion_id,numero,producto_id,nombre,talla,cantidad) VALUES(?,?,?,?,?,?)',
                            (identificador, n, modelo.referencia, modelo.nombre, modelo.talla, modelo.cantidad))
            registrar(con, 'cotizacion', identificador, 'registrada', autor, origen)
            return identificador

    def guardar_propuesta(self, cotizacion: Cotizacion, autor: int | None) -> None:
        with self.base.conexion(True) as con:
            fila = con.execute('SELECT * FROM cotizaciones WHERE id=?', (cotizacion.id,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos esa cotización.')
            if fila['version'] != cotizacion.version:
                raise Conflicto('La cotización cambió en otra ventana. Recarga antes de guardar.')
            lineas = con.execute('SELECT * FROM lineas_cotizacion WHERE cotizacion_id=? ORDER BY numero', (cotizacion.id,)).fetchall()
            anterior = self._cotizacion(fila, lineas)
            # Revalidar la transición contra el estado dentro de BEGIN IMMEDIATE.
            validada = anterior.actualizar_propuesta(cotizacion.estado, {l.numero: l.precio for l in cotizacion.lineas}, cotizacion.entrega, cotizacion.descuento, cotizacion.notas_internas)
            if cotizacion.solicitud != anterior.solicitud or tuple((l.producto_id,l.nombre,l.talla,l.cantidad) for l in cotizacion.lineas) != tuple((l.producto_id,l.nombre,l.talla,l.cantidad) for l in anterior.lineas):
                raise ValueError('La propuesta debe conservar las líneas originales.')
            cursor = con.execute('UPDATE cotizaciones SET estado=?,descuento=?,entrega=?,total=?,notas_internas=?,version=version+1,actualizado=? WHERE id=? AND version=?',
                                 (validada.estado, validada.descuento, validada.entrega, validada.total, validada.notas_internas, ahora(), cotizacion.id, cotizacion.version))
            if cursor.rowcount != 1:
                raise Conflicto('La cotización cambió en otra ventana. Recarga antes de guardar.')
            for linea in validada.lineas:
                con.execute('UPDATE lineas_cotizacion SET precio=? WHERE cotizacion_id=? AND numero=?', (linea.precio, cotizacion.id, linea.numero))
            registrar(con, 'cotizacion', cotizacion.id, 'actualizada', autor, f'{anterior.estado} -> {validada.estado}')
