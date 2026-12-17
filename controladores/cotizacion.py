"""Traduce las acciones del formulario a los casos de uso de cotización."""
from controladores.respuestas import Respuesta
from modelos.gestion import Conflicto

class ControladorCotizacion:

    def __init__(self, servicio, vistas, gestion):
        self.servicio, self.vistas, self.gestion = servicio, vistas, gestion

    def iniciar(self, consulta):
        return self.formulario('Preparar cotización', self.servicio.iniciar(consulta))

    def formulario(self, titulo, datos, errores=None, estado=200):
        return Respuesta(self.vistas.pagina(titulo, self.vistas.formulario_cotizar(self.servicio.referencias(), datos, errores), ruta='/cotizar'), estado)

    def procesar(self, ruta, datos):
        if ruta in {'/cotizar/agregar', '/cotizar/quitar'}:
            try:
                quitar = int(datos.get('quitar', '0')) if ruta.endswith('quitar') else None
            except ValueError:
                raise ValueError('Selecciona un modelo válido para quitar.')
            return self.formulario('Modelos de tu cotización', self.servicio.ajustar(datos, quitar))
        if ruta == '/cotizar/editar':
            return self.formulario('Editar consulta', datos)
        solicitud, errores = self.servicio.validar(datos)
        if errores:
            return self.formulario('Revisar consulta', datos, errores, 400)
        if ruta == '/cotizar/descargar':
            return Respuesta(solicitud.mensaje().encode('utf-8'), tipo='text/plain; charset=utf-8', cabeceras={'Content-Disposition': 'attachment; filename="solicitud-el-zotano.txt"'})
        error, estado = '',200
        if ruta == '/cotizar/guardar':
            try:
                identificador = self.gestion.registrar(datos,origen='web')
                registro = self.gestion.obtener(identificador).a_datos()
                return Respuesta(self.vistas.pagina('Consulta registrada', self.vistas.consulta_registrada(registro,solicitud),ruta='/cotizar'))
            except (ValueError,Conflicto) as fallo:
                error, estado = str(fallo),409 if isinstance(fallo,Conflicto) else 400
        return Respuesta(self.vistas.pagina('Consulta preparada', self.vistas.resultado_cotizacion(solicitud,self.gestion.token_publico(solicitud),datos,error), ruta='/cotizar'),estado)
