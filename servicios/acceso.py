"""Contraseñas derivadas, sesiones opacas y protección de formularios privados."""
import hashlib
import hmac
import re
import secrets
import time
from http.cookies import SimpleCookie, CookieError
from modelos.gestion import AccesoDenegado, LimiteAcceso
from modelos.usuario import Usuario, Sesion
from modelos.contratos_gestion import Accesos

ITERACIONES = 600_000
DURACION = 8 * 60 * 60


def derivar_clave(clave):
    if not isinstance(clave, str) or not 12 <= len(clave) <= 128:
        raise ValueError('Utiliza una contraseña de entre 12 y 128 caracteres.')
    sal = secrets.token_bytes(16)
    resultado = hashlib.pbkdf2_hmac('sha256', clave.encode('utf-8'), sal, ITERACIONES)
    return f'pbkdf2_sha256${ITERACIONES}${sal.hex()}${resultado.hex()}'


def comprobar_clave(clave, registro):
    if not isinstance(clave, str) or len(clave) > 128:
        return False
    try:
        algoritmo, vueltas, sal, esperado = registro.split('$')
        if algoritmo != 'pbkdf2_sha256' or int(vueltas) != ITERACIONES:
            return False
        obtenido = hashlib.pbkdf2_hmac('sha256', clave.encode('utf-8'), bytes.fromhex(sal), int(vueltas)).hex()
        return hmac.compare_digest(obtenido, esperado)
    except (ValueError, TypeError):
        return False


class ServicioAcceso:
    def __init__(self, repositorio: Accesos, clave_servidor: bytes, archivo_activacion, reloj=time.time):
        self.repositorio, self.reloj = repositorio, reloj
        self._clave_servidor, self._archivo_activacion = clave_servidor, archivo_activacion

    def sello(self, texto):
        return hmac.new(self._clave_servidor, texto.encode('utf-8'), hashlib.sha256).hexdigest()

    def preacceso(self):
        valor = f'{int(self.reloj())}.{secrets.token_urlsafe(24)}'
        return valor + '.' + self.sello('preacceso|' + valor)

    def preacceso_valido(self, token):
        try:
            marca, azar, firma = token.split('.')
            return bool(re.fullmatch(r'[A-Za-z0-9_-]{32}', azar)) and bool(re.fullmatch(r'[0-9a-f]{64}',firma)) and 0 <= self.reloj() - int(marca) <= 1800 and hmac.compare_digest(firma, self.sello('preacceso|' + marca + '.' + azar))
        except (ValueError, AttributeError):
            return False

    def csrf(self, token):
        return self.sello('csrf|' + token)

    def validar_csrf(self, token, recibido, previo=False):
        if not token or (previo and not self.preacceso_valido(token)) or not isinstance(recibido, str) or not re.fullmatch(r'[0-9a-f]{64}',recibido) or not hmac.compare_digest(self.csrf(token), recibido):
            raise AccesoDenegado('El formulario caducó o no es válido. Recarga la página y vuelve a intentarlo.')

    @staticmethod
    def cookie(cabeceras, nombre):
        try:
            cookies = SimpleCookie()
            cookies.load(cabeceras.get('Cookie', ''))
            return cookies[nombre].value if nombre in cookies else ''
        except CookieError:
            return ''

    def sesion(self, token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}', token or ''):
            return None
        datos = self.repositorio.obtener_sesion(hashlib.sha256(token.encode()).hexdigest())
        if datos:
            sesion, usuario = datos
            if sesion.esta_vigente(int(self.reloj())) and usuario.activo:
                return usuario
        return None

    def entrar(self, usuario, clave, remoto='local'):
        usuario = str(usuario).strip().lower()
        llave = hashlib.sha256((remoto + '|' + usuario[:60]).encode()).hexdigest()
        momento = int(self.reloj())
        if self.repositorio.intentos(llave, momento) >= 5:
            raise LimiteAcceso('Demasiados intentos. Espera 15 minutos antes de volver a intentarlo.')
        credenciales = self.repositorio.credenciales(usuario)
        persona = credenciales[0] if credenciales else None
        if credenciales:
            valida = comprobar_clave(clave, credenciales[1])
        else:
            hashlib.pbkdf2_hmac('sha256', str(clave)[:128].encode(), bytes(16), ITERACIONES)
            valida = False
        if not persona or not persona.activo or not valida:
            self.repositorio.intentos(llave, momento, fallo=True)
            raise AccesoDenegado('Usuario o contraseña incorrectos.')
        self.repositorio.intentos(llave, momento, limpiar=True)
        token = secrets.token_urlsafe(32)
        self.repositorio.guardar_sesion(Sesion(hashlib.sha256(token.encode()).hexdigest(), persona.id, momento + DURACION, momento))
        return token

    def salir(self, token):
        self.repositorio.cerrar_sesion(hashlib.sha256(token.encode()).hexdigest())

    def crear_usuario(self, datos, autor=None, primero=False):
        usuario = str(datos.get('usuario', '')).strip().lower()
        nombre = str(datos.get('nombre', '')).strip()
        rol = 'administrador' if primero else datos.get('rol', '')
        persona = Usuario(usuario, nombre, rol)
        if datos.get('clave') != datos.get('confirmar'):
            raise ValueError('Las contraseñas no coinciden.')
        if primero:
            llave = 'activacion_inicial'
            momento = int(self.reloj())
            if self.repositorio.intentos(llave, momento) >= 5:
                raise LimiteAcceso('Demasiados intentos de activación. Espera 15 minutos.')
            ruta = self._archivo_activacion
            esperado = ruta.read_text(encoding='ascii').strip() if ruta.exists() else ''
            recibido = str(datos.get('codigo', '')).strip()
            if not esperado or not re.fullmatch(r'[A-Za-z0-9_-]{32}',recibido) or not hmac.compare_digest(esperado, recibido):
                self.repositorio.intentos(llave, momento, fallo=True)
                raise AccesoDenegado('El código de activación no es válido.')
        clave_hash = derivar_clave(datos.get('clave', ''))
        nuevo = self.repositorio.crear_entidad(persona, clave_hash, autor, primero)
        if primero:
            self._archivo_activacion.unlink(missing_ok=True)
        return nuevo

    @staticmethod
    def permitir(usuario, permiso):
        if not usuario.tiene_permiso(permiso):
            raise AccesoDenegado('Tu rol no tiene permiso para realizar esta acción.')

    def hay_usuarios(self):
        return self.repositorio.hay_usuarios()

    def listar_personal(self):
        return [u.a_datos() for u in self.repositorio.usuarios()]

    def cambiar_estado(self, identificador, activo, autor):
        self.repositorio.estado(identificador, activo, autor)
