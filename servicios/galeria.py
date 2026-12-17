"""Exploración del álbum según sus etiquetas publicadas, sin inferir inventario."""
from servicios.catalogo import normalizar


class ServicioGaleria:
    def __init__(self, fotografias):
        self.fotografias = tuple(fotografias)

    def preparar(self, datos):
        opciones = {'todas': 'Todas las fotografías'}
        opciones.update({normalizar(f['titulo']).replace(' ', '-'): f['titulo'] for f in self.fotografias})
        tema = datos.get('tema', 'todas')
        if tema not in opciones:
            raise ValueError('Selecciona una categoría de la galería.')
        fotos = tuple(f for f in self.fotografias if tema == 'todas' or normalizar(f['titulo']).replace(' ', '-') == tema)
        return {'fotografias': fotos, 'opciones': opciones, 'tema': tema, 'total': len(self.fotografias)}
