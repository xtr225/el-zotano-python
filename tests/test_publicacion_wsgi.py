"""Publicación HTTPS y contrato WSGI con SQLite temporal y sin frameworks."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from aplicacion import Aplicacion, crear_aplicacion_desde_entorno
from wsgi import AplicacionWSGI
from servicios.publicacion import ServicioPublicacion
from despliegue.comprobar import comprobar


class PublicacionWSGITest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Aplicacion(RAIZ, Path(self.tmp.name)/'datos',
                              configuracion_publicacion={'url_publica':'https://ejemplo.test','indexar':True},
                              cookie_segura=True)
        self.wsgi = validator(AplicacionWSGI(self.app,'https://ejemplo.test'))

    def tearDown(self):
        self.tmp.cleanup()

    def pedir(self, ruta='/', metodo='GET', datos=None, esquema='https', host='ejemplo.test', **extra):
        e = {}; setup_testing_defaults(e)
        path, _, query = ruta.partition('?')
        e.update(REQUEST_METHOD=metodo,PATH_INFO=path,QUERY_STRING=query,HTTP_HOST=host,
                 SERVER_NAME='ejemplo.test',SERVER_PORT='443',REMOTE_ADDR='127.0.0.1')
        e['wsgi.url_scheme'] = esquema
        cuerpo = b'' if datos is None else urlencode(datos).encode('utf-8') if isinstance(datos,dict) else datos
        e.update(CONTENT_TYPE='application/x-www-form-urlencoded',CONTENT_LENGTH=str(len(cuerpo)))
        e['wsgi.input'] = io.BytesIO(cuerpo)
        e.update(extra)
        resultado = {}
        def iniciar(estado,cabeceras,exc_info=None):
            resultado.update(estado=int(estado.split()[0]),cabeceras=dict(cabeceras))
        iterable = self.wsgi(e,iniciar)
        try: resultado['cuerpo'] = b''.join(iterable)
        finally:
            if hasattr(iterable,'close'): iterable.close()
        return resultado

    def test_paginas_api_y_salud_respetan_el_contrato_wsgi(self):
        for ruta in ('/','/catalogo','/servicios','/nosotros','/contacto','/cotizar','/asistente','/danzas','/api/catalogo','/salud'):
            with self.subTest(ruta=ruta): self.assertEqual(self.pedir(ruta)['estado'],200)
        self.assertEqual(json.loads(self.pedir('/salud')['cuerpo']),{'estado':'ok'})

    def test_head_y_cache_estatica_no_exponen_archivos_privados(self):
        ruta = '/estaticos/estilos.css'
        normal = self.pedir(ruta)
        head = self.pedir(ruta,'HEAD')
        self.assertEqual(head['cuerpo'],b'')
        self.assertEqual(head['cabeceras']['Content-Length'],str(len(normal['cuerpo'])))
        cache = self.pedir(ruta,HTTP_IF_NONE_MATCH=normal['cabeceras']['ETag'])
        self.assertEqual(cache['estado'],304)
        self.assertEqual(cache['cuerpo'],b'')
        for ruta in ('/.privado/el_zotano.sqlite3','/estaticos/../.privado/clave_servidor','/estaticos/../../aplicacion.py'):
            self.assertEqual(self.pedir(ruta)['estado'],404)

    def test_host_https_y_origen_no_se_confian_a_cabeceras_del_cliente(self):
        self.assertEqual(self.pedir('/admin',host='atacante.test')['estado'],403)
        self.assertEqual(self.pedir('/admin',esquema='http',HTTP_X_FORWARDED_PROTO='https')['estado'],403)
        self.assertEqual(self.pedir('/admin/entrar','POST',{},HTTP_ORIGIN='https://atacante.test')['estado'],403)
        self.assertEqual(self.pedir('/admin/entrar','POST',{},HTTP_SEC_FETCH_SITE='cross-site')['estado'],403)

    def test_formularios_y_chat_rechazan_tamanos_y_formatos_invalidos(self):
        # Estos entornos incumplen WSGI; se comprueba la defensa del adaptador directamente.
        self.wsgi = AplicacionWSGI(self.app,'https://ejemplo.test')
        casos=[({'CONTENT_LENGTH':'17000'},413),({'CONTENT_LENGTH':'no'},400),
               ({'CONTENT_LENGTH':'9'},400),({'HTTP_TRANSFER_ENCODING':'chunked'},400),
               ({'CONTENT_TYPE':'text/plain'},415)]
        for cambios,estado in casos:
            self.assertEqual(self.pedir('/cotizar','POST',b'a=1',**cambios)['estado'],estado)
        self.assertEqual(self.pedir('/cotizar?x=1&x=2')['estado'],400)
        self.assertEqual(self.pedir('/','PUT')['estado'],405)

    def test_chat_sigue_funcionando_mediante_wsgi(self):
        r=self.pedir('/api/chat','POST',json.dumps({'mensaje':'Busco REF-021'}).encode(),CONTENT_TYPE='application/json')
        self.assertEqual(r['estado'],200)
        self.assertEqual(json.loads(r['cuerpo'])['contexto']['referencia'],'ref-021')

    def test_cookies_de_preacceso_y_sesion_son_secure_en_https(self):
        from test_panel import Ocultos, CLAVE
        acceso=self.pedir('/admin/activar')
        cookie=acceso['cabeceras']['Set-Cookie']
        self.assertIn('; Secure',cookie)
        self.assertIn('HttpOnly',cookie)
        primero={'usuario':'dueno','nombre':'Prueba','clave':CLAVE,'confirmar':CLAVE,
                 'codigo':self.app.base.archivo_activacion.read_text(encoding='ascii')}
        self.app.acceso.crear_usuario(primero,primero=True)
        login=self.pedir('/admin/entrar')
        c=login['cabeceras']['Set-Cookie'].split(';')[0]
        lector=Ocultos();lector.feed(login['cuerpo'].decode())
        entrada=self.pedir('/admin/entrar','POST',{'usuario':'dueno','clave':CLAVE,'csrf':lector.valores['csrf']},
                           HTTP_COOKIE=c,HTTP_ORIGIN='https://ejemplo.test')
        self.assertEqual(entrada['estado'],303)
        self.assertIn('; Secure',entrada['cabeceras']['Set-Cookie'])

    def test_canonical_robots_y_sitemap_usados_por_el_dominio_configurado(self):
        html=self.pedir('/catalogo')['cuerpo'].decode()
        self.assertIn('https://ejemplo.test/catalogo',html)
        self.assertIn('Sitemap: https://ejemplo.test/sitemap.xml',self.pedir('/robots.txt')['cuerpo'].decode())
        self.assertIn('https://ejemplo.test/trajes/ref-001',self.pedir('/sitemap.xml')['cuerpo'].decode())

    def test_adapter_local_conserva_restriccion_a_localhost(self):
        self.wsgi=validator(AplicacionWSGI(self.app))
        self.assertEqual(self.pedir(host='localhost:8000',esquema='http',SERVER_PORT='8000')['estado'],200)
        self.assertEqual(self.pedir(host='ejemplo.test',esquema='http',SERVER_PORT='8000')['estado'],403)

    def test_configuracion_desde_entorno_no_modifica_archivos_json(self):
        inicial=(RAIZ/'datos/publicacion.json').read_bytes()
        with patch.dict(os.environ,{'EZ_URL_PUBLICA':'https://otro.test','EZ_DATOS_PRIVADOS':str(Path(self.tmp.name)/'otro'),'EZ_INDEXAR':'1'}):
            app=crear_aplicacion_desde_entorno()
        self.assertEqual(app.publicacion.url_publica(),'https://otro.test')
        self.assertTrue(app.admin.cookie_segura)
        self.assertEqual(app.base.archivo.parent,Path(self.tmp.name)/'otro')
        self.assertEqual((RAIZ/'datos/publicacion.json').read_bytes(),inicial)

    def test_url_publica_rechaza_puertos_invalidos_y_credenciales(self):
        for url in ('https://ejemplo.test:abc','https://ejemplo.test:99999','https://u:p@ejemplo.test','https://ejemplo.test/ruta'):
            self.assertEqual(ServicioPublicacion({'url_publica':url}).url_publica(),'')

    def test_preparacion_linux_exige_datos_persistentes_y_dominio_real(self):
        with tempfile.TemporaryDirectory(dir=RAIZ.parent) as persistente:
            e={'EZ_URL_PUBLICA':'https://ejemplo.test','EZ_DATOS_PRIVADOS':persistente,'EZ_INDEXAR':'0'}
            self.assertTrue(comprobar(e))
            for cambio in ({'EZ_URL_PUBLICA':'https://tu-dominio.example'}, {'EZ_DATOS_PRIVADOS':str(RAIZ)}, {'EZ_INDEXAR':'otro'}):
                with self.assertRaises(ValueError):comprobar({**e,**cambio})


if __name__ == '__main__':
    unittest.main()
