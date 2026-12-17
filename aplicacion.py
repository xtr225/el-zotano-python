"""Composición de dependencias y despacho a los controladores MVC."""
import os
from pathlib import Path
from html import escape
from controladores.respuestas import Respuesta
from controladores.catalogo import ControladorCatalogo
from controladores.cotizacion import ControladorCotizacion
from controladores.contenido import ControladorContenido
from controladores.asistente import ControladorAsistente
from controladores.admin import ControladorAdmin, POST_ADMIN
from repositorios.base_sqlite import BaseSQLite
from repositorios.catalogo_sqlite import RepositorioCatalogoSQLite
from repositorios.gestion_sqlite import RepositorioGestion
from repositorios.accesos_sqlite import RepositorioAccesos
from repositorios.danzas_json import RepositorioDanzas
from repositorios.contenido_json import RepositorioContenido
from servicios.catalogo import ServicioCatalogo
from servicios.cotizacion import ServicioCotizacion
from servicios.publicacion import ServicioPublicacion
from servicios.asistente import ServicioAsistente
from servicios.galeria import ServicioGaleria
from servicios.acceso import ServicioAcceso
from servicios.gestion import ServicioProductos, ServicioInventario, ServicioGestionCotizaciones
from servicios.errores import NoEncontrado
from presentacion.renderizador import Renderizador
from presentacion.admin import VistasAdmin


