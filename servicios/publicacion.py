"""Política de indexación y metadatos de la publicación."""
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

class ServicioPublicacion:

    def __init__(self, configuracion):
        self.configuracion = configuracion

    def url_publica(self) -> str:
        valor = self.configuracion.get('url_publica', '').rstrip('/')
        try:
            partes = urlsplit(valor)
            if partes.port is not None and not 1 <= partes.port <= 65535: return ''
        except ValueError:
            return ''
        if partes.scheme != 'https' or not partes.hostname or partes.username or partes.password or partes.path or partes.query or partes.fragment:
            return ''
        return valor

    def indexable(self) -> bool:
        return self.configuracion.get('indexar') is True and bool(self.url_publica())

    def robots(self) -> bytes:
        contenido = 'User-agent: *\nDisallow: /\n'
        if self.indexable():
            contenido = f'User-agent: *\nDisallow: /cotizar\nDisallow: /asistente\nDisallow: /admin\nDisallow: /api/\nSitemap: {self.url_publica()}/sitemap.xml\n'
        return contenido.encode('utf-8')

    def sitemap(self, referencias) -> bytes:
        rutas = ['/', '/catalogo', '/servicios', '/nosotros', '/taller', '/galeria', '/contacto', '/preguntas', '/danzas', '/como-alquilar', *(f'/trajes/{r.identificador_local}' for r in referencias)]
        entradas = ''.join((f'<url><loc>{escape(self.url_publica() + ruta)}</loc></url>' for ruta in rutas))
        return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entradas}</urlset>'.encode('utf-8')
