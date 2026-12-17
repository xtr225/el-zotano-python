"""Enlaces y estado de navegación compartidos por las páginas públicas."""
from html import escape


PRINCIPALES = (
    ('/', 'Inicio'), ('/catalogo', 'Catálogo'), ('/servicios', 'Servicios'),
    ('/nosotros', 'Nosotros'), ('/galeria', 'Galería'), ('/contacto', 'Contacto'),
)
SECUNDARIAS = {'/taller': 'Taller y bordados', '/danzas': 'Danzas de Puno',
               '/preguntas': 'Preguntas frecuentes', '/como-alquilar': 'Cómo coordinar tu pedido',
               '/cotizar': 'Mi cotización', '/asistente': 'Asistente'}


def menu_principal(ruta):
    elementos = []
    for destino, nombre in PRINCIPALES:
        actual = ' aria-current="page"' if ruta == destino else ''
        if destino == '/catalogo' and ruta.startswith('/trajes/'):
            actual = ' aria-current="location"'
        if destino == '/nosotros' and ruta == '/taller':
            actual = ' aria-current="location"'
        elementos.append(f'<li><a href="{destino}"{actual}>{nombre}</a></li>')
    return ''.join(elementos)


def migas(ruta, titulo):
    if not ruta or ruta == '/':
        return ''
    padres = '<li><a href="/">Inicio</a></li>'
    if ruta.startswith('/trajes/'):
        padres += '<li><a href="/catalogo">Catálogo</a></li>'
    elif ruta == '/taller':
        padres += '<li><a href="/nosotros">Nosotros</a></li>'
    elif ruta == '/como-alquilar':
        padres += '<li><a href="/servicios">Servicios</a></li>'
    nombre = dict(PRINCIPALES).get(ruta, SECUNDARIAS.get(ruta, titulo))
    return f'<nav class="migas" aria-label="Ruta de navegación"><ol>{padres}<li><span aria-current="page">{escape(nombre)}</span></li></ol></nav>'