class Aplicacion:
    rutas_post = {'/cotizar','/cotizar/editar','/cotizar/descargar','/cotizar/agregar','/cotizar/quitar','/api/chat','/asistente'}

    def __init__(self, raiz, directorio_privado=None, entorno='', configuracion_publicacion=None, cookie_segura=False):
        self.raiz = Path(raiz)
        contenido = RepositorioContenido(self.raiz/'datos')
        self.contacto = contenido.leer('configuracion.json')
        self.base = BaseSQLite(Path(directorio_privado or self.raiz/'.privado')/'el_zotano.sqlite3', self.raiz/'datos'/'referencias.json')
        self.referencias = RepositorioCatalogoSQLite(self.base)
        self.danzas = RepositorioDanzas(self.raiz/'datos'/'danzas.json')
        self.servicio_catalogo = ServicioCatalogo(self.referencias,self.danzas)
        self.publicacion = ServicioPublicacion(configuracion_publicacion if configuracion_publicacion is not None else contenido.leer('publicacion.json'))
        self.servicio_asistente = ServicioAsistente(self.servicio_catalogo,self.contacto,contenido.leer('asistente.json'))
        album = contenido.leer('album.json')
        self.vistas = Renderizador(self.raiz/'presentacion'/'plantillas',self.contacto,album,self.publicacion,chat_saludo=self.servicio_asistente.saludo)
        self.catalogo = ControladorCatalogo(self.servicio_catalogo,self.vistas)
        self.servicio_cotizacion = ServicioCotizacion(self.referencias)
        self.acceso = ServicioAcceso(RepositorioAccesos(self.base),self.base.clave,self.base.archivo_activacion)
        self.repositorio_gestion = RepositorioGestion(self.base)
        self.gestion_productos = ServicioProductos(self.referencias,self.danzas,self.raiz)
        self.gestion_inventario = ServicioInventario(self.repositorio_gestion,self.referencias)
        self.gestion_cotizaciones = ServicioGestionCotizaciones(self.repositorio_gestion,self.servicio_cotizacion,self.acceso)
        self.cotizacion = ControladorCotizacion(self.servicio_cotizacion,self.vistas,self.gestion_cotizaciones)
        self.admin = ControladorAdmin(self.acceso,self.gestion_productos,self.gestion_inventario,self.gestion_cotizaciones,VistasAdmin(self.raiz/'presentacion'/'plantillas',self.contacto,entorno),cookie_segura=cookie_segura)
        self.rutas_post = type(self).rutas_post | POST_ADMIN | {'/cotizar/guardar'}
        self.contenido = ControladorContenido(self.vistas,self.publicacion,self.referencias,self.danzas,ServicioGaleria(album))
        self.asistente = ControladorAsistente(self.servicio_asistente,self.vistas)

    def error(self, estado, mensaje, json=False):
        if json:
            return Respuesta.json({'error':mensaje},estado)
        titulo = 'Página no encontrada' if estado == 404 else 'Revisar solicitud'
        cuerpo = f'<section class="seccion"><h1>{titulo}</h1><p>{escape(mensaje)}</p><a href="/catalogo">Volver al catálogo</a></section>'
        return Respuesta(self.vistas.pagina(titulo,cuerpo),estado)

    def atender(self, metodo, ruta, consulta=None, datos=None, cabeceras=None, remoto='local'):
        consulta, datos = consulta or {}, datos or {}
        try:
            if ruta == '/admin' or ruta.startswith('/admin/'):
                return self.admin.atender(metodo,ruta,consulta,datos,cabeceras or {},remoto)
            if metodo == 'POST':
                if ruta.startswith('/cotizar') and ruta in self.rutas_post:
                    return self.cotizacion.procesar(ruta,datos)
                if ruta == '/api/chat':
                    return self.asistente.api(datos)
                if ruta == '/asistente':
                    return self.asistente.pagina(datos)
            elif metodo in {'GET','HEAD'}:
                if ruta == '/salud':
                    with self.base.conexion() as con: con.execute('SELECT 1').fetchone()
                    return Respuesta.json({'estado':'ok'})
                if ruta in {'/','/index.html'}: return self.contenido.inicio()
                if ruta in {'/catalogo','/catalogo.html'}: return self.catalogo.listar(consulta)
                if ruta.startswith('/trajes/'): return self.catalogo.ficha(ruta.removeprefix('/trajes/'))
                if ruta == '/cotizar': return self.cotizacion.iniciar(consulta)
                if ruta in self.contenido.paginas: return self.contenido.pagina(ruta)
                if ruta == '/galeria': return self.contenido.galeria(consulta)
                if ruta == '/danzas': return self.contenido.danzas_puno(consulta)
                if ruta == '/api/catalogo': return self.catalogo.api(consulta)
                if ruta == '/api/danzas': return Respuesta.json(self.danzas.exportar())
                if ruta == '/api/chat': return self.asistente.api()
                if ruta == '/asistente': return self.asistente.pagina()
                if ruta == '/robots.txt': return self.contenido.robots()
                if ruta == '/sitemap.xml': return self.contenido.sitemap()
            return self.error(404,'Esta dirección no está disponible.',ruta.startswith('/api/'))
        except NoEncontrado as error:
            return self.error(404,str(error),ruta.startswith('/api/'))
        except ValueError as error:
            return self.error(400,str(error),ruta.startswith('/api/'))


def crear_aplicacion_desde_entorno():
    url = os.environ.get('EZ_URL_PUBLICA', '').strip().rstrip('/')
    indexar = os.environ.get('EZ_INDEXAR', '0')
    if indexar not in {'0','1'}:
        raise ValueError('EZ_INDEXAR debe ser 0 o 1.')
    configuracion = None
    if url:
        if not ServicioPublicacion({'url_publica':url}).url_publica():
            raise ValueError('EZ_URL_PUBLICA debe contener el origen HTTPS válido del negocio.')
        configuracion = {'url_publica':url, 'indexar':indexar=='1'}
    elif indexar == '1':
        raise ValueError('Configura EZ_URL_PUBLICA antes de activar la indexación.')
    return Aplicacion(Path(__file__).resolve().parent,
                      directorio_privado=os.environ.get('EZ_DATOS_PRIVADOS') or None,
                      configuracion_publicacion=configuracion, cookie_segura=bool(url))


APLICACION = crear_aplicacion_desde_entorno()
