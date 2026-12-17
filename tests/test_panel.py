"""Acceso, permisos, transacciones, importes y persistencia con bases aisladas."""
import json
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from pathlib import Path
from threading import Thread

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aplicacion import Aplicacion
from infraestructura.http import crear_servidor
from modelos.gestion import Conflicto
from servicios.acceso import derivar_clave, comprobar_clave
from servicios.gestion import importe
from test_servidor import ServidorTest as _Base

RAIZ = Path(__file__).resolve().parents[1]
CLAVE = 'Prueba-local-2026!'


class Ocultos(HTMLParser):
    def __init__(self):
        super().__init__(); self.valores = {}
    def handle_starttag(self,tag,attrs):
        datos = dict(attrs)
        if tag=='input' and datos.get('type')=='hidden': self.valores[datos['name']] = datos.get('value','')


class PanelTest(unittest.TestCase):
    consulta_valida = _Base.consulta_valida

    @classmethod
    def setUpClass(cls):
        cls.tmp_clase = tempfile.TemporaryDirectory()
        app = Aplicacion(RAIZ,Path(cls.tmp_clase.name)/'inicio')
        cls.servidor = crear_servidor(0,app)
        cls.hilo = Thread(target=cls.servidor.serve_forever,daemon=True); cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown(); cls.servidor.server_close(); cls.hilo.join(3); cls.tmp_clase.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Aplicacion(RAIZ,Path(self.tmp.name)/'privado')
        self.servidor.RequestHandlerClass.aplicacion = self.app
        self.cookies = {}

    def tearDown(self):
        self.tmp.cleanup()

    def pedir(self,ruta,metodo='GET',datos=None,cabeceras=None):
        from urllib.parse import urlencode
        conexion = HTTPConnection('127.0.0.1',self.servidor.server_port,timeout=8)
        headers = dict(cabeceras or {})
        if self.cookies and 'Cookie' not in headers: headers['Cookie'] = '; '.join(f'{k}={v}' for k,v in self.cookies.items())
        if isinstance(datos,dict):
            datos = urlencode(datos).encode('utf-8'); headers.setdefault('Content-Type','application/x-www-form-urlencoded')
        try:
            conexion.request(metodo,ruta,body=datos,headers=headers)
            r = conexion.getresponse(); h = dict(r.getheaders()); cuerpo = r.read()
            if h.get('Set-Cookie'):
                cookie = SimpleCookie(); cookie.load(h['Set-Cookie'])
                for k,v in cookie.items():
                    if v['max-age']=='0': self.cookies.pop(k,None)
                    else: self.cookies[k]=v.value
            return r.status,h,cuerpo
        finally: conexion.close()

    def campos(self,ruta):
        estado,_,cuerpo = self.pedir(ruta)
        self.assertEqual(estado,200,cuerpo[:200])
        lector=Ocultos(); lector.feed(cuerpo.decode()); return lector.valores

    def crear_usuario(self,usuario='propietario',rol='administrador'):
        primero = not self.app.acceso.repositorio.hay_usuarios()
        datos={'usuario':usuario,'nombre':'Personal de prueba','rol':rol,'clave':CLAVE,'confirmar':CLAVE}
        if primero: datos['codigo']=self.app.base.archivo_activacion.read_text(encoding='ascii')
        return self.app.acceso.crear_usuario(datos,primero=primero)

    def entrar(self,usuario='propietario',crear=True):
        if crear and not self.app.acceso.repositorio.usuario(usuario): self.crear_usuario(usuario)
        valores=self.campos('/admin/entrar')
        estado,_,_=self.pedir('/admin/entrar','POST',{'csrf':valores['csrf'],'usuario':usuario,'clave':CLAVE})
        self.assertEqual(estado,303)
        return self.campos('/admin/productos')['csrf']

    def producto(self):
        p=self.app.referencias.obtener_admin('ref-001')
        for c in ('piezas','accesorios','colores','galeria'): p[c]='\n'.join(p[c])
        p['danza'] = p.get('danza') or ''
        p['identificador']='ref-001'; p['activo']='1'
        return p

    def solicitud(self):
        datos=self.consulta_valida()
        datos.update(contacto='Contacto de prueba',telefono='900000001',correo='prueba@example.test')
        return datos

    def registrar_cotizacion(self,csrf):
        campos=self.campos('/admin/cotizaciones/nueva')
        datos={**self.solicitud(),**campos,'csrf':csrf,'lineas':'2','referencia_2':'ref-001','talla_2':'L','cantidad_2':'3'}
        estado,h,cuerpo=self.pedir('/admin/cotizaciones/crear','POST',datos)
        self.assertEqual(estado,303,cuerpo.decode()[:300])
        return int(h['Location'].split('id=')[1].split('&')[0]),datos

    def test_importacion_idempotente_y_persistencia_de_ediciones(self):
        self.assertEqual(len(self.app.referencias.listar()),21)
        self.assertEqual(self.app.repositorio_gestion.inventario(),[])
        self.assertEqual(self.app.repositorio_gestion.cotizaciones(),[])
        autor=self.crear_usuario()
        datos=self.producto(); datos['nombre']='Nombre confirmado de prueba'
        self.app.gestion_productos.guardar(datos,autor,'ref-001')
        nueva=Aplicacion(RAIZ,self.app.base.archivo.parent)
        self.assertEqual(len(nueva.referencias.listar()),21)
        self.assertEqual(nueva.referencias.obtener('ref-001').nombre,datos['nombre'])

    def test_activacion_requiere_codigo_y_se_cierra_al_crear_la_cuenta(self):
        self.assertEqual(self.pedir('/admin')[1]['Location'],'/admin/activar')
        datos=self.campos('/admin/activar')
        datos.update(usuario='dueno',nombre='Propietario de prueba',clave=CLAVE,confirmar=CLAVE,codigo='incorrecto')
        self.assertEqual(self.pedir('/admin/activar','POST',datos)[0],403)
        self.assertFalse(self.app.acceso.repositorio.hay_usuarios())
        datos['codigo']=self.app.base.archivo_activacion.read_text(encoding='ascii')
        self.assertEqual(self.pedir('/admin/activar','POST',datos)[0],303)
        self.assertFalse(self.app.base.archivo_activacion.exists())
        self.assertEqual(self.pedir('/admin/activar')[1]['Location'],'/admin/entrar')
        self.assertEqual(self.app.acceso.repositorio.usuario('dueno')['rol'],'administrador')

    def test_contrasenas_tienen_sal_y_no_se_guardan_en_texto_plano(self):
        uno,dos=derivar_clave(CLAVE),derivar_clave(CLAVE)
        self.assertNotEqual(uno,dos)
        self.assertTrue(comprobar_clave(CLAVE,uno)); self.assertFalse(comprobar_clave('otra-clave',uno))
        self.crear_usuario(); fila=self.app.acceso.repositorio.usuario('propietario')
        self.assertNotIn(CLAVE,fila['clave_hash']); self.assertTrue(fila['clave_hash'].startswith('pbkdf2_sha256$600000$'))

    def test_login_csrf_cookie_y_cierre_revocan_la_sesion(self):
        self.crear_usuario()
        self.assertEqual(self.pedir('/admin/entrar','POST',{'usuario':'propietario','clave':CLAVE})[0],403)
        csrf=self.entrar(crear=False)
        token=self.cookies['ez_sesion']; self.assertIsNotNone(self.app.acceso.sesion(token))
        self.assertEqual(self.pedir('/admin/salir','POST',{'csrf':'invalido'})[0],403)
        self.assertEqual(self.pedir('/admin/salir','POST',{'csrf':csrf})[0],303)
        self.assertIsNone(self.app.acceso.sesion(token))
        self.assertEqual(self.pedir('/admin/productos')[0],303)

    def test_login_limita_intentos_y_rechaza_inyeccion_sql(self):
        self.crear_usuario(); csrf=self.campos('/admin/entrar')['csrf']
        self.assertEqual(self.pedir('/admin/entrar','POST',{'csrf':csrf,'usuario':"' OR 1=1 --",'clave':CLAVE})[0],401)
        for _ in range(5): self.assertEqual(self.pedir('/admin/entrar','POST',{'csrf':csrf,'usuario':'propietario','clave':'clave-incorrecta'})[0],401)
        self.assertEqual(self.pedir('/admin/entrar','POST',{'csrf':csrf,'usuario':'propietario','clave':CLAVE})[0],429)

    def test_sesion_expira_y_no_se_reutiliza_tras_cambiar_clave(self):
        self.entrar(); token=self.cookies['ez_sesion']
        self.app.acceso.reloj=lambda:time.time()+28801
        self.assertIsNone(self.app.acceso.sesion(token))
        self.app.acceso.reloj=time.time
        self.app.acceso.repositorio.cambiar_clave('propietario',derivar_clave('Otra-clave-de-prueba!'))
        self.assertIsNone(self.app.acceso.sesion(token))

    def test_host_origen_y_archivos_privados_estan_protegidos(self):
        csrf=self.entrar()
        self.assertEqual(self.pedir('/admin',cabeceras={'Host':'atacante.test'})[0],403)
        self.assertEqual(self.pedir('/admin/salir','POST',{'csrf':csrf},{'Origin':'https://otro.test'})[0],403)
        for ruta in ('/.privado/el_zotano.sqlite3','/.privado/clave_servidor','/.privado/activacion_inicial.txt','/estaticos/../.privado/el_zotano.sqlite3','/admin/datos.sqlite3'):
            self.assertEqual(self.pedir(ruta)[0],404)
        h=self.pedir('/admin')[1]
        self.assertEqual(h['Cache-Control'],'no-store'); self.assertIn('noindex',h['X-Robots-Tag']); self.assertEqual(h['X-Frame-Options'],'DENY')
        self.assertEqual(h['Referrer-Policy'],'same-origin')

    def test_permisos_de_ventas_y_almacen_se_validan_en_servidor(self):
        self.crear_usuario(); self.crear_usuario('ventas','ventas'); self.crear_usuario('almacen','almacen')
        csrf=self.entrar('ventas',False)
        self.assertEqual(self.pedir('/admin/productos')[0],200)
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',{**self.producto(),'csrf':csrf,'rol':'administrador'})[0],403)
        self.assertEqual(self.pedir('/admin/usuarios')[0],403)
        self.cookies={}; csrf=self.entrar('almacen',False)
        self.assertEqual(self.pedir('/admin/inventario/nueva')[0],200)
        self.assertEqual(self.pedir('/admin/cotizaciones')[0],403)
        self.assertEqual(self.pedir('/admin/cotizaciones/crear','POST',{'csrf':csrf})[0],403)

    def test_productos_editar_publicar_archivar_y_control_de_version(self):
        csrf=self.entrar(); datos={**self.producto(),'csrf':csrf,'nombre':'Traje de prueba','danza':'diablada','ofrece_alquiler':'1'}
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],303)
        self.assertEqual(self.app.referencias.obtener('ref-001').nombre,'Traje de prueba')
        respuesta=json.loads(self.pedir('/api/catalogo?categoria=diablada')[2]); self.assertEqual(respuesta['total'],1)
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],409)
        datos['version']='2'; datos.pop('activo')
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],303)
        self.assertIsNone(self.app.referencias.obtener('ref-001'))
        self.assertEqual(len(self.app.referencias.listar_admin()),21)

    def test_producto_nuevo_valida_imagen_video_y_escapa_html(self):
        csrf=self.entrar(); datos={**self.producto(),'csrf':csrf,'identificador':'','nombre':'Prueba <script>alert(1)</script>'}
        datos['imagen']='/estaticos/../.privado/clave_servidor'
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],400)
        datos['imagen']='/estaticos/img/catalog/foto1.webp'; datos['video']='javascript:alert(1)'
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],400)
        datos['video']=''
        self.assertEqual(self.pedir('/admin/productos/guardar','POST',datos)[0],303)
        texto=self.pedir('/catalogo')[2].decode()
        self.assertNotIn('<script>alert(1)',texto); self.assertIn('&lt;script&gt;',texto)
        self.assertEqual(len(self.app.referencias.listar()),22)

    def test_inventario_codigos_unicos_estados_e_historial(self):
        csrf=self.entrar()
        datos={'csrf':csrf,'codigo':'QA-001','producto_id':'ref-001','talla':'M','estado':'disponible','notas':'Unidad de prueba'}
        self.assertEqual(self.pedir('/admin/inventario/guardar','POST',datos)[0],303)
        self.assertEqual(self.pedir('/admin/inventario/guardar','POST',datos)[0],400)
        datos.update(id='1',version='1',estado='mantenimiento')
        self.assertEqual(self.pedir('/admin/inventario/guardar','POST',datos)[0],303)
        self.assertEqual(self.app.repositorio_gestion.unidad(1)['estado'],'mantenimiento')
        self.assertEqual(len(self.app.repositorio_gestion.historial('unidad',1)),2)
        self.assertEqual(self.pedir('/admin/inventario/guardar','POST',datos)[0],409)
        datos.update(version='2',estado='inventado')
        self.assertEqual(self.pedir('/admin/inventario/guardar','POST',datos)[0],400)

    def test_dos_cambios_concurrentes_no_sobrescriben_la_misma_unidad(self):
        autor=self.crear_usuario()
        datos={'codigo':'QA-002','producto_id':'ref-001','talla':'L','estado':'disponible','notas':''}
        identificador=self.app.gestion_inventario.guardar(datos,autor)
        def guardar(estado):
            try:
                self.app.gestion_inventario.guardar({**datos,'estado':estado,'version':'1'},autor,identificador); return 'guardado'
            except Conflicto:return 'conflicto'
        with ThreadPoolExecutor(max_workers=2) as grupo: resultados=list(grupo.map(guardar,['alquilado','mantenimiento']))
        self.assertEqual(sorted(resultados),['conflicto','guardado'])

    def test_cotizaciones_precios_exactos_estados_y_descarga_privada(self):
        csrf=self.entrar(); identificador,_=self.registrar_cotizacion(csrf)
        ruta=f'/admin/cotizaciones/ver?id={identificador}'
        datos={'id':identificador,'version':'1','csrf':csrf,'estado':'cotizada','precio_1':'10.25','precio_2':'20.10','costo_entrega':'5','descuento':'3','notas_internas':'Nota solo del personal'}
        self.assertEqual(self.pedir('/admin/cotizaciones/guardar','POST',datos)[0],400)
        datos['estado']='en_revision'; self.assertEqual(self.pedir('/admin/cotizaciones/guardar','POST',datos)[0],303)
        r=self.app.repositorio_gestion.cotizacion(identificador); self.assertEqual(r['total'],8280)
        datos.update(version='2',estado='cotizada'); self.assertEqual(self.pedir('/admin/cotizaciones/guardar','POST',datos)[0],303)
        datos.update(version='3',descuento='9999'); self.assertEqual(self.pedir('/admin/cotizaciones/guardar','POST',datos)[0],400)
        datos.update(descuento='3',estado='aceptada'); self.assertEqual(self.pedir('/admin/cotizaciones/guardar','POST',datos)[0],303)
        estado,_,cuerpo=self.pedir(f'/admin/cotizaciones/descargar?id={identificador}')
        self.assertEqual(estado,200); self.assertIn('S/ 82.80',cuerpo.decode()); self.assertNotIn('Nota solo del personal',cuerpo.decode())
        self.assertEqual(self.app.repositorio_gestion.inventario(),[])
        self.cookies={}; self.assertEqual(self.pedir(ruta)[0],303)

    def test_cotizacion_manual_es_idempotente_y_rechaza_reuso_con_otros_datos(self):
        csrf=self.entrar(); identificador,datos=self.registrar_cotizacion(csrf)
        self.assertEqual(self.pedir('/admin/cotizaciones/crear','POST',datos)[0],303)
        self.assertEqual(len(self.app.repositorio_gestion.cotizaciones()),1)
        datos['contacto']='Otro contacto de prueba'
        self.assertEqual(self.pedir('/admin/cotizaciones/crear','POST',datos)[0],409)

    def test_guardar_consulta_publica_es_explicito_validado_e_idempotente(self):
        datos=self.solicitud()
        estado,_,cuerpo=self.pedir('/cotizar','POST',datos); self.assertEqual(estado,200)
        self.assertEqual(self.app.repositorio_gestion.cotizaciones(),[])
        lector=Ocultos(); lector.feed(cuerpo.decode()); token=lector.valores['token_solicitud']
        datos.update(token_solicitud=token)
        self.assertEqual(self.pedir('/cotizar/guardar','POST',datos)[0],400)
        datos['autorizar']='1'
        self.assertEqual(self.pedir('/cotizar/guardar','POST',datos)[0],200)
        self.assertEqual(self.pedir('/cotizar/guardar','POST',datos)[0],200)
        self.assertEqual(len(self.app.repositorio_gestion.cotizaciones()),1)
        datos['cantidad']='999'
        self.assertEqual(self.pedir('/cotizar/guardar','POST',datos)[0],400)
        self.assertEqual(self.pedir('/admin/cotizaciones/ver?id=1')[0],303)
        self.assertNotIn('Contacto de prueba',self.pedir('/api/catalogo')[2].decode())

    def test_ultimo_administrador_no_se_desactiva_y_las_sesiones_se_revocan(self):
        csrf=self.entrar(); usuario=self.app.acceso.repositorio.usuario('propietario')
        self.assertEqual(self.pedir('/admin/usuarios/estado','POST',{'csrf':csrf,'id':usuario['id'],'activo':'0'})[0],400)
        otro=self.crear_usuario('otra-cuenta','ventas')
        token=self.app.acceso.entrar('otra-cuenta',CLAVE)
        self.app.acceso.repositorio.estado(otro,False,usuario['id'])
        self.assertIsNone(self.app.acceso.sesion(token))

    def test_importes_rechazan_nan_exponentes_negativos_y_mas_decimales(self):
        for valor in ('NaN','Infinity','1e6','-1','1.999','100000000000'):
            with self.subTest(valor=valor):
                with self.assertRaises(ValueError):importe(valor)
        self.assertEqual(importe('12,35'),1235)

    def test_respaldo_sqlite_consistente_y_rechazo_de_sobrescritura(self):
        import sqlite3
        autor=self.crear_usuario()
        self.app.gestion_inventario.guardar({'codigo':'QA-003','producto_id':'ref-001','talla':'S','estado':'disponible','notas':''},autor)
        destino=Path(self.tmp.name)/'copia.sqlite3'
        self.app.base.respaldo(destino)
        con=sqlite3.connect(destino)
        try:
            self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(con.execute('SELECT COUNT(*) FROM unidades').fetchone()[0],1)
        finally:con.close()
        with self.assertRaises(ValueError):self.app.base.respaldo(destino)
        with self.assertRaises(ValueError):self.app.base.respaldo(self.app.base.archivo)

    def test_formularios_rechazan_firmas_unicode_sin_fallar_el_servidor(self):
        csrf=self.campos('/admin/activar')['csrf']
        datos={'csrf':csrf,'usuario':'dueno','nombre':'Prueba','clave':CLAVE,'confirmar':CLAVE,'codigo':'ñ'*32}
        self.assertEqual(self.pedir('/admin/activar','POST',datos)[0],403)
        csrf=self.entrar()
        self.assertEqual(self.pedir('/admin/salir','POST',{'csrf':'ñ'*64})[0],403)
        solicitud,_=self.app.servicio_cotizacion.validar(self.consulta_valida())
        partes=self.app.gestion_cotizaciones.token_publico(solicitud).split('.')
        partes[2]='ñ'*64
        with self.assertRaises(ValueError):self.app.gestion_cotizaciones.validar_token(solicitud,'.'.join(partes))


del _Base

if __name__=='__main__': unittest.main()
