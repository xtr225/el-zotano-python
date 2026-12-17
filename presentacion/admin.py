"""HTML privado: recibe datos y prepara formularios sin consultar SQLite."""
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode
from modelos.cotizacion import SERVICIOS, ENTREGAS, COMUNES, MAX_MODELOS, campo_linea
from modelos.gestion import ESTADOS_UNIDAD, ESTADOS_COTIZACION, ROLES, PERMISOS, TRANSICIONES
from servicios.cotizacion import borrador
from servicios.gestion import soles


def e(valor):
    return escape(str(valor if valor is not None else ''))


def oculto(nombre, valor):
    return f'<input type="hidden" name="{e(nombre)}" value="{e(valor)}">'


def opciones(valores, actual='', vacio=None):
    if vacio is not None:
        valores = {'': vacio, **valores}
    return ''.join(f'<option value="{e(k)}"{(" selected" if str(k)==str(actual) else "")}>{e(v)}</option>' for k,v in valores.items())


def campo(nombre, etiqueta, valor='', tipo='text', requerido=False, limite=120, extra=''):
    return f'<div class="campo-admin"><label for="{e(nombre)}">{e(etiqueta)}{(" *" if requerido else "")}</label><input id="{e(nombre)}" name="{e(nombre)}" type="{tipo}" value="{e(valor)}" maxlength="{limite}"{(" required" if requerido else "")} {extra}></div>'


def area(nombre, etiqueta, valor='', limite=800):
    return f'<div class="campo-admin campo-ancho"><label for="{e(nombre)}">{e(etiqueta)}</label><textarea id="{e(nombre)}" name="{e(nombre)}" rows="3" maxlength="{limite}">{e(valor)}</textarea></div>'


def selector(nombre, etiqueta, valores, actual='', vacio=None, requerido=False):
    return f'<div class="campo-admin"><label for="{e(nombre)}">{e(etiqueta)}</label><select id="{e(nombre)}" name="{e(nombre)}"{(" required" if requerido else "")}>{opciones(valores,actual,vacio)}</select></div>'


def tabla(encabezados, filas, vacio='Todavía no hay registros.'):
    if not filas:
        return f'<div class="vacio-admin"><h2>Sin registros</h2><p>{e(vacio)}</p></div>'
    cabecera = ''.join(f'<th scope="col">{e(c)}</th>' for c in encabezados)
    cuerpo = ''.join('<tr>' + ''.join(f'<td data-campo="{e(k)}">{v}</td>' for k,v in zip(encabezados,fila)) + '</tr>' for fila in filas)
    return f'<div class="tabla-admin"><table><thead><tr>{cabecera}</tr></thead><tbody>{cuerpo}</tbody></table></div>'


