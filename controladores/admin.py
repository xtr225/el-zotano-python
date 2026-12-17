"""Acceso y acciones del panel privado; cada petición mantiene su propio contexto."""
import re
from html import escape
from modelos.gestion import AccesoDenegado, LimiteAcceso, Conflicto, NoEncontrado, PERMISOS
from controladores.respuestas import Respuesta
from servicios.gestion import soles

POST_ADMIN = {'/admin/entrar','/admin/activar','/admin/salir','/admin/productos/guardar','/admin/inventario/guardar',
              '/admin/cotizaciones/crear','/admin/cotizaciones/agregar','/admin/cotizaciones/quitar','/admin/cotizaciones/guardar',
              '/admin/usuarios/crear','/admin/usuarios/estado'}
CABECERAS = {'Cache-Control':'no-store', 'X-Robots-Tag':'noindex, nofollow', 'X-Frame-Options':'DENY',
             'Referrer-Policy':'same-origin', 'Content-Security-Policy':"default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"}
AVISOS = {'guardado':'Los cambios se guardaron.', 'creado':'El registro se creó correctamente.', 'activado':'El panel está activado. Ingresa con tu cuenta.', 'usuario':'El acceso del personal se actualizó.'}


def numero(valor):
    if not re.fullmatch(r'[1-9][0-9]{0,9}', str(valor)):
        raise ValueError('Selecciona un registro válido.')
    return int(valor)


def cookie(nombre, valor, duracion, segura=False):
    return f'{nombre}={valor}; Path=/admin; HttpOnly; SameSite=Strict; Max-Age={duracion}' + ('; Secure' if segura else '')


def redirigir(destino, set_cookie=None):
    cabeceras = {**CABECERAS, 'Location':destino}
    if set_cookie: cabeceras['Set-Cookie'] = set_cookie
    return Respuesta(b'',303,cabeceras=cabeceras)


