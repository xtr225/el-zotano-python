"""Entrada WSGI estándar para un servidor de producción, sin frameworks."""
import logging
import os
from http import HTTPStatus
from urllib.parse import urlsplit
from aplicacion import APLICACION
from controladores.respuestas import Respuesta
from infraestructura.http import parametros, recurso_estatico
from servicios.publicacion import ServicioPublicacion


class AplicacionWSGI:
    """Adapta HTTP a los mismos controladores y servicios de la versión local."""
    def __init__(self, aplicacion, origen_publico=''):
        self.aplicacion = aplicacion
        self.origen_publico = origen_publico.rstrip('/')
        if self.origen_publico:
            valido = ServicioPublicacion({'url_publica': self.origen_publico}).url_publica()
            if not valido or not aplicacion.admin.cookie_segura:
                raise ValueError('La publicación necesita una URL HTTPS y cookies seguras.')

    def __call__(self, entorno, iniciar_respuesta):
        try:
            respuesta = self.procesar(entorno)
        except Exception:
            logging.getLogger('el_zotano').exception('No se pudo atender la solicitud WSGI')
            respuesta = Respuesta(b'No se pudo completar la solicitud.', 500, 'text/plain; charset=utf-8')
        cabeceras = [('X-Content-Type-Options', 'nosniff'),
                     ('X-Frame-Options', 'DENY'),
                     ('Referrer-Policy', 'same-origin'),
                     ('Cache-Control', respuesta.cabeceras.get('Cache-Control', 'no-store'))]
        if respuesta.estado not in {204, 304}:
            cabeceras.append(('Content-Type', respuesta.tipo))
            cabeceras.append(('Content-Length', str(len(respuesta.cuerpo))))
        existentes = {k.lower() for k, v in cabeceras}
        if respuesta.estado in {204,304}: existentes |= {'content-type','content-length'}
        cabeceras.extend((k, v) for k, v in respuesta.cabeceras.items() if k.lower() not in existentes)
        iniciar_respuesta(f'{respuesta.estado} {HTTPStatus(respuesta.estado).phrase}', cabeceras)
        return [b'' if entorno.get('REQUEST_METHOD') == 'HEAD' else respuesta.cuerpo]

    def procesar(self, entorno):
        metodo = entorno.get('REQUEST_METHOD', 'GET')
        # PATH_INFO ya fue decodificado por el servidor WSGI. Recuperar UTF-8
        # según PEP 3333 sin aplicar un segundo unquote a la URL.
        try:
            ruta = entorno.get('PATH_INFO', '/').encode('latin-1').decode('utf-8')
        except UnicodeError:
            return self.aplicacion.error(400, 'La dirección no tiene una codificación válida.')
        es_chat = ruta == '/api/chat'
        def error(estado, mensaje):
            return self.aplicacion.error(estado, mensaje, es_chat)
        if '\x00' in ruta or len(ruta) > 2048:
            return error(404, 'Esta dirección no está disponible.')
        host = entorno.get('HTTP_HOST', '')
        if self.origen_publico:
            origen = self.origen_publico
            if host.lower() != urlsplit(origen).netloc.lower():
                return error(403, 'Accede desde el dominio configurado del negocio.')
            if entorno.get('wsgi.url_scheme') != 'https':
                return error(403, 'Accede mediante HTTPS.')
        else:
            puerto = str(entorno.get('SERVER_PORT', '8000'))
            if host not in {f'127.0.0.1:{puerto}', f'localhost:{puerto}'}:
                return error(403, 'Accede desde la dirección local configurada.')
            origen = 'http://' + host
        if metodo not in {'GET', 'HEAD', 'POST'}:
            return Respuesta(b'Metodo no permitido.', 405, 'text/plain; charset=utf-8', {'Allow':'GET, HEAD, POST'})
        cabeceras = {k[5:].replace('_','-').title(): v for k,v in entorno.items() if k.startswith('HTTP_')}
        if metodo == 'POST':
            if cabeceras.get('Origin') not in {None, origen} or cabeceras.get('Sec-Fetch-Site') == 'cross-site':
                return error(403, 'El formulario debe enviarse desde esta página.')
            if cabeceras.get('Transfer-Encoding'):
                return error(400, 'El tamaño de la solicitud no es válido.')
            if ruta not in self.aplicacion.rutas_post:
                return error(404, 'Esta dirección no está disponible.')
            tipo = 'application/json' if es_chat else 'application/x-www-form-urlencoded'
            if entorno.get('CONTENT_TYPE','').split(';',1)[0].strip().lower() != tipo:
                return error(415, 'Utiliza el formato de consulta de esta página.')
            longitud = entorno.get('CONTENT_LENGTH','0') or '0'
            if not longitud.isascii() or not longitud.isdecimal() or len(longitud) > 8:
                return error(400, 'La solicitud no tiene un tamaño válido.')
            longitud = int(longitud)
            if longitud > 16384:
                return error(413, 'La solicitud es demasiado extensa.')
            try:
                contenido = entorno['wsgi.input'].read(longitud)
                if len(contenido) != longitud:
                    raise ValueError
                texto = contenido.decode('utf-8')
                if es_chat:
                    import json
                    datos = json.loads(texto)
                else:
                    datos = parametros(texto)
                if not isinstance(datos, dict):
                    raise ValueError
            except (ValueError, UnicodeError):
                return error(400, 'No se pudieron leer los campos del formulario.')
            return self.aplicacion.atender('POST', ruta, datos=datos, cabeceras=cabeceras,
                                          remoto=entorno.get('REMOTE_ADDR','local'))
        consulta = entorno.get('QUERY_STRING','')
        if len(consulta) > 8192:
            return error(400, 'La dirección contiene demasiados parámetros.')
        try:
            consulta = parametros(consulta)
        except ValueError:
            return error(400, 'La dirección contiene parámetros no válidos.')
        if ruta.startswith('/estaticos/'):
            return recurso_estatico(self.aplicacion, ruta, cabeceras.get('If-None-Match'))
        return self.aplicacion.atender('GET', ruta, consulta, cabeceras=cabeceras,
                                      remoto=entorno.get('REMOTE_ADDR','local'))


application = AplicacionWSGI(APLICACION, os.environ.get('EZ_URL_PUBLICA',''))
