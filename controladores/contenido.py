"""Páginas editoriales y respuestas de publicación."""
from controladores.respuestas import Respuesta
from servicios.errores import NoEncontrado


class ControladorContenido:
    paginas = {
        '/servicios': ('Servicios', 'servicios.html', 'Consulta alquiler, venta y confección de trajes en Puno. Conoce qué preparar para tu pedido.'),
        '/nosotros': ('Nosotros', 'nosotros.html', 'Conoce el trabajo de Bordados El Zótano y explora nuestro taller en Puno.'),
        '/contacto': ('Contacto', 'contacto.html', 'Dirección, horario y canales de atención de Bordados El Zótano en Puno.'),
        '/preguntas': ('Preguntas frecuentes', 'preguntas.html', 'Resuelve tus dudas sobre modelos, medidas, consultas y coordinación de pedidos.'),
        '/como-alquilar': ('Cómo coordinar tu pedido', 'como_alquilar.html', 'Pasos para consultar alquiler, venta o confección para tu agrupación.'),
        '/taller': ('Taller y bordados en Puno', 'taller.html', 'Explora los bordados y prepara una consulta de confección a medida.'),
    }

    def __init__(self, vistas, publicacion, catalogo, danzas, galeria):
        self.vistas, self.publicacion, self.catalogo, self.danzas = vistas, publicacion, catalogo, danzas
        self.servicio_galeria = galeria

    def inicio(self):
        return Respuesta(self.vistas.pagina('Inicio', self.vistas.inicio(), ruta='/', descripcion='Bordados El Zótano en Puno. Explora trajes folclóricos y consulta alquiler, venta o confección para tu próxima presentación.'))

    def pagina(self, ruta):
        if ruta not in self.paginas:
            raise NoEncontrado('Esta página no está disponible.')
        titulo, archivo, descripcion = self.paginas[ruta]
        return Respuesta(self.vistas.pagina(titulo, self.vistas.contenido_editorial(archivo), ruta=ruta, descripcion=descripcion))

    def galeria(self, consulta):
        contexto = self.servicio_galeria.preparar(consulta)
        return Respuesta(self.vistas.pagina('Galería', self.vistas.galeria(contexto), ruta='/galeria',
                         descripcion='Fotografías de Diablada, Morenada, Kullawada y detalles del álbum de El Zótano.'))

    def danzas_puno(self, consulta):
        slug = consulta.get('danza', '')
        seleccionada = self.danzas.obtener(slug) if slug else None
        if slug and not seleccionada:
            raise NoEncontrado('No encontramos esa danza.')
        titulo = f'{seleccionada.nombre} · Danzas de Puno' if seleccionada else 'Danzas de Puno'
        return Respuesta(self.vistas.pagina(titulo, self.vistas.danzas_puno(self.danzas.listar(), seleccionada),
                         seleccionada, ruta='/danzas', descripcion='Conoce ocho danzas de Puno, sus expresiones culturales y fuentes.'))

    def robots(self):
        return Respuesta(self.publicacion.robots(), tipo='text/plain; charset=utf-8')

    def sitemap(self):
        if not self.publicacion.indexable():
            raise NoEncontrado('La publicación aún no está activa.')
        return Respuesta(self.publicacion.sitemap(self.catalogo.listar()), tipo='application/xml; charset=utf-8')