class ControladorAdmin:
    def __init__(self, acceso, productos, inventario, cotizaciones, vistas, cookie_segura=False):
        self.cookie_segura = cookie_segura
        self.acceso, self.productos, self.inventario, self.cotizaciones, self.vistas = acceso, productos, inventario, cotizaciones, vistas

    def atender(self, metodo, ruta, consulta, datos, cabeceras, remoto):
        token = self.acceso.cookie(cabeceras, 'ez_sesion')
        usuario = self.acceso.sesion(token)
        hay_usuarios = self.acceso.hay_usuarios()
        if ruta in {'/admin/entrar','/admin/activar'}:
            if usuario: return redirigir('/admin')
            if ruta == '/admin/activar' and hay_usuarios: return redirigir('/admin/entrar')
            if ruta == '/admin/entrar' and not hay_usuarios: return redirigir('/admin/activar')
            return self._acceso(metodo,ruta,datos,cabeceras,remoto,consulta)
        if not usuario:
            return redirigir('/admin/entrar' if hay_usuarios else '/admin/activar')
        csrf = self.acceso.csrf(token)

        def pagina(titulo, contenido, seccion='/admin', estado=200, error=''):
            return Respuesta(self.vistas.pagina(titulo,contenido,usuario.a_datos(),csrf,seccion,error,AVISOS.get(consulta.get('aviso',''),'')),estado,cabeceras=CABECERAS)

        try:
            if metodo == 'POST':
                self.acceso.validar_csrf(token,datos.get('csrf'))
                return self._guardar(ruta,datos,usuario,token)
            return self._leer(ruta,consulta,usuario,csrf,pagina)
        except AccesoDenegado as error:
            return pagina('Acceso restringido','<p><a href="/admin">Volver al resumen</a></p>',estado=403,error=str(error))
        except NoEncontrado as error:
            return pagina('Registro no encontrado','<p><a href="/admin">Volver al resumen</a></p>',estado=404,error=str(error))
        except (ValueError,Conflicto) as error:
            estado = 409 if isinstance(error,Conflicto) else 400
            try:
                titulo, contenido, seccion = self._recuperar_formulario(ruta,datos,usuario,csrf)
            except (ValueError,NoEncontrado):
                titulo,contenido,seccion = 'Revisar solicitud','<p><a href="/admin">Volver al resumen</a></p>','/admin'
            return pagina(titulo,contenido,seccion,estado,str(error))

    def _acceso(self, metodo, ruta, datos, cabeceras, remoto, consulta):
        activar = ruta == '/admin/activar'
        previo = self.acceso.cookie(cabeceras,'ez_pre')
        error, estado = '',200
        if metodo == 'POST':
            try:
                self.acceso.validar_csrf(previo,datos.get('csrf'),previo=True)
                if activar:
                    self.acceso.crear_usuario(datos,primero=True)
                    return redirigir('/admin/entrar?aviso=activado')
                nuevo = self.acceso.entrar(datos.get('usuario',''),datos.get('clave',''),remoto)
                return redirigir('/admin',cookie('ez_sesion',nuevo,28800,self.cookie_segura))
            except (ValueError,AccesoDenegado) as fallo:
                error = str(fallo)
                estado = 429 if isinstance(fallo,LimiteAcceso) else 403 if isinstance(fallo,AccesoDenegado) and not fallo.args[0].startswith('Usuario o') else 401 if isinstance(fallo,AccesoDenegado) else 400
        if not self.acceso.preacceso_valido(previo): previo = self.acceso.preacceso()
        csrf = self.acceso.csrf(previo)
        titulo = 'Activa tu panel privado' if activar else 'Acceso del personal'
        contenido = self.vistas.acceso(csrf,activar,datos)
        return Respuesta(self.vistas.pagina(titulo,contenido,error=error,aviso=AVISOS.get(consulta.get('aviso',''),'')),estado,
                         cabeceras={**CABECERAS,'Set-Cookie':cookie('ez_pre',previo,1800,self.cookie_segura)})

    def _leer(self,ruta,consulta,usuario,csrf,pagina):
        permisos = {p for p in PERMISOS[usuario.rol] if usuario.tiene_permiso(p)}
        permitir = lambda permiso: self.acceso.permitir(usuario,permiso)
        if ruta in {'/admin','/admin/'}:
            return pagina('Resumen del negocio',self.vistas.resumen(self.inventario.resumen(),usuario.a_datos()))
        if ruta.startswith('/admin/productos'):
            permitir('productos.ver')
            if ruta == '/admin/productos':
                return pagina('Productos',self.vistas.productos(self.productos.listar(consulta),consulta,'productos.editar' in permisos),'/admin/productos')
            if ruta == '/admin/productos/nuevo':
                permitir('productos.editar'); valores = {}
            elif ruta == '/admin/productos/editar': valores = self.productos.obtener(consulta.get('id','')).a_datos()
            else: raise NoEncontrado('Esta página no está disponible.')
            return pagina('Editar producto' if valores else 'Nuevo producto',self.vistas.producto(valores,self.productos.danzas.listar(),self.productos.imagenes(),csrf,'productos.editar' in permisos),'/admin/productos')
        if ruta.startswith('/admin/inventario'):
            permitir('inventario.ver')
            if ruta == '/admin/inventario':
                return pagina('Inventario físico',self.vistas.inventario(self.inventario.listar(consulta),consulta,'inventario.editar' in permisos),'/admin/inventario')
            if ruta == '/admin/inventario/nueva':
                permitir('inventario.editar'); valores, historial = {},()
            elif ruta == '/admin/inventario/editar':
                identificador = numero(consulta.get('id',''))
                valores = self.inventario.obtener(identificador).a_datos()
                historial = self.inventario.historial(identificador)
            else: raise NoEncontrado('Esta página no está disponible.')
            return pagina('Editar unidad' if valores else 'Nueva unidad',self.vistas.unidad(valores,self.productos.opciones(),csrf,historial,'inventario.editar' in permisos),'/admin/inventario')
        if ruta.startswith('/admin/cotizaciones'):
            permitir('cotizaciones.ver')
            if ruta == '/admin/cotizaciones':
                return pagina('Cotizaciones',self.vistas.cotizaciones(self.cotizaciones.listar(consulta),consulta,'cotizaciones.editar' in permisos),'/admin/cotizaciones')
            if ruta == '/admin/cotizaciones/nueva':
                permitir('cotizaciones.editar')
                return pagina('Registrar cotización',self.vistas.nueva_cotizacion({},self.productos.referencias_publicas(),csrf,self.acceso.preacceso()),'/admin/cotizaciones')
            identificador = numero(consulta.get('id',''))
            registro = self.cotizaciones.obtener(identificador).a_datos()
            if ruta == '/admin/cotizaciones/ver':
                return pagina('Detalle de cotización',self.vistas.detalle_cotizacion(registro,csrf,self.cotizaciones.historial(identificador)),'/admin/cotizaciones')
            if ruta == '/admin/cotizaciones/descargar':
                return Respuesta(self._propuesta(registro).encode('utf-8'),tipo='text/plain; charset=utf-8',cabeceras={**CABECERAS,'Content-Disposition':f'attachment; filename="{registro["codigo"]}.txt"'})
        if ruta == '/admin/usuarios':
            permitir('usuarios.editar')
            return pagina('Personal y permisos',self.vistas.usuarios(self.acceso.listar_personal(),csrf),'/admin/usuarios')
        raise NoEncontrado('Esta página del panel no está disponible.')

    def _guardar(self,ruta,datos,usuario,token):
        permitir = lambda permiso: self.acceso.permitir(usuario,permiso)
        autor,csrf = usuario.id,self.acceso.csrf(token)
        if ruta == '/admin/salir':
            self.acceso.salir(token)
            return redirigir('/admin/entrar',cookie('ez_sesion','',0,self.cookie_segura))
        if ruta == '/admin/productos/guardar':
            permitir('productos.editar')
            identificador = self.productos.guardar(datos,autor,datos.get('identificador') or None)
            return redirigir('/admin/productos/editar?id='+identificador+'&aviso=guardado')
        if ruta == '/admin/inventario/guardar':
            permitir('inventario.editar')
            identificador = self.inventario.guardar(datos,autor,numero(datos['id']) if datos.get('id') else None)
            return redirigir(f'/admin/inventario/editar?id={identificador}&aviso=guardado')
        if ruta.startswith('/admin/cotizaciones/'):
            permitir('cotizaciones.editar')
            if ruta in {'/admin/cotizaciones/agregar','/admin/cotizaciones/quitar'}:
                quitar = numero(datos.get('quitar','')) if ruta.endswith('quitar') else None
                valores = {**datos,**self.cotizaciones.cotizacion.ajustar(datos,quitar)}
                html = self.vistas.nueva_cotizacion(valores,self.productos.referencias_publicas(),csrf,datos.get('token_registro') or self.acceso.preacceso())
                return Respuesta(self.vistas.pagina('Registrar cotización',html,usuario.a_datos(),csrf,'/admin/cotizaciones'),cabeceras=CABECERAS)
            if ruta == '/admin/cotizaciones/crear':
                identificador = self.cotizaciones.registrar(datos,autor=autor)
                return redirigir(f'/admin/cotizaciones/ver?id={identificador}&aviso=creado')
            if ruta == '/admin/cotizaciones/guardar':
                identificador = numero(datos.get('id',''))
                self.cotizaciones.actualizar(identificador,datos,autor)
                return redirigir(f'/admin/cotizaciones/ver?id={identificador}&aviso=guardado')
        if ruta.startswith('/admin/usuarios/'):
            permitir('usuarios.editar')
            if ruta == '/admin/usuarios/crear': self.acceso.crear_usuario(datos,autor)
            elif ruta == '/admin/usuarios/estado':
                if datos.get('activo') not in {'0','1'}: raise ValueError('Selecciona un estado de acceso válido.')
                self.acceso.cambiar_estado(numero(datos.get('id','')),datos['activo']=='1',autor)
            else: raise NoEncontrado('Esta acción no está disponible.')
            return redirigir('/admin/usuarios?aviso=usuario')
        raise NoEncontrado('Esta acción del panel no está disponible.')

    def _recuperar_formulario(self,ruta,datos,usuario,csrf):
        if ruta == '/admin/productos/guardar':
            self.acceso.permitir(usuario,'productos.editar')
            valores = {**datos,'identificador_local':datos.get('identificador','')}
            return 'Revisar producto',self.vistas.producto(valores,self.productos.danzas.listar(),self.productos.imagenes(),csrf),'/admin/productos'
        if ruta == '/admin/inventario/guardar':
            self.acceso.permitir(usuario,'inventario.editar')
            return 'Revisar unidad',self.vistas.unidad(datos,self.productos.opciones(),csrf),'/admin/inventario'
        if ruta == '/admin/cotizaciones/crear':
            self.acceso.permitir(usuario,'cotizaciones.editar')
            token = datos.get('token_registro') if self.acceso.preacceso_valido(datos.get('token_registro','')) else self.acceso.preacceso()
            return 'Revisar cotización',self.vistas.nueva_cotizacion(datos,self.productos.referencias_publicas(),csrf,token),'/admin/cotizaciones'
        if ruta == '/admin/cotizaciones/guardar':
            self.acceso.permitir(usuario,'cotizaciones.editar')
            registro = self.cotizaciones.obtener(numero(datos.get('id',''))).a_datos()
            return 'Revisar propuesta',self.vistas.detalle_cotizacion(registro,csrf,(),datos),'/admin/cotizaciones'
        if ruta.startswith('/admin/usuarios/'):
            self.acceso.permitir(usuario,'usuarios.editar')
            return 'Revisar acceso del personal',self.vistas.usuarios(self.acceso.listar_personal(),csrf,datos),'/admin/usuarios'
        return 'Revisar solicitud','<p><a href="/admin">Volver al resumen</a></p>','/admin'

    def _propuesta(self,r):
        s = r['solicitud']
        lineas = ['Bordados El Zótano',self.vistas.contacto['direccion'], 'Contacto: '+self.vistas.contacto['whatsapp_mostrar'], '', r['codigo'],
                  'Estado: '+r['estado'], 'Cliente: '+r['contacto'], 'Servicio: '+s['servicio'], 'Evento: '+(s['fecha'] or 'Por definir'), 'Ciudad: '+s['ciudad'], '']
        for l in r['lineas']:
            lineas += [f'{l["nombre"]} | {l["producto_id"].upper()} | {l["talla"]} | cantidad {l["cantidad"]}', 'Precio unitario: '+soles(l['precio'])]
        lineas += ['', 'Entrega: '+soles(r['entrega']), 'Descuento: '+soles(r['descuento']), 'Total: '+soles(r['total']), '',
                   'La cotización no confirma una reserva de unidades. La disponibilidad por fechas y las condiciones se coordinan con el negocio.']
        return '\n'.join(lineas)
