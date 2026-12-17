"""Chat JSON y alternativa HTML accesible sin JavaScript."""
from controladores.respuestas import Respuesta
import json


class ControladorAsistente:
    def __init__(self, servicio, vistas):
        self.servicio, self.vistas = servicio, vistas

    def api(self, datos=None):
        if datos is None:
            return Respuesta.json({'texto':self.servicio.saludo,'opciones':['Ver modelos','Consultar alquiler','Pedidos para grupos','Hablar con el negocio'],'contexto':{}})
        if not isinstance(datos, dict):
            raise ValueError('Envía una consulta válida.')
        return Respuesta.json(self.servicio.responder(datos.get('mensaje'),datos.get('contexto')))

    def pagina(self, datos=None):
        if datos and isinstance(datos.get('contexto'), str):
            if len(datos['contexto']) > 500:
                raise ValueError('Reinicia la consulta con el asistente.')
            datos = {**datos, 'contexto': json.loads(datos['contexto'])}
        respuesta = self.servicio.responder(datos['mensaje'],datos.get('contexto')) if datos and datos.get('mensaje') else None
        return Respuesta(self.vistas.pagina('Asistente de El Zótano',self.vistas.asistente(respuesta, datos.get('mensaje','') if datos else ''), ruta='/asistente'))
