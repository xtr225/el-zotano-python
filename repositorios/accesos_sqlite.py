"""Persistencia de usuarios, sesiones revocables e intentos de acceso."""
import sqlite3
from modelos.gestion import Conflicto, NoEncontrado
from modelos.usuario import Usuario, Sesion
from repositorios.base_sqlite import ahora, registrar


class RepositorioAccesos:
    def __init__(self, base):
        self.base = base

    def hay_usuarios(self):
        with self.base.conexion() as con:
            return bool(con.execute('SELECT 1 FROM usuarios LIMIT 1').fetchone())

    @staticmethod
    def _usuario(fila):
        return Usuario(usuario=fila['usuario'], nombre=fila['nombre'], rol=fila['rol'], activo=bool(fila['activo']), id=fila['id'])

    def credenciales(self, nombre: str) -> tuple[Usuario, str] | None:
        with self.base.conexion() as con:
            fila = con.execute('SELECT * FROM usuarios WHERE usuario=? COLLATE NOCASE', (nombre,)).fetchone()
            return (self._usuario(fila), fila['clave_hash']) if fila else None

    def usuario(self, nombre):
        """Compatibilidad privada con la API previa de autenticación."""
        datos = self.credenciales(nombre)
        return {**datos[0].a_datos(), 'clave_hash': datos[1]} if datos else None

    def usuarios(self) -> tuple[Usuario, ...]:
        with self.base.conexion() as con:
            return tuple(self._usuario(f) for f in con.execute('SELECT id,usuario,nombre,rol,activo FROM usuarios ORDER BY id'))

    def listar(self):
        return [u.a_datos() for u in self.usuarios()]

    def crear(self, usuario, nombre, clave_hash, rol, autor=None, primero=False):
        return self.crear_entidad(Usuario(usuario, nombre, rol), clave_hash, autor, primero)

    def crear_entidad(self, entidad: Usuario, clave_hash: str, autor=None, primero=False) -> int:
        if entidad.id is not None or not entidad.activo or (primero and entidad.rol != 'administrador'):
            raise ValueError('El nuevo acceso debe estar activo y el primero debe ser administrador.')
        usuario, nombre, rol = entidad.usuario, entidad.nombre, entidad.rol
        try:
            with self.base.conexion(True) as con:
                if primero and con.execute('SELECT 1 FROM usuarios LIMIT 1').fetchone():
                    raise Conflicto('El panel ya fue activado. Utiliza el inicio de sesión.')
                nuevo = con.execute('INSERT INTO usuarios(usuario,nombre,clave_hash,rol,creado) VALUES(?,?,?,?,?)',
                                    (usuario, nombre, clave_hash, rol, ahora())).lastrowid
                registrar(con, 'usuario', nuevo, 'creado', autor, rol)
                return nuevo
        except sqlite3.IntegrityError:
            raise ValueError('Ese nombre de usuario ya está registrado.') from None

    def estado(self, identificador, activo, autor):
        with self.base.conexion(True) as con:
            fila = con.execute('SELECT * FROM usuarios WHERE id=?', (identificador,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos ese usuario.')
            usuario = self._usuario(fila).cambiar_actividad(activo)
            if not usuario.activo and fila['rol'] == 'administrador' and fila['activo']:
                total = con.execute("SELECT COUNT(*) FROM usuarios WHERE rol='administrador' AND activo=1").fetchone()[0]
                if total <= 1:
                    raise ValueError('Debe permanecer al menos un administrador activo.')
            con.execute('UPDATE usuarios SET activo=? WHERE id=?', (int(usuario.activo), identificador))
            con.execute('DELETE FROM sesiones WHERE usuario_id=?', (identificador,))
            registrar(con, 'usuario', identificador, 'activado' if activo else 'desactivado', autor)

    def cambiar_clave(self, usuario, clave_hash):
        with self.base.conexion(True) as con:
            fila = con.execute('SELECT id FROM usuarios WHERE usuario=? COLLATE NOCASE', (usuario,)).fetchone()
            if not fila:
                raise NoEncontrado('No encontramos ese usuario.')
            con.execute('UPDATE usuarios SET clave_hash=? WHERE id=?', (clave_hash, fila['id']))
            con.execute('DELETE FROM sesiones WHERE usuario_id=?', (fila['id'],))
            registrar(con, 'usuario', fila['id'], 'clave_restablecida')

    def obtener_sesion(self, token_hash: str) -> tuple[Sesion, Usuario] | None:
        with self.base.conexion() as con:
            fila = con.execute('SELECT u.id,u.usuario,u.nombre,u.rol,u.activo,s.token_hash,s.usuario_id,s.expira,s.creado FROM sesiones s JOIN usuarios u ON u.id=s.usuario_id WHERE s.token_hash=?', (token_hash,)).fetchone()
            if not fila:
                return None
            sesion = Sesion(fila['token_hash'], fila['usuario_id'], fila['expira'], fila['creado'])
            return sesion, self._usuario(fila)

    def sesion(self, token_hash, momento):
        datos = self.obtener_sesion(token_hash)
        return datos[1].a_datos() if datos and datos[0].esta_vigente(momento) and datos[1].activo else None

    def abrir_sesion(self, token_hash, usuario_id, momento, duracion):
        self.guardar_sesion(Sesion(token_hash, usuario_id, momento + duracion, momento))

    def guardar_sesion(self, sesion: Sesion) -> None:
        with self.base.conexion(True) as con:
            # Revalidar usuario activo en la misma transacción que crea la sesión.
            fila = con.execute('SELECT activo FROM usuarios WHERE id=?', (sesion.usuario_id,)).fetchone()
            if not fila or not fila['activo']:
                from modelos.gestion import AccesoDenegado
                raise AccesoDenegado('Usuario o contraseña incorrectos.')
            con.execute('DELETE FROM sesiones WHERE expira<=?', (sesion.creado,))
            con.execute('INSERT INTO sesiones VALUES(?,?,?,?)', (sesion.token_hash, sesion.usuario_id, sesion.expira, sesion.creado))
            registrar(con, 'usuario', sesion.usuario_id, 'inicio_sesion', sesion.usuario_id)

    def cerrar_sesion(self, token_hash):
        with self.base.conexion(True) as con:
            con.execute('DELETE FROM sesiones WHERE token_hash=?', (token_hash,))

    def intentos(self, clave, momento, fallo=False, limpiar=False):
        with self.base.conexion(True) as con:
            con.execute('DELETE FROM intentos_login WHERE hasta<=?', (momento,))
            if limpiar:
                con.execute('DELETE FROM intentos_login WHERE clave=?', (clave,))
                return 0
            fila = con.execute('SELECT fallos FROM intentos_login WHERE clave=?', (clave,)).fetchone()
            if fallo:
                con.execute('INSERT INTO intentos_login VALUES(?,1,?) ON CONFLICT(clave) DO UPDATE SET fallos=fallos+1', (clave, momento + 900))
            return fila['fallos'] if fila else 0