def paginar(filas, consulta, ruta):
    try:
        pagina = max(1,int(consulta.get('pagina','1')))
    except ValueError:
        pagina = 1
    total = max(1,(len(filas)+29)//30)
    pagina = min(pagina,total)
    def enlace(numero, nombre):
        datos = {k:v for k,v in consulta.items() if k in {'buscar','estado','producto'} and v}
        datos['pagina'] = numero
        return f'<a href="{ruta}?{e(urlencode(datos))}">{nombre}</a>'
    controles = enlace(pagina-1,'← Anterior') if pagina > 1 else ''
    controles += f'<span>Página {pagina} de {total} · {len(filas)} registros</span>'
    controles += enlace(pagina+1,'Siguiente →') if pagina < total else ''
    return filas[(pagina-1)*30:pagina*30], f'<nav class="paginacion" aria-label="Páginas de registros">{controles}</nav>'


class VistasAdmin:
    def __init__(self, directorio, contacto, entorno=''):
        self.directorio, self.contacto, self.entorno = Path(directorio), contacto, entorno

    def pagina(self, titulo, contenido, usuario=None, csrf='', ruta='', error='', aviso=''):
        usuario = usuario or {}
        permisos = PERMISOS.get(usuario.get('rol'),set())
        destinos = [('/admin','Resumen',None),('/admin/productos','Productos','productos.ver'),('/admin/inventario','Inventario','inventario.ver'),('/admin/cotizaciones','Cotizaciones','cotizaciones.ver'),('/admin/usuarios','Personal','usuarios.editar')]
        menu = ''.join(f'<a href="{href}"{(" aria-current=\"page\"" if ruta==href else "")}>{nombre}</a>' for href,nombre,permiso in destinos if usuario and (permiso is None or permiso in permisos))
        cuenta = f'<span>{e(usuario.get("nombre"))} · {e(ROLES.get(usuario.get("rol"),""))}</span><form action="/admin/salir" method="post">{oculto("csrf",csrf)}<button type="submit">Cerrar sesión</button></form>' if usuario else '<a href="/">Volver a la web pública →</a>'
        avisos = (f'<p class="entorno-prueba">{e(self.entorno)}</p>' if self.entorno else '')
        avisos += f'<div class="error-admin" role="alert" tabindex="-1">{e(error)}</div>' if error else ''
        avisos += f'<p class="exito-admin" role="status">{e(aviso)}</p>' if aviso else ''
        return Template((self.directorio/'admin'/'base.html').read_text(encoding='utf-8')).substitute(titulo=e(titulo), contenido=contenido, navegacion=menu, cuenta=cuenta, avisos=avisos).encode('utf-8')

    def acceso(self, csrf, activar=False, datos=None):
        datos = datos or {}
        inicio = '<p>Activa el panel con el código local de <code>.privado/activacion_inicial.txt</code>. Elige tu usuario y contraseña; no existe un acceso predeterminado.</p>' if activar else '<p>Ingresa con tu cuenta del personal de El Zótano.</p>'
        controles = oculto('csrf',csrf)
        if activar:
            controles += campo('codigo','Código de activación','',requerido=True,limite=80,extra='autocomplete="off"')
            controles += campo('nombre','Tu nombre',datos.get('nombre',''),requerido=True,limite=80)
        controles += campo('usuario','Usuario',datos.get('usuario',''),requerido=True,limite=40,extra='autocomplete="username" autocapitalize="none"')
        controles += campo('clave','Contraseña','',tipo='password',requerido=True,limite=128,extra='minlength="12" autocomplete="'+('new-password' if activar else 'current-password')+'"')
        if activar:
            controles += campo('confirmar','Repite la contraseña','',tipo='password',requerido=True,limite=128,extra='minlength="12" autocomplete="new-password"')
        return f'<section class="acceso-admin">{inicio}<form method="post" action="/admin/{"activar" if activar else "entrar"}">{controles}<button class="primario" type="submit">{"Crear mi acceso" if activar else "Entrar al panel"}</button></form></section>'

    def resumen(self, datos, usuario):
        permisos = PERMISOS[usuario['rol']]
        tarjetas = [('/admin/productos',datos['productos'],'Productos publicados'),('/admin/inventario',sum(datos['unidades'].values()),'Unidades registradas'),('/admin/inventario?estado=disponible',datos['unidades'].get('disponible',0),'Unidades disponibles')]
        if 'cotizaciones.ver' in permisos:
            tarjetas += [('/admin/cotizaciones?estado=pendiente',datos['cotizaciones'].get('pendiente',0),'Cotizaciones pendientes')]
        html = '<div class="metricas">' + ''.join(f'<a href="{url}"><strong>{n}</strong><span>{nombre}</span></a>' for url,n,nombre in tarjetas) + '</div>'
        html += '<section class="panel-admin"><h2>Tu siguiente paso</h2><div class="acciones-admin">'
        for permiso,url,nombre in [('productos.editar','/admin/productos/nuevo','Registrar producto'),('inventario.editar','/admin/inventario/nueva','Registrar unidad'),('cotizaciones.editar','/admin/cotizaciones/nueva','Registrar cotización')]:
            if permiso in permisos: html += f'<a class="primario" href="{url}">{nombre}</a>'
        html += '</div><p>Los 21 modelos iniciales se importan del catálogo. Las unidades físicas se registran con sus códigos y tallas reales.</p></section>'
        html += '<section class="panel-admin"><h2>Inventario por estado</h2><div class="estados-resumen">' + ''.join(f'<a href="/admin/inventario?estado={k}">{v}: <strong>{datos["unidades"].get(k,0)}</strong></a>' for k,v in ESTADOS_UNIDAD.items()) + '</div><p>Estos estados describen la situación registrada de cada unidad. No calculan disponibilidad por fechas ni crean reservas.</p></section>'
        return html

    def filtros(self, ruta, consulta, estados):
        return f'<form class="filtros-admin" method="get" action="{ruta}">{campo("buscar","Buscar",consulta.get("buscar",""),limite=120)}{selector("estado","Estado",estados,consulta.get("estado","todos"))}<button class="primario" type="submit">Buscar</button><a href="{ruta}">Limpiar</a></form>'

    def productos(self, registros, consulta, puede_editar):
        html = '<div class="acciones-admin"><a class="primario" href="/admin/productos/nuevo">Nuevo producto</a></div>' if puede_editar else ''
        html += self.filtros('/admin/productos',consulta,{'todos':'Todos','activos':'Publicados','archivados':'Archivados'})
        filas, paginas = paginar(registros,consulta,'/admin/productos')
        html += tabla(('Referencia','Producto','Colección','Publicación','Acción'),[(e(r['id'].upper()),e(r['nombre']),'Estrenos' if r['coleccion']=='estrenos' else 'Trajes folclóricos','Publicado' if r['activo'] else 'Archivado',f'<a href="/admin/productos/editar?id={e(r["id"])}">{"Editar" if puede_editar else "Ver"} →</a>') for r in filas], 'Registra el primer producto para comenzar.')
        return html + paginas

    def producto(self, datos, danzas, imagenes, csrf, puede_editar=True):
        identificador = datos.get('identificador_local','')
        def lista(campo):
            valor = datos.get(campo,'')
            return valor if isinstance(valor,str) else '\n'.join(valor)
        controles = oculto('csrf',csrf) + oculto('version',datos.get('version',1)) + oculto('identificador',identificador)
        controles += campo('nombre','Nombre del producto',datos.get('nombre',''),requerido=True)
        controles += selector('coleccion','Colección',{'estrenos':'Estrenos','general':'Trajes folclóricos'},datos.get('coleccion','general'))
        controles += selector('danza','Danza confirmada',{d.slug:d.nombre for d in danzas},datos.get('danza') or '', 'Por identificar')
        controles += campo('personaje','Personaje',datos.get('personaje',''),limite=100)
        controles += selector('imagen','Fotografía local',{p:p.removeprefix('/estaticos/img/') for p in imagenes},datos.get('imagen',''),'Selecciona una fotografía',True)
        controles += area('descripcion','Descripción',datos.get('descripcion',''))
        controles += area('piezas','Piezas incluidas (una por línea)',lista('piezas'),1000) + area('accesorios','Accesorios (uno por línea)',lista('accesorios'),1000)
        controles += area('colores','Colores (uno por línea)',lista('colores'),1000) + area('medidas','Tallas y medidas',datos.get('medidas',''),600)
        controles += campo('plazo_confeccion','Plazo de confección',datos.get('plazo_confeccion',''),limite=300) + campo('video','Video HTTPS',datos.get('video',''),tipo='url',limite=500)
        controles += area('galeria','Galería adicional (rutas locales, una por línea)',lista('galeria'),1500)
        servicios = datos.get('servicios',())
        controles += '<fieldset class="campo-ancho"><legend>Servicios confirmados para este modelo</legend>'
        for k,v in SERVICIOS.items():
            seleccionado = datos.get('ofrece_'+k)=='1' if 'ofrece_'+k in datos else k in servicios
            controles += f'<label class="casilla"><input type="checkbox" name="ofrece_{k}" value="1"{(" checked" if seleccionado else "")}>{v}</label>'
        controles += '</fieldset><label class="casilla campo-ancho"><input type="checkbox" name="activo" value="1"' + (' checked' if str(datos.get('activo','0'))=='1' else '') + '> Publicado en el catálogo público</label>'
        foto = datos.get('imagen','')
        html = f'<p>Referencia: <strong>{e(identificador.upper() or "Se asignará al guardar")}</strong>. Desmarca la publicación para archivar el producto sin borrar su historial.</p>'
        if foto in imagenes: html += f'<img class="mini-admin" src="{e(foto)}" alt="Fotografía actual del producto">'
        html += f'<form method="post" action="/admin/productos/guardar"><fieldset class="form-grid"{(" disabled" if not puede_editar else "")}>{controles}</fieldset>'
        if puede_editar: html += '<button class="primario" type="submit">Guardar producto</button>'
        return html + '</form><p><a href="/admin/productos">← Volver a productos</a></p>'

    def inventario(self, registros, consulta, puede_editar):
        html = '<div class="acciones-admin"><a class="primario" href="/admin/inventario/nueva">Nueva unidad</a></div>' if puede_editar else ''
        html += self.filtros('/admin/inventario',consulta,{'todos':'Todos',**ESTADOS_UNIDAD})
        filas,paginas = paginar(registros,consulta,'/admin/inventario')
        html += tabla(('Código','Producto','Talla','Estado','Acción'),[(e(r['codigo']),e(r['producto']),e(r['talla']),e(ESTADOS_UNIDAD[r['estado']]),f'<a href="/admin/inventario/editar?id={r["id"]}">{"Editar" if puede_editar else "Ver"} →</a>') for r in filas], 'Registra unidades físicas con un código único y su talla. No se han supuesto existencias a partir de las fotografías.')
        return html + paginas

    def unidad(self, datos, productos, csrf, historial=(), puede_editar=True):
        controles = oculto('csrf',csrf) + oculto('id',datos.get('id','')) + oculto('version',datos.get('version',1))
        controles += campo('codigo','Código único',datos.get('codigo',''),requerido=True,limite=40,extra='placeholder="Ej.: TRAJE-001"')
        controles += selector('producto_id','Producto',{p['id']:p['nombre']+' · '+p['id'].upper()+(' (archivado)' if not p['activo'] else '') for p in productos},datos.get('producto_id',''),'Selecciona un producto',True)
        controles += campo('talla','Talla de esta unidad',datos.get('talla',''),requerido=True,limite=60)
        controles += selector('estado','Estado de la unidad',ESTADOS_UNIDAD,datos.get('estado','disponible')) + area('notas','Observaciones internas',datos.get('notas',''),500)
        html = '<p>Cada registro representa una unidad física. Cambiar el estado no crea una reserva por fechas.</p>'
        html += f'<form action="/admin/inventario/guardar" method="post"><fieldset class="form-grid"{(" disabled" if not puede_editar else "")}>{controles}</fieldset>'
        if puede_editar: html += '<button class="primario" type="submit">Guardar unidad</button>'
        return html + '</form><p><a href="/admin/inventario">← Volver al inventario</a></p>' + self.historial(historial)

    def historial(self, registros):
        if not registros: return ''
        return '<section class="panel-admin"><h2>Historial de cambios</h2>' + tabla(('Fecha UTC','Acción','Detalle','Responsable'),[(e(r['creado']),e(r['accion']),e(r['detalle']),e(r['autor'])) for r in registros]) + '</section>'

    def cotizaciones(self, registros, consulta, puede_editar):
        html = '<div class="acciones-admin"><a class="primario" href="/admin/cotizaciones/nueva">Registrar cotización</a></div>' if puede_editar else ''
        html += self.filtros('/admin/cotizaciones',consulta,{'todos':'Todos',**ESTADOS_COTIZACION})
        filas,paginas = paginar(registros,consulta,'/admin/cotizaciones')
        html += tabla(('Código','Contacto','Teléfono','Estado','Total','Acción'),[(e(r['codigo']),e(r['contacto']),e(r['telefono']),e(ESTADOS_COTIZACION[r['estado']]),e(soles(r['total'])),f'<a href="/admin/cotizaciones/ver?id={r["id"]}">Abrir →</a>') for r in filas], 'Las consultas guardadas por clientes o registradas por el personal aparecerán aquí.')
        return html + paginas

    def nueva_cotizacion(self, datos, productos, csrf, token):
        valores = borrador(datos)
        controles = oculto('csrf',csrf) + oculto('lineas',valores['lineas']) + oculto('token_registro',token)
        controles += '<fieldset class="form-grid"><legend>Contacto</legend>' + campo('contacto','Nombre del contacto',datos.get('contacto',''),requerido=True,limite=100) + campo('telefono','Teléfono',datos.get('telefono',''),tipo='tel',requerido=True,limite=30) + campo('correo','Correo (opcional)',datos.get('correo',''),tipo='email',limite=150) + '</fieldset><h2>Modelos solicitados</h2>'
        for n in range(1,int(valores['lineas'])+1):
            ref,talla,cantidad = (campo_linea(c,n) for c in ('referencia','talla','cantidad'))
            controles += f'<fieldset class="form-grid"><legend>Modelo {n}</legend>' + selector(ref,'Producto',{r.identificador_local:r.nombre+' · '+r.identificador_local.upper() for r in productos},valores[ref],'Selecciona un producto',True)
            controles += campo(talla,'Tallas solicitadas',valores[talla],requerido=True,limite=60) + campo(cantidad,'Cantidad',valores[cantidad],tipo='number',requerido=True,extra='min="1" max="9999" step="1"')
            if int(valores['lineas']) > 1: controles += f'<button type="submit" name="quitar" value="{n}" formaction="/admin/cotizaciones/quitar" formnovalidate>Quitar modelo {n}</button>'
            controles += '</fieldset>'
        if int(valores['lineas']) < MAX_MODELOS: controles += '<button type="submit" formaction="/admin/cotizaciones/agregar" formnovalidate>+ Añadir modelo</button>'
        controles += '<fieldset class="form-grid"><legend>Presentación y coordinación</legend>' + selector('servicio','Servicio',SERVICIOS,valores['servicio'],'Selecciona un servicio',True)
        for c,label in [('fecha','Fecha del evento'),('recojo','Recojo (para alquiler)'),('devolucion','Devolución (para alquiler)')]: controles += campo(c,label,valores[c],tipo='date')
        controles += campo('ciudad','Ciudad',valores['ciudad'],requerido=True,limite=80) + selector('entrega','Modalidad',ENTREGAS,valores['entrega'],'Selecciona una modalidad',True)
        controles += campo('agrupacion','Agrupación (opcional)',valores['agrupacion'],limite=100) + area('notas','Necesidades del cliente',valores['notas'],600) + '</fieldset>'
        return '<p>Registra la solicitud recibida. Los precios y el estado se completan después de guardarla. Crear o aceptar una cotización no reserva unidades automáticamente.</p><form action="/admin/cotizaciones/crear" method="post">' + controles + '<button class="primario" type="submit">Registrar solicitud</button></form><p><a href="/admin/cotizaciones">← Volver a cotizaciones</a></p>'

    def detalle_cotizacion(self, registro, csrf, historial, datos=None):
        datos = datos or {}
        s = registro['solicitud']
        html = f'<section class="panel-admin"><h2>{e(registro["codigo"])}</h2><dl class="datos-admin"><dt>Contacto</dt><dd>{e(registro["contacto"])}</dd><dt>Teléfono</dt><dd>{e(registro["telefono"])}</dd><dt>Correo</dt><dd>{e(registro["correo"] or "No indicado")}</dd><dt>Servicio</dt><dd>{e(SERVICIOS[s["servicio"]])}</dd><dt>Evento</dt><dd>{e(s["fecha"] or "Por definir")}</dd><dt>Recojo / devolución</dt><dd>{e(s["recojo"] or "No aplica")} / {e(s["devolucion"] or "No aplica")}</dd><dt>Ciudad</dt><dd>{e(s["ciudad"])}</dd><dt>Modalidad</dt><dd>{e(ENTREGAS[s["entrega"]])}</dd><dt>Agrupación</dt><dd>{e(s["agrupacion"] or "No indicada")}</dd><dt>Necesidades</dt><dd>{e(s["notas"] or "Sin detalles adicionales")}</dd><dt>Origen</dt><dd>{e(registro["origen"])}</dd></dl></section>'
        html += '<form action="/admin/cotizaciones/guardar" method="post">' + oculto('csrf',csrf) + oculto('id',registro['id']) + oculto('version',datos.get('version',registro['version']))
        filas = []
        for l in registro['lineas']:
            clave = f'precio_{l["numero"]}'
            valor = datos.get(clave, '' if l['precio'] is None else f'{l["precio"]//100}.{l["precio"]%100:02d}')
            precio = campo(clave,'Precio unitario en soles',valor,extra='inputmode="decimal" placeholder="Por cotizar"',limite=12)
            filas.append((e(l['nombre']),e(l['producto_id'].upper()),e(l['talla']),str(l['cantidad']),precio,e(soles(None if l['precio'] is None else l['precio']*l['cantidad']))))
        html += '<h2>Propuesta económica</h2><p>Los importes se registran en soles. El total se recalcula al guardar.</p>' + tabla(('Modelo','Referencia','Tallas','Cantidad','Precio unitario','Subtotal guardado'),filas)
        estados = {k:v for k,v in ESTADOS_COTIZACION.items() if k in {registro['estado'],*TRANSICIONES[registro['estado']]}}
        html += '<div class="form-grid">' + selector('estado','Estado de la cotización',estados,datos.get('estado',registro['estado']))
        for c,label,anterior in [('costo_entrega','Costo de entrega',registro['entrega']),('descuento','Descuento',registro['descuento'])]: html += campo(c,label,datos.get(c,f'{anterior//100}.{anterior%100:02d}'),extra='inputmode="decimal"',limite=12)
        html += area('notas_internas','Notas internas (no aparecen en la propuesta descargada)',datos.get('notas_internas',registro['notas_internas']),1000) + '</div>'
        html += f'<p class="total-admin">Total guardado: <strong>{e(soles(registro["total"]))}</strong></p><p>Aceptar una cotización registra la decisión comercial; las reservas por fechas se implementarán por separado.</p><button class="primario" type="submit">Guardar propuesta y estado</button></form>'
        html += f'<div class="acciones-admin"><a href="/admin/cotizaciones/descargar?id={registro["id"]}">Descargar propuesta (.txt)</a><a href="/admin/cotizaciones/ver?id={registro["id"]}">Recargar datos guardados</a><a href="/admin/cotizaciones">← Volver a cotizaciones</a></div>'
        return html + self.historial(historial)

    def usuarios(self, registros, csrf, datos=None):
        datos = datos or {}
        filas = []
        for u in registros:
            accion = f'<form action="/admin/usuarios/estado" method="post">{oculto("csrf",csrf)}{oculto("id",u["id"])}{oculto("activo",0 if u["activo"] else 1)}<button type="submit">{"Desactivar" if u["activo"] else "Activar"}</button></form>'
            filas.append((e(u['usuario']),e(u['nombre']),e(ROLES[u['rol']]),'Activo' if u['activo'] else 'Desactivado',accion))
        html = tabla(('Usuario','Nombre','Rol','Acceso','Acción'),filas)
        html += '<section class="panel-admin"><h2>Crear acceso del personal</h2><p>Ventas gestiona cotizaciones y consulta productos e inventario. Almacén gestiona unidades. Administración controla todos los módulos.</p><form action="/admin/usuarios/crear" method="post">' + oculto('csrf',csrf) + '<div class="form-grid">'
        html += campo('usuario','Usuario',datos.get('usuario',''),requerido=True,limite=40,extra='autocomplete="off"') + campo('nombre','Nombre',datos.get('nombre',''),requerido=True,limite=80) + selector('rol','Rol',ROLES,datos.get('rol','ventas'))
        html += campo('clave','Contraseña','',tipo='password',requerido=True,limite=128,extra='minlength="12" autocomplete="new-password"') + campo('confirmar','Repite la contraseña','',tipo='password',requerido=True,limite=128,extra='minlength="12" autocomplete="new-password"')
        return html + '</div><button class="primario" type="submit">Crear usuario</button></form></section>'
