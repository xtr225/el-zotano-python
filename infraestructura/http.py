"""Adaptador HTTP estándar: transporte, límites y entrega de recursos estáticos."""
import hashlib
import json
import mimetypes
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from aplicacion import APLICACION
from controladores.respuestas import Respuesta


def parametros(texto):
    campos = parse_qs(texto,keep_blank_values=True,max_num_fields=100)
    if any(len(v)!=1 for v in campos.values()):
        raise ValueError('Hay campos repetidos en la solicitud.')
    return {k:v[0] for k,v in campos.items()}


def recurso_estatico(aplicacion, ruta, etag_recibido=None):
    publico = (aplicacion.raiz/'estaticos').resolve()
    archivo = (publico/ruta.removeprefix('/estaticos/')).resolve()
    extension = archivo.suffix.lower()
    if not archivo.is_relative_to(publico) or not archivo.is_file() or extension not in {'.css','.js','.webp','.svg','.woff2','.txt'}:
        return aplicacion.error(404,'Este recurso no está disponible.')
    contenido = archivo.read_bytes()
    etag = '"'+hashlib.sha256(contenido).hexdigest()[:24]+'"'
    cache = 'public, max-age=0, must-revalidate' if extension in {'.css','.js'} else 'public, max-age=86400'
    cabeceras = {'ETag':etag,'Cache-Control':cache}
    if etag_recibido == etag:
        return Respuesta(b'',304,cabeceras=cabeceras)
    tipo = {'.js':'text/javascript','.woff2':'font/woff2','.webp':'image/webp','.svg':'image/svg+xml'}.get(extension,mimetypes.guess_type(archivo.name)[0] or 'application/octet-stream')
    if extension in {'.css','.js','.svg','.txt'}: tipo += '; charset=utf-8'
    return Respuesta(contenido,tipo=tipo,cabeceras=cabeceras)


class Manejador(BaseHTTPRequestHandler):
    server_version = 'ElZotanoMVC/2.0'
    aplicacion = APLICACION

    def do_GET(self): self.servir()
    def do_HEAD(self): self.servir(True)

    def origen_local(self, escritura=False):
        host = self.headers.get('Host','')
        permitidos = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if host not in permitidos:
            return False
        origen = self.headers.get('Origin')
        return not escritura or ((not origen or origen == 'http://' + host) and self.headers.get('Sec-Fetch-Site') != 'cross-site')

    def servir(self, solo_cabeceras=False):
        partes = urlsplit(self.path)
        ruta = unquote(partes.path)
        if (ruta == '/admin' or ruta.startswith('/admin/')) and not self.origen_local():
            self.enviar(self.aplicacion.error(403,'Accede al panel desde la dirección local de este servidor.'),solo_cabeceras)
            return
        if '\x00' in ruta:
            self.enviar(self.aplicacion.error(404,'Esta dirección no está disponible.'),solo_cabeceras)
            return
        try:
            consulta = parametros(partes.query)
        except ValueError:
            self.enviar(self.aplicacion.error(400,'La dirección contiene parámetros no válidos.',ruta.startswith('/api/')),solo_cabeceras)
            return
        if ruta.startswith('/estaticos/'):
            respuesta = self.estatico(ruta)
        else:
            respuesta = self.aplicacion.atender('GET',ruta,consulta,cabeceras=self.headers,remoto=self.client_address[0])
        self.enviar(respuesta,solo_cabeceras)

    def estatico(self, ruta):
        return recurso_estatico(self.aplicacion, ruta, self.headers.get('If-None-Match'))

    def do_POST(self):
        ruta = unquote(urlsplit(self.path).path)
        es_chat = ruta == '/api/chat'
        def error(estado,mensaje):
            self.enviar(self.aplicacion.error(estado,mensaje,es_chat))
        if (ruta.startswith('/admin/') or ruta == '/cotizar/guardar') and not self.origen_local(True):
            error(403,'El formulario debe enviarse desde esta página local.'); return
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[])) > 1:
            error(400,'El tamaño de la solicitud no es válido.'); return
        if ruta not in self.aplicacion.rutas_post:
            error(404,'Esta dirección no está disponible.'); return
        tipo = 'application/json' if es_chat else 'application/x-www-form-urlencoded'
        if self.headers.get_content_type() != tipo:
            error(415,'Utiliza el formato de consulta de esta página.'); return
        try:
            longitud = int(self.headers.get('Content-Length','0'))
        except ValueError:
            error(400,'La solicitud no tiene un tamaño válido.'); return
        if longitud < 0 or longitud > 16384:
            error(413,'La solicitud es demasiado extensa. Reduce los detalles.'); return
        try:
            contenido = self.rfile.read(longitud)
            if len(contenido) != longitud: raise ValueError
            texto = contenido.decode('utf-8')
            datos = json.loads(texto) if es_chat else parametros(texto)
            if not isinstance(datos,dict): raise ValueError
        except (UnicodeDecodeError, ValueError):
            error(400,'No se pudieron leer los campos del formulario.'); return
        self.enviar(self.aplicacion.atender('POST',ruta,datos=datos,cabeceras=self.headers,remoto=self.client_address[0]))

    def enviar(self, respuesta, solo_cabeceras=False):
        self.send_response(respuesta.estado)
        if respuesta.estado != 304:
            self.send_header('Content-Type',respuesta.tipo)
            self.send_header('Content-Length',str(len(respuesta.cuerpo)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control',respuesta.cabeceras.get('Cache-Control','no-store'))
        for clave,valor in respuesta.cabeceras.items():
            if clave != 'Cache-Control': self.send_header(clave,valor)
        self.end_headers()
        if not solo_cabeceras and respuesta.estado != 304:
            self.wfile.write(respuesta.cuerpo)


class ServidorLocal(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def crear_servidor(puerto=8000, aplicacion=None):
    manejador = Manejador
    if aplicacion is not None:
        class ManejadorAplicacion(Manejador):
            pass
        ManejadorAplicacion.aplicacion = aplicacion
        manejador = ManejadorAplicacion
    return ServidorLocal(('127.0.0.1',puerto),manejador)
