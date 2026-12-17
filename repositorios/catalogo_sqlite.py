"""Catálogo público y edición privada sobre la misma base SQLite."""
import json
from dataclasses import asdict, replace
from modelos.producto import Producto
from modelos.catalogo import ReferenciaCatalogo
from modelos.gestion import Conflicto, NoEncontrado
from repositorios.base_sqlite import ahora, registrar


class RepositorioCatalogoSQLite:
    def __init__(self, base):
        self.base = base

    def listar(self):
        with self.base.conexion() as con:
            return tuple(ReferenciaCatalogo(**json.loads(r['contenido'])) for r in con.execute('SELECT contenido FROM productos WHERE activo=1 ORDER BY rowid'))

    def obtener(self, identificador):
        with self.base.conexion() as con:
            r = con.execute('SELECT contenido FROM productos WHERE id=? AND activo=1', (identificador,)).fetchone()
            return ReferenciaCatalogo(**json.loads(r['contenido'])) if r else None

    @staticmethod
    def _producto(fila):
        return Producto(ReferenciaCatalogo(**json.loads(fila['contenido'])),
                        bool(fila['activo']), fila['version'], fila['actualizado'])

    def productos(self) -> tuple[Producto, ...]:
        with self.base.conexion() as con:
            return tuple(self._producto(r) for r in con.execute('SELECT * FROM productos ORDER BY rowid DESC'))

    def producto(self, identificador: str) -> Producto:
        with self.base.conexion() as con:
            fila = con.execute('SELECT * FROM productos WHERE id=?', (identificador,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos ese producto.')
            return self._producto(fila)

    def listar_admin(self):
        """Adaptador de lectura anterior; la aplicación usa productos()."""
        return [p.a_datos() for p in self.productos()]

    def obtener_admin(self, identificador):
        return self.producto(identificador).a_datos()

    def guardar(self, referencia, activo, version, usuario_id, identificador=None):
        """Compatibilidad para consumidores de la API previa."""
        ficha = replace(referencia, identificador_local=identificador or '')
        return self.guardar_producto(Producto(ficha, bool(activo), version), usuario_id)

    def guardar_producto(self, producto: Producto, autor: int | None) -> str:
        referencia, activo, version = producto.ficha, producto.activo, producto.version
        identificador, usuario_id = producto.id or None, autor
        with self.base.conexion(True) as con:
            datos = asdict(referencia)
            if identificador is None:
                numero = con.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,5) AS INTEGER)),0)+1 FROM productos WHERE id GLOB 'ref-[0-9]*'").fetchone()[0]
                identificador = f'ref-{numero:03d}'
                datos['identificador_local'] = identificador
                con.execute('INSERT INTO productos(id,nombre,coleccion,danza,contenido,activo,actualizado) VALUES(?,?,?,?,?,?,?)',
                            (identificador, referencia.nombre, referencia.coleccion, referencia.danza, json.dumps(datos, ensure_ascii=False), int(activo), ahora()))
                accion = 'creado'
            else:
                cursor = con.execute('UPDATE productos SET nombre=?,coleccion=?,danza=?,contenido=?,activo=?,version=version+1,actualizado=? WHERE id=? AND version=?',
                                     (referencia.nombre, referencia.coleccion, referencia.danza, json.dumps(datos, ensure_ascii=False), int(activo), ahora(), identificador, version))
                if cursor.rowcount != 1:
                    raise Conflicto('El producto cambió en otra ventana. Recarga antes de guardar.')
                accion = 'actualizado'
            registrar(con, 'producto', identificador, accion, usuario_id)
        return identificador
