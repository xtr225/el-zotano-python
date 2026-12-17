"""Coordina los casos de uso del catálogo y su representación HTML/JSON."""
from controladores.respuestas import Respuesta


class ControladorCatalogo:
    def __init__(self, servicio, vistas):
        self.servicio = servicio
        self.vistas = vistas

    def listar(self, datos):
        contexto = self.servicio.preparar(datos)
        titulo = f'{contexto["danza"].nombre} · Catálogo' if contexto['danza'] else 'Catálogo'
        return Respuesta(self.vistas.pagina(titulo, self.vistas.catalogo(contexto), contexto['danza'], ruta='/catalogo'))

    def ficha(self, identificador):
        r = self.servicio.obtener(identificador)
        return Respuesta(self.vistas.pagina(r.nombre, self.vistas.ficha_referencia(r), ruta=f'/trajes/{r.identificador_local}',
                         descripcion=f'Consulta {r.nombre} de Bordados El Zótano en Puno. Revisa el diseño y prepara una cotización con tallas, cantidades y fechas.', imagen=r.imagen))

    def api(self, datos):
        return Respuesta.json(self.servicio.exportar(datos))
