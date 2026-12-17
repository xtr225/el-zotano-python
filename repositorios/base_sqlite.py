"""Conexiones independientes, transacciones y creación idempotente del almacén."""
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


ESQUEMA = """
CREATE TABLE IF NOT EXISTS configuracion(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS productos(
 id TEXT PRIMARY KEY, nombre TEXT NOT NULL, coleccion TEXT NOT NULL,
 danza TEXT, contenido TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1 CHECK(activo IN (0,1)),
 version INTEGER NOT NULL DEFAULT 1, actualizado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usuarios(
 id INTEGER PRIMARY KEY, usuario TEXT NOT NULL UNIQUE COLLATE NOCASE,
 nombre TEXT NOT NULL, clave_hash TEXT NOT NULL,
 rol TEXT NOT NULL CHECK(rol IN ('administrador','ventas','almacen')),
 activo INTEGER NOT NULL DEFAULT 1 CHECK(activo IN (0,1)), creado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sesiones(
 token_hash TEXT PRIMARY KEY, usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
 expira INTEGER NOT NULL, creado INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS intentos_login(clave TEXT PRIMARY KEY, fallos INTEGER NOT NULL, hasta INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS unidades(
 id INTEGER PRIMARY KEY, codigo TEXT NOT NULL UNIQUE COLLATE NOCASE,
 producto_id TEXT NOT NULL REFERENCES productos(id), talla TEXT NOT NULL,
 estado TEXT NOT NULL CHECK(estado IN ('disponible','alquilado','mantenimiento','baja')),
 notas TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1, actualizado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cotizaciones(
 id INTEGER PRIMARY KEY AUTOINCREMENT, codigo TEXT UNIQUE,
 contacto TEXT NOT NULL, telefono TEXT NOT NULL, correo TEXT NOT NULL DEFAULT '',
 solicitud TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente'
 CHECK(estado IN ('pendiente','en_revision','cotizada','aceptada','rechazada','cancelada')),
 descuento INTEGER NOT NULL DEFAULT 0 CHECK(descuento>=0), entrega INTEGER NOT NULL DEFAULT 0 CHECK(entrega>=0),
 total INTEGER CHECK(total>=0), notas_internas TEXT NOT NULL DEFAULT '',
 origen TEXT NOT NULL, token_hash TEXT UNIQUE, huella TEXT NOT NULL,
 usuario_id INTEGER REFERENCES usuarios(id), version INTEGER NOT NULL DEFAULT 1,
 creado TEXT NOT NULL, actualizado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lineas_cotizacion(
 cotizacion_id INTEGER NOT NULL REFERENCES cotizaciones(id), numero INTEGER NOT NULL,
 producto_id TEXT NOT NULL REFERENCES productos(id), nombre TEXT NOT NULL, talla TEXT NOT NULL,
 cantidad INTEGER NOT NULL CHECK(cantidad BETWEEN 1 AND 9999), precio INTEGER CHECK(precio>=0),
 PRIMARY KEY(cotizacion_id,numero));
CREATE TABLE IF NOT EXISTS historial(
 id INTEGER PRIMARY KEY, entidad TEXT NOT NULL, referencia TEXT NOT NULL,
 accion TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '',
 usuario_id INTEGER REFERENCES usuarios(id), creado TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_unidades_producto ON unidades(producto_id,estado);
CREATE INDEX IF NOT EXISTS idx_cotizaciones_estado ON cotizaciones(estado,creado);
CREATE INDEX IF NOT EXISTS idx_historial_entidad ON historial(entidad,referencia,id);
"""


class BaseSQLite:
    def __init__(self, archivo, semilla=None):
        self.archivo = Path(archivo)
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.clave = self._secreto('clave_servidor', 32)
        if len(self.clave) != 32:
            raise RuntimeError('La clave local del servidor está dañada. Recupera una copia antes de iniciar.')
        with closing(self._abrir()) as con:
            con.execute('PRAGMA journal_mode=WAL')
            version = con.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 1):
                raise RuntimeError('La versión de la base de datos no es compatible.')
            con.executescript(ESQUEMA)
            con.execute('PRAGMA user_version=1')
        if semilla:
            self.importar_catalogo(semilla)
        self.archivo_activacion = self.archivo.parent/'activacion_inicial.txt'
        with self.conexion() as con:
            sin_usuarios = not con.execute('SELECT 1 FROM usuarios LIMIT 1').fetchone()
        if sin_usuarios:
            self._secreto('activacion_inicial.txt', 24, texto=True)

    def _secreto(self, nombre, longitud, texto=False):
        ruta = self.archivo.parent/nombre
        try:
            descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return ruta.read_bytes()
        valor = secrets.token_urlsafe(longitud).encode('ascii') if texto else secrets.token_bytes(longitud)
        with os.fdopen(descriptor, 'wb') as archivo:
            archivo.write(valor)
        return valor

    def _abrir(self):
        con = sqlite3.connect(self.archivo, timeout=8, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('PRAGMA busy_timeout=8000')
        return con

    @contextmanager
    def conexion(self, escritura=False):
        con = self._abrir()
        try:
            con.execute('BEGIN IMMEDIATE' if escritura else 'BEGIN')
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def importar_catalogo(self, archivo):
        with self.conexion(True) as con:
            if con.execute("SELECT 1 FROM configuracion WHERE clave='catalogo_importado'").fetchone():
                return
            datos = json.loads(Path(archivo).read_text(encoding='utf-8'))
            for r in datos['referencias']:
                con.execute('INSERT INTO productos(id,nombre,coleccion,danza,contenido,actualizado) VALUES(?,?,?,?,?,?)',
                            (r['identificador_local'], r['nombre'], r['coleccion'], r.get('danza'), json.dumps(r, ensure_ascii=False), ahora()))
            con.execute("INSERT INTO configuracion VALUES('catalogo_importado',?)", (ahora(),))

    def respaldo(self, destino):
        destino = Path(destino).resolve()
        if destino == self.archivo.resolve() or destino.exists():
            raise ValueError('Elige un archivo nuevo para la copia de seguridad.')
        destino.parent.mkdir(parents=True, exist_ok=True)
        con = self._abrir()
        copia = sqlite3.connect(destino)
        try:
            con.backup(copia)
        finally:
            copia.close()
            con.close()
        return destino


def registrar(con, entidad, referencia, accion, usuario_id=None, detalle=''):
    con.execute('INSERT INTO historial(entidad,referencia,accion,usuario_id,detalle,creado) VALUES(?,?,?,?,?,?)',
                (entidad, str(referencia), accion, usuario_id, detalle, ahora()))
