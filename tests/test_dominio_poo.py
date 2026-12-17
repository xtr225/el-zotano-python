"""Reglas de dominio sin servidor y contratos SQLite sobre datos desechables."""
import ast
import json
import sys
import tempfile
import unittest
from dataclasses import FrozenInstanceError, asdict, replace
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from modelos.catalogo import ReferenciaCatalogo
from modelos.producto import Producto
from modelos.inventario import UnidadInventario
from modelos.usuario import Usuario, Sesion
from modelos.cotizacion import Cotizacion, LineaCotizacion, ModeloCotizado, SolicitudCotizacion
from modelos.gestion import Conflicto, TRANSICIONES, AccesoDenegado
from repositorios.base_sqlite import BaseSQLite, ahora
from repositorios.catalogo_sqlite import RepositorioCatalogoSQLite
from repositorios.gestion_sqlite import RepositorioGestion
from repositorios.accesos_sqlite import RepositorioAccesos
from servicios.gestion import ServicioInventario
from servicios.acceso import ServicioAcceso


def solicitud():
    return SolicitudCotizacion((ModeloCotizado('ref-001','Estreno 1','M',2,''),
                                ModeloCotizado('ref-002','Estreno 2','L',3,'')),
                               'venta','','','','Puno','tienda','','')


def cotizacion():
    return Cotizacion.registrar(solicitud(), 'Cliente ficticio', '900000001')


class DominioTest(unittest.TestCase):
    def test_producto_conserva_identidad_y_no_modifica_la_ficha_original(self):
        ficha = ReferenciaCatalogo('ref-001', 'Traje', 'general', piezas=['Capa'])
        producto = Producto(ficha)
        self.assertEqual(producto.ficha.piezas, ('Capa',))
        self.assertTrue(producto.activo)
        self.assertFalse(producto.archivar().activo)
        self.assertTrue(producto.archivar().publicar().activo)
        with self.assertRaises(ValueError):
            producto.actualizar_ficha(replace(ficha, identificador_local='ref-002'))
        with self.assertRaises(FrozenInstanceError):
            producto.activo = False

    def test_unidad_normaliza_codigo_y_rechaza_estados_y_versiones_invalidos(self):
        unidad = UnidadInventario(' qa-001 ', 'ref-001', 'M')
        self.assertEqual(unidad.codigo, 'QA-001')
        self.assertEqual(unidad.cambiar_estado('mantenimiento').estado, 'mantenimiento')
        self.assertEqual(unidad.estado, 'disponible')
        for cambios in ({'estado':'reservado'}, {'codigo':'con espacio'}, {'version':0}, {'id':True}):
            with self.subTest(cambios=cambios), self.assertRaises(ValueError):
                replace(unidad, **cambios)

    def test_usuario_controla_permisos_y_no_contiene_credenciales(self):
        usuario = Usuario('vendedor','Ventas','ventas')
        self.assertTrue(usuario.tiene_permiso('cotizaciones.editar'))
        self.assertFalse(usuario.tiene_permiso('productos.editar'))
        self.assertFalse(usuario.cambiar_actividad(False).tiene_permiso('cotizaciones.editar'))
        self.assertNotIn('clave_hash', usuario.a_datos())
        with self.assertRaises(ValueError): replace(usuario, rol='superusuario')

    def test_sesion_verifica_inicio_y_limite_de_expiracion(self):
        sesion = Sesion('a'*64, 1, 200, 100)
        for momento, esperado in ((99,False),(100,True),(199,True),(200,False)):
            self.assertEqual(sesion.esta_vigente(momento), esperado)
        self.assertNotIn('a'*64, repr(sesion))

    def test_linea_no_acepta_cantidades_ni_importes_fuera_del_dominio(self):
        linea = LineaCotizacion(1,'ref-001','Modelo','M',2)
        self.assertIsNone(linea.subtotal())
        self.assertEqual(linea.con_precio(1025).subtotal(),2050)
        self.assertEqual(linea.con_precio(0).subtotal(),0)
        for cambios in ({'cantidad':0},{'cantidad':10000},{'cantidad':True},{'precio':10.25},{'precio':-1}):
            with self.subTest(cambios=cambios), self.assertRaises(ValueError): replace(linea, **cambios)

    def test_total_exacto_y_fallo_atomico_de_la_propuesta(self):
        inicial = cotizacion()
        revision = inicial.actualizar_propuesta('en_revision',{1:1025,2:2010},500,300)
        self.assertEqual(revision.total,8280)
        self.assertIsNone(inicial.total)
        with self.assertRaises(ValueError):
            revision.actualizar_propuesta('cotizada',{1:1025,2:2010},0,999999)
        self.assertEqual(revision.total,8280)
        self.assertEqual(revision.emitir_propuesta().aceptar().estado,'aceptada')

    def test_precios_incompletos_no_permiten_cargos_ni_emision(self):
        inicial = cotizacion()
        for estado, entrega in (('en_revision',100),('cotizada',0)):
            with self.assertRaises(ValueError):
                inicial.cambiar_estado('en_revision').actualizar_propuesta(estado,{1:100,2:None},entrega)
        with self.assertRaises(ValueError):
            inicial.actualizar_propuesta('en_revision',{1:100})

    def test_matriz_de_transiciones_y_cierre_sin_ediciones_silenciosas(self):
        revision = cotizacion().actualizar_propuesta('en_revision',{1:100,2:200})
        for origen, destinos in TRANSICIONES.items():
            actual = replace(revision, estado=origen)
            for destino in TRANSICIONES:
                permitido = destino in destinos or (destino == origen and origen not in {'aceptada','rechazada','cancelada'})
                with self.subTest(origen=origen,destino=destino):
                    if permitido: self.assertEqual(actual.cambiar_estado(destino).estado,destino)
                    else:
                        with self.assertRaises(ValueError): actual.cambiar_estado(destino)

    def test_cotizacion_conserva_snapshot_y_numeracion(self):
        inicial = cotizacion()
        for lineas in ((inicial.lineas[0],inicial.lineas[0]),
                       (replace(inicial.lineas[0],cantidad=9),inicial.lineas[1]), ()):
            with self.assertRaises(ValueError): replace(inicial,lineas=lineas)
        with self.assertRaises(ValueError): replace(inicial,telefono='no es teléfono')
        with self.assertRaises(ValueError): replace(inicial,correo='correo-invalido')

    def test_inyeccion_de_repositorios_sin_sqlite(self):
        class ProductosMemoria:
            def producto(self, identificador):
                return Producto(ReferenciaCatalogo(identificador,'Modelo','general'))
        class InventarioMemoria:
            guardada = None
            def persistir_unidad(self, unidad, autor):
                self.guardada = unidad
                return 7
        repo = InventarioMemoria()
        servicio = ServicioInventario(repo, ProductosMemoria())
        identificador = servicio.guardar({'codigo':'QA-777','producto_id':'ref-001','talla':'M','estado':'disponible'},None)
        self.assertEqual(identificador,7)
        self.assertIsInstance(repo.guardada,UnidadInventario)

    def test_presentacion_visual_no_se_mezcla_con_el_dominio(self):
        from modelos.danza import Danza
        self.assertFalse(hasattr(Danza, 'estilo'))
        for archivo in (RAIZ/'modelos').glob('*.py'):
            texto = archivo.read_text(encoding='utf-8')
            self.assertNotIn('<style', texto)
            self.assertNotIn('--danza-', texto)
            self.assertNotIn('document.', texto)

    def test_controladores_no_acceden_a_repositorios_de_servicios(self):
        for nombre in ('admin.py','cotizacion.py'):
            arbol = ast.parse((RAIZ/'controladores'/nombre).read_text(encoding='utf-8'))
            self.assertFalse(any(isinstance(n,ast.Attribute) and n.attr == 'repositorio' for n in ast.walk(arbol)))


class PersistenciaDominioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = BaseSQLite(Path(self.tmp.name)/'prueba.sqlite3', RAIZ/'datos'/'referencias.json')
        self.productos = RepositorioCatalogoSQLite(self.base)
        self.gestion = RepositorioGestion(self.base)
        self.accesos = RepositorioAccesos(self.base)
        self.autor = self.accesos.crear_entidad(Usuario('dueno','Prueba','administrador'),'hash-ficticio',primero=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_de_producto_y_unidad_con_conflicto_de_version(self):
        producto = self.productos.producto('ref-001')
        self.assertIsInstance(producto,Producto)
        self.productos.guardar_producto(producto.archivar(),self.autor)
        self.assertIsNone(self.productos.obtener('ref-001'))
        self.assertFalse(self.productos.producto('ref-001').activo)
        with self.assertRaises(Conflicto): self.productos.guardar_producto(producto,self.autor)
        uid = self.gestion.persistir_unidad(UnidadInventario('QA-003','ref-001','M'),self.autor)
        unidad = self.gestion.obtener_unidad(uid)
        self.assertIsInstance(unidad,UnidadInventario)
        self.gestion.persistir_unidad(unidad.cambiar_estado('mantenimiento'),self.autor)
        with self.assertRaises(Conflicto): self.gestion.persistir_unidad(unidad,self.autor)

    def test_cotizacion_idempotente_reapertura_y_cotizacion_no_reserva_stock(self):
        inicial = replace(cotizacion(),usuario_id=self.autor)
        cid = self.gestion.registrar_entidad(inicial,'token-ficticio')
        self.assertEqual(self.gestion.registrar_entidad(inicial,'token-ficticio'),cid)
        with self.assertRaises(Conflicto):
            self.gestion.registrar_entidad(replace(inicial,contacto='Otro cliente ficticio'),'token-ficticio')
        guardada = self.gestion.obtener_cotizacion(cid)
        propuesta = guardada.actualizar_propuesta('en_revision',{1:1025,2:2010},500,300)
        self.gestion.guardar_propuesta(propuesta,self.autor)
        nueva = RepositorioGestion(BaseSQLite(self.base.archivo))
        leida = nueva.obtener_cotizacion(cid)
        self.assertIsInstance(leida,Cotizacion)
        self.assertIsInstance(leida.lineas[0],LineaCotizacion)
        self.assertEqual(leida.total,8280)
        self.assertEqual(leida.version,2)
        self.assertEqual(nueva.unidades(),())
        with self.assertRaises(Conflicto): nueva.guardar_propuesta(propuesta,self.autor)

    def test_dos_propuestas_concurrentes_no_mezclan_precios_ni_historial(self):
        cid = self.gestion.registrar_entidad(cotizacion())
        actual = self.gestion.obtener_cotizacion(cid)
        def guardar(precio):
            try:
                self.gestion.guardar_propuesta(actual.actualizar_propuesta('en_revision',{1:precio,2:precio}),self.autor)
                return 'guardada'
            except Conflicto:
                return 'conflicto'
        with ThreadPoolExecutor(max_workers=2) as grupo:
            resultados = list(grupo.map(guardar,(100,200)))
        self.assertEqual(sorted(resultados),['conflicto','guardada'])
        final = self.gestion.obtener_cotizacion(cid)
        self.assertEqual(final.lineas[0].precio,final.lineas[1].precio)
        self.assertEqual(len(self.gestion.historial('cotizacion',cid)),2)

    def test_rechaza_transicion_forzada_al_persistir_y_no_deja_cambios(self):
        cid = self.gestion.registrar_entidad(cotizacion())
        actual = self.gestion.obtener_cotizacion(cid)
        forzada = replace(actual, estado='aceptada', lineas=tuple(l.con_precio(100) for l in actual.lineas))
        with self.assertRaises(ValueError): self.gestion.guardar_propuesta(forzada,self.autor)
        self.assertEqual(self.gestion.obtener_cotizacion(cid),actual)
        self.assertEqual(len(self.gestion.historial('cotizacion',cid)),1)

    def test_lee_registros_del_esquema_anterior_sin_migracion(self):
        s = solicitud()
        with self.base.conexion(True) as con:
            cid = con.execute('INSERT INTO cotizaciones(codigo,contacto,telefono,solicitud,origen,huella,creado,actualizado) VALUES(?,?,?,?,?,?,?,?)',
                              ('COT-LEGADA','Ejemplo anterior','900000001',json.dumps(asdict(s)),'web','ficticia',ahora(),ahora())).lastrowid
            for n,m in enumerate(s.modelos,1):
                con.execute('INSERT INTO lineas_cotizacion VALUES(?,?,?,?,?,?,NULL)',(cid,n,m.referencia,m.nombre,m.talla,m.cantidad))
        self.assertEqual(self.gestion.obtener_cotizacion(cid).solicitud,s)
        with self.base.conexion() as con: self.assertEqual(con.execute('PRAGMA user_version').fetchone()[0],1)

    def test_sesion_tipada_revocacion_y_ultimo_administrador(self):
        sesion = Sesion('f'*64,self.autor,200,100)
        self.accesos.guardar_sesion(sesion)
        acceso = ServicioAcceso(self.accesos,self.base.clave,self.base.archivo_activacion,reloj=lambda:150)
        token = 'prueba'
        # El contrato de almacenamiento entrega objetos sin mezclar credenciales.
        leida, usuario = self.accesos.obtener_sesion(sesion.token_hash)
        self.assertEqual(leida,sesion)
        self.assertIsInstance(usuario,Usuario)
        self.assertNotIn('clave_hash',usuario.a_datos())
        with self.assertRaises(ValueError): self.accesos.estado(self.autor,False,self.autor)
        otro = self.accesos.crear_entidad(Usuario('otro','Prueba','administrador'),'hash-ficticio')
        self.accesos.estado(self.autor,False,otro)
        self.assertIsNone(self.accesos.obtener_sesion(sesion.token_hash))
        with self.assertRaises(AccesoDenegado): self.accesos.guardar_sesion(sesion)


if __name__ == '__main__':
    unittest.main()
