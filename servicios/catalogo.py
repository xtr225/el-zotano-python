"""Búsqueda y preparación del catálogo, independiente de HTTP y HTML."""
import re
import unicodedata
from dataclasses import asdict
from modelos.contratos import RepositorioReferencias
from servicios.errores import NoEncontrado


def normalizar(texto: str) -> str:
    valor = ''.join(c for c in unicodedata.normalize('NFD', texto.casefold()) if not unicodedata.combining(c))
    return valor.replace('folclor', 'folklor')


class ServicioCatalogo:
    def __init__(self, repositorio: RepositorioReferencias, danzas):
        self.repositorio = repositorio
        self.danzas = danzas

    def filtros(self, datos):
        buscar = datos.get('buscar', '').strip()
        coleccion = datos.get('coleccion', 'todas')
        orden = datos.get('orden', 'original')
        categoria = datos.get('categoria', 'todas')
        if len(buscar) > 120 or coleccion not in {'todas', 'estrenos', 'general'} or orden not in {'original', 'nombre'}:
            raise ValueError('Revisa el texto de búsqueda, la colección y el orden seleccionados.')
        if categoria not in {'todas', 'sin-clasificar', *(d.slug for d in self.danzas.listar())}:
            raise ValueError('Selecciona una danza válida.')
        return buscar, coleccion, orden, categoria

    def buscar(self, texto='', coleccion='todas', orden='original', categoria='todas'):
        palabras = normalizar(texto).split()
        resultados = [r for r in self.repositorio.listar() if
            (coleccion == 'todas' or r.coleccion == coleccion) and
            (categoria == 'todas' or r.danza == categoria or (categoria == 'sin-clasificar' and not r.danza)) and
            all(p in re.findall(r'\d+', r.nombre) if p.isdigit() else p in normalizar(f'{r.nombre} {r.identificador_local} {r.danza or ""} {r.personaje} {r.descripcion}') for p in palabras)]
        if orden == 'nombre':
            resultados.sort(key=lambda r: tuple(int(p) if p.isdigit() else p for p in re.split(r'(\d+)', normalizar(r.nombre))))
        return tuple(resultados)

    def preparar(self, datos):
        filtros = self.filtros(datos)
        slug = datos.get('danza', '')
        danza = self.danzas.obtener(slug) if slug else None
        if slug and danza is None:
            raise NoEncontrado('No encontramos esa danza.')
        categorias = {'todas': 'Todas las danzas'}
        todas = self.repositorio.listar()
        for d in self.danzas.listar():
            total = sum(r.danza == d.slug for r in todas)
            if total or filtros[3] == d.slug:
                categorias[d.slug] = f'{d.nombre} ({total})'
        pendientes = sum(not r.danza for r in todas)
        if pendientes:
            categorias['sin-clasificar'] = f'Por identificar ({pendientes})'
        return {'filtros': filtros, 'slug': slug, 'danza': danza, 'categorias': categorias,
                'referencias': self.buscar(*filtros), 'total': len(todas), 'danzas': self.danzas.listar()}

    def exportar(self, datos):
        referencias = self.buscar(*self.filtros(datos))
        return {'estado': 'pendiente_de_validacion', 'es_inventario': False,
                'total': len(referencias), 'total_catalogo': len(self.repositorio.listar()),
                'referencias': [asdict(r) for r in referencias]}

    def obtener(self, identificador):
        referencia = self.repositorio.obtener(identificador)
        if referencia is None:
            raise NoEncontrado('No encontramos ese modelo.')
        return referencia
