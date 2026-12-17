"""Vistas HTML: recibe datos, escapa valores y utiliza plantillas locales."""
import json
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode
from modelos.cotizacion import COMUNES, ENTREGAS, MAX_MODELOS, SERVICIOS, SolicitudCotizacion, campo_linea, enlace_whatsapp, hoy_peru
from modelos.danza import Danza
from presentacion.navegacion import menu_principal, migas
from servicios.cotizacion import borrador


def tema_danza(danza: Danza) -> str:
    """Variables CSS de presentación; Danza conserva solo datos culturales."""
    return ';'.join(f'--danza-{nombre}:{color}' for nombre,color in danza.paleta.items())

class Renderizador:

    def __init__(self, directorio_plantillas, contacto, album, publicacion, chat_saludo="Hola, ¿cómo podemos ayudarte?"):
        self.directorio_plantillas = directorio_plantillas
        self.contacto = contacto
        self.album = album
        self.publicacion = publicacion
        self.chat_saludo = chat_saludo

    def icono(self, nombre: str) -> str:
        trazos = {'menu': '<path d="M4 6h16M4 12h16M4 18h16"/>', 'whatsapp': '<path d="M20 11.6a8 8 0 0 1-11.8 7l-4.6 1.3 1.3-4.5A8 8 0 1 1 20 11.6Z"/><path d="M8.4 7.9c.3 3.9 2.1 5.9 6 7.1l1.2-1.6-2.2-1-1 .8a8 8 0 0 1-2.8-2.8l.8-.9-1-2.2Z"/>', 'traje': '<path d="m8 3-5 3 2 5 3-1v11h8V10l3 1 2-5-5-3a4 4 0 0 1-8 0Z"/>', 'tienda': '<path d="M4 10v11h16V10M3 10l2-7h14l2 7M3 10c1.5 2 3 2 4.5 0 1.5 2 3 2 4.5 0 1.5 2 3 2 4.5 0 1.5 2 3 2 4.5 0M9 21v-7h6v7"/>', 'tijeras': '<circle cx="5" cy="6" r="3"/><circle cx="5" cy="18" r="3"/><path d="m7.5 7.5 13 12M7.5 16.5l13-12M13 12l-3-3"/>', 'pin': '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/>', 'mail': '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 6 9 7 9-7"/>', 'reloj': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', 'facebook': '<path d="M14 21v-8h3l.5-4H14V7c0-1 .5-2 2-2h2V2h-3c-4 0-5 2-5 5v2H7v4h3v8"/>', 'instagram': '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>', 'tiktok': '<path d="M14 3v12a5 5 0 1 1-5-5M14 3c1 4 3 5 7 5"/>'}
        return f'<svg class="icono" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{trazos[nombre]}</svg>'

    def redes_sociales(self) -> str:
        return ''.join((f'<a href="{escape(self.contacto[nombre])}" target="_blank" rel="noopener noreferrer" aria-label="{nombre.title()}">{self.icono(nombre)}</a>' for nombre in ('facebook', 'instagram', 'tiktok')))

    def inicio(self) -> str:
        return self.contenido_editorial('inicio.html')

    def plantilla(self, archivo_plantilla: str, **valores: str) -> str:
        return Template((self.directorio_plantillas / archivo_plantilla).read_text(encoding='utf-8')).substitute(valores)

    def contenido_editorial(self, archivo):
        valores = {clave: escape(self.contacto[clave]) for clave in ('direccion', 'email', 'horario', 'mapa', 'mapa_enlace')}
        valores.update(whatsapp=escape(enlace_whatsapp(self.contacto['whatsapp'])), telefono=escape(self.contacto['whatsapp_mostrar']), redes=self.redes_sociales())
        for nombre in ('alquiler', 'venta', 'confeccion', 'pin', 'mail', 'reloj', 'whatsapp'):
            valores['icono_' + nombre] = self.icono({'alquiler': 'traje', 'venta': 'tienda', 'confeccion': 'tijeras'}.get(nombre, nombre))
        return self.plantilla(archivo, **valores)

    def galeria(self, contexto):
        tarjetas = []
        for foto in contexto['fotografias']:
            imagen, titulo, texto = (escape(foto[c]) for c in ('imagen', 'titulo', 'texto'))
            tarjetas.append(f'<article class="galeria-item"><a href="{imagen}" data-ampliar data-titulo="{titulo}" aria-label="Ampliar fotografía de {titulo}"><img src="{imagen}" alt="{titulo} en el álbum de El Zótano" width="600" height="800" loading="lazy"><span class="zoom-indicador">Ampliar ⤢</span></a><div><h2>{titulo}</h2><p>{texto}</p><a href="/catalogo">Explorar los trajes →</a></div></article>')
        return self.plantilla('galeria.html', fotografias=''.join(tarjetas), opciones=self.opciones(contexto['opciones'], contexto['tema']), resumen=f"{len(tarjetas)} de {contexto['total']} fotografías")

    def danzas_puno(self, danzas, seleccionada=None):
        tarjetas = ''.join(self.tarjeta_danza(d, d == seleccionada, '/danzas') for d in danzas)
        detalle = self.detalle_danza(seleccionada, '/catalogo#referencias') if seleccionada else ''
        return self.plantilla('danzas.html', danzas=tarjetas, detalle=detalle)

    def pagina(self, titulo: str, contenido: str, danza: Danza | None=None, ruta: str='', descripcion: str='', imagen: str='/estaticos/img/hero/portada.webp') -> bytes:
        tema = tema_danza(danza) if danza else ''
        descripcion = descripcion or f'{titulo}. Bordados El Zótano en Puno: consulta trajes folclóricos, tallas, alquiler, venta y confección para tu agrupación.'
        publica = self.publicacion.url_publica()
        canonical = publica + ruta if publica and ruta else ''
        metadatos = '<meta property="og:type" content="website"><meta property="og:locale" content="es_PE">'
        if canonical:
            metadatos += f'<link rel="canonical" href="{escape(canonical)}"><meta property="og:url" content="{escape(canonical)}">'
        if publica:
            metadatos += f'<meta property="og:image" content="{escape(publica + imagen)}">'
        if publica and ruta == '/':
            datos = {'@context': 'https://schema.org', '@type': 'ClothingStore', 'name': 'Bordados El Zótano', 'url': publica, 'image': publica + imagen, 'telephone': '+' + self.contacto['whatsapp'], 'email': self.contacto['email'], 'openingHours': 'Mo-Sa 09:00-19:00', 'address': {'@type': 'PostalAddress', 'streetAddress': self.contacto['direccion'], 'addressLocality': 'Puno', 'addressCountry': 'PE'}, 'sameAs': [self.contacto[c] for c in ('facebook', 'instagram', 'tiktok')]}
            metadatos += '<script type="application/ld+json">' + json.dumps(datos, ensure_ascii=False).replace('<', '\\u003c') + '</script>'
        return self.plantilla('base.html', titulo=escape(titulo), contenido=contenido, tema=escape(tema), descripcion=escape(descripcion), metadatos=metadatos, robots='index, follow' if self.publicacion.indexable() and ruta and ruta not in {'/cotizar', '/asistente'} else 'noindex, nofollow', whatsapp=escape(enlace_whatsapp(self.contacto['whatsapp'])), telefono=escape(self.contacto['whatsapp_mostrar']), direccion=escape(self.contacto['direccion']), email=escape(self.contacto['email']), redes=self.redes_sociales(), anio=str(hoy_peru().year), icono_menu=self.icono('menu'), icono_whatsapp=self.icono('whatsapp'), chat=self.panel_chat(ruta), navegacion=menu_principal(ruta), migas=migas(ruta,titulo), actual_cotizacion=' aria-current="page"' if ruta == '/cotizar' else '').encode('utf-8')

    def muestras_paleta(self, danza: Danza) -> str:
        muestras = ''.join((f'<span class="muestra" style="background:{danza.paleta[color]}" aria-hidden="true"></span>' for color in ('principal', 'secundario', 'detalle')))
        return f'<div class="paleta">{muestras}<span>{escape(danza.paleta_nombre)}</span></div>'

    def tarjeta_danza(self, danza: Danza, seleccionada: bool=False, destino='/catalogo') -> str:
        actual = ' aria-current="true"' if seleccionada else ''
        return f'<article class="danza-card" id="{danza.slug}" style="{escape(tema_danza(danza))}"><div class="cinta-danza" aria-hidden="true"></div><div class="danza-card-contenido"><p class="danza-subtitulo">{escape(danza.subtitulo)}</p><h3>{escape(danza.nombre)}</h3><p>{escape(danza.resumen)}</p>{self.muestras_paleta(danza)}<a class="enlace-danza" href="{escape(destino)}?danza={danza.slug}#coleccion"{actual}>Explorar {escape(danza.nombre)} <span aria-hidden="true">↗</span></a></div></article>'

    def detalle_danza(self, danza: Danza, enlace_catalogo='#referencias') -> str:
        fuentes = ''.join((f'''<li><a href="{escape(f['url'])}" target="_blank" rel="noopener noreferrer">{escape(f['titulo'])}</a></li>''' for f in danza.fuentes))
        return f'<section class="detalle-danza" id="coleccion" style="{escape(tema_danza(danza))}" aria-labelledby="titulo-danza"><p class="danza-subtitulo">Conoce la danza</p><h2 id="titulo-danza">{escape(danza.nombre)}</h2><p>{escape(danza.detalle)}</p>{self.muestras_paleta(danza)}<p class="inspiracion">{escape(danza.inspiracion)}</p><details class="fuentes"><summary>Fuentes culturales</summary><ul>{fuentes}</ul></details><div class="coleccion-pendiente"><strong>Encuentra tu próxima presentación</strong><p>Explora las fotografías del catálogo y consulta por el diseño que te interesa.</p><a href="{escape(enlace_catalogo)}">Ver los trajes</a></div></section>'

    def tarjeta(self, referencia) -> str:
        nombre = escape(referencia.nombre)
        identificador = escape(referencia.identificador_local)
        return f'<article class="tarjeta"><a class="foto-producto" href="{escape(referencia.imagen)}" data-ampliar data-titulo="{nombre}" aria-label="Ampliar {nombre}">{self.imagen_adaptable(referencia, nombre)}<span class="zoom-indicador">Ampliar ⤢</span></a><div class="tarjeta-texto"><span class="referencia-producto">{identificador.upper()}</span><h3>{nombre}</h3><a class="boton" href="/trajes/{identificador}" aria-label="Ver ficha de {nombre}">Ver traje y cotizar →</a><button type="button" class="agregar-modelo" data-agregar="{identificador}" data-nombre="{nombre}" hidden>+ Agregar a mi cotización</button></div></article>'

    def imagen_adaptable(self, referencia, nombre: str, ficha: bool=False) -> str:
        src = referencia.imagen_mediana if ficha else referencia.miniatura
        src = src or referencia.imagen
        variantes = ''
        if referencia.miniatura and referencia.imagen_mediana:
            variantes = f''' srcset="{escape(referencia.miniatura)} 480w, {escape(referencia.imagen_mediana)} 960w" sizes="{('(max-width: 850px) 90vw, 48vw' if ficha else '(max-width: 600px) 90vw, (max-width: 850px) 45vw, 30vw')}"'''
        return f'''<img src="{escape(src)}"{variantes} alt="{nombre}" loading="{('eager' if ficha else 'lazy')}" decoding="async" width="900" height="1200">'''

    def opciones(self, valores: dict[str, str], actual: str, vacio: str | None=None) -> str:
        lista = {'': vacio, **valores} if vacio is not None else valores
        return ''.join((f'''<option value="{escape(clave)}"{(' selected' if clave == actual else '')}>{escape(nombre)}</option>''' for clave, nombre in lista.items()))

    def grupo_referencias(self, referencias, coleccion: str, titulo: str) -> str:
        grupo = [r for r in referencias if r.coleccion == coleccion]
        if not grupo:
            return ''
        return f"""<h3 class="titulo-grupo">{escape(titulo)}</h3><div class="rejilla">{''.join((self.tarjeta(r) for r in grupo))}</div>"""

    def filtros_catalogo(self, buscar, coleccion, orden, danza, categoria='todas', categorias=None):
        contexto = {'danza': danza} if danza else {}
        activos = {**contexto, 'buscar': buscar, 'coleccion': coleccion, 'orden': orden, 'categoria': categoria}
        chips = []
        for campo, valor, nombre in [('buscar', buscar, f'Búsqueda: {buscar}'), ('coleccion', coleccion, {'estrenos': 'Estrenos', 'general': 'Trajes folclóricos'}.get(coleccion, '')), ('categoria', categoria, (categorias or {}).get(categoria, categoria)), ('orden', orden, 'Orden por nombre')]:
            if not valor or valor in {'todas', 'original'}:
                continue
            restantes = {k: v for k, v in activos.items() if k != campo and v and (v not in {'todas', 'original'})}
            url = '/catalogo' + ('?' + urlencode(restantes) if restantes else '') + '#referencias'
            chips.append(f'<a class="filtro-activo" href="{escape(url)}" aria-label="Quitar {escape(nombre)}">{escape(nombre)} <span aria-hidden="true">×</span></a>')
        campo_danza = f'<input type="hidden" name="danza" value="{escape(danza)}">' if danza else ''
        limpiar = '/catalogo' + ('?' + urlencode(contexto) if contexto else '') + '#referencias'
        categoria_html = ''
        if categorias and any((k not in {'todas', 'sin-clasificar'} for k in categorias)):
            categoria_html = '<p class="campo"><label for="categoria">Danza del traje</label><select id="categoria" name="categoria">' + self.opciones(categorias, categoria) + '</select></p>'
        elif categoria != 'todas':
            categoria_html = f'<input type="hidden" name="categoria" value="{escape(categoria)}">'
        formulario = f'<details class="filtros-desplegables" id="filtros-catalogo" open><summary>Buscar y filtrar <span>Nombre, colección y orden</span></summary><form class="formulario filtros" action="/catalogo#referencias" method="get">{campo_danza}<p class="campo"><label for="buscar">Buscar por nombre o referencia</label><input id="buscar" name="buscar" type="search" maxlength="120" value="{escape(buscar)}" placeholder="Ej.: Estreno 1 o REF-021"></p><p class="campo"><label for="coleccion-filtro">Colección</label><select id="coleccion-filtro" name="coleccion">' + self.opciones({'todas': 'Todas', 'estrenos': 'Estrenos', 'general': 'Trajes folclóricos'}, coleccion) + '</select></p>' + categoria_html + '<p class="campo"><label for="orden">Ordenar</label><select id="orden" name="orden">' + self.opciones({'original': 'Orden del catálogo', 'nombre': 'Nombre'}, orden) + f'</select></p><div class="acciones"><button class="boton" type="submit">Buscar</button><a href="{escape(limpiar)}">Limpiar filtros</a></div></form></details>'
        return formulario + ('<nav class="filtros-activos" aria-label="Filtros aplicados">' + ''.join(chips) + '</nav>' if chips else '')

    def ficha_referencia(self, referencia) -> str:

        def lista(valores, vacio):
            return ', '.join((escape(v) for v in valores)) if valores else vacio
        datos = {'Personaje': escape(referencia.personaje) if referencia.personaje else 'Consulta el personaje y la danza de este modelo.', 'Servicios para este modelo': lista([SERVICIOS[s] for s in referencia.servicios if s in SERVICIOS], 'Consulta las opciones de alquiler, venta o confección.'), 'Piezas incluidas': lista(referencia.piezas, 'Solicita la relación de piezas que incluye el traje.'), 'Accesorios': lista(referencia.accesorios, 'Confirma si tocados, máscaras, botas u otros accesorios se cotizan por separado.'), 'Tallas y medidas': escape(referencia.medidas) if referencia.medidas else 'Indica pecho, cintura, cadera, estatura y tallas de los participantes para recibir orientación.', 'Colores': lista(referencia.colores, 'Consulta colores y variantes disponibles para este diseño.'), 'Plazo de confección': escape(referencia.plazo_confeccion) if referencia.plazo_confeccion else 'Se confirma según diseño, cantidad y fecha solicitada.', 'Precio y disponibilidad': 'Se confirman con el negocio según servicio, fechas y cantidad.'}
        galeria = ''.join((f'<a class="foto-adicional" href="{escape(foto)}" data-ampliar data-titulo="{escape(referencia.nombre)} · vista {n}" aria-label="Ampliar vista {n}"><img src="{escape(foto)}" alt="{escape(referencia.nombre)} · vista {n}" loading="lazy"></a>' for n, foto in enumerate(referencia.galeria, 2)))
        video = f'<p><a href="{escape(referencia.video)}" target="_blank" rel="noopener noreferrer">Ver video de este modelo ↗</a></p>' if referencia.video.startswith('https://') else ''
        return self.plantilla('detalle.html', nombre=escape(referencia.nombre), referencia=escape(referencia.identificador_local.upper()), coleccion='Estrenos' if referencia.coleccion == 'estrenos' else 'Trajes folclóricos', enlace_cotizar=f"/cotizar?{urlencode({'referencia': referencia.identificador_local})}", imagen=escape(referencia.imagen), foto=self.imagen_adaptable(referencia, escape(referencia.nombre), True), galeria=galeria, video=video, descripcion=escape(referencia.descripcion) if referencia.descripcion else 'Aprecia el bordado y prepara tu consulta con los detalles de tu presentación.', datos_ficha=''.join((f'<dt>{titulo}</dt><dd>{valor}</dd>' for titulo, valor in datos.items())), identificador=escape(referencia.identificador_local))

    def formulario_cotizar(self, referencias, datos: dict[str, str] | None=None, errores: dict[str, str] | None=None) -> str:
        valores = borrador(datos)
        errores = errores or {}
        resumen = ''
        if errores:
            enlaces = ''.join((f'<li><a href="#{escape(campo)}">{escape(error)}</a></li>' for campo, error in errores.items()))
            resumen = f'<div class="errores" role="alert"><h2>Revisa los datos de la consulta</h2><ul>{enlaces}</ul></div>'
        marcadores = {}
        for campo in (*COMUNES, 'lineas'):
            marcadores[campo] = escape(str(valores[campo]))
            marcadores[f'error_{campo}'] = f'<span class="error-campo" id="error-{campo}">{escape(errores[campo])}</span>' if campo in errores else ''
            marcadores[f'atributos_{campo}'] = f' aria-invalid="true" aria-describedby="error-{campo}"' if campo in errores else ''
        filas = []
        for n in range(1, int(valores['lineas']) + 1):
            campos = []
            for campo, etiqueta in (('referencia', 'Traje'), ('talla', 'Talla o tallas solicitadas'), ('cantidad', 'Cantidad de trajes')):
                clave = campo_linea(campo, n)
                atributos = f' aria-invalid="true" aria-describedby="error-{clave}"' if clave in errores else ''
                error = f'<span class="error-campo" id="error-{clave}">{escape(errores[clave])}</span>' if clave in errores else ''
                if campo == 'referencia':
                    control = f'<select id="{clave}" name="{clave}" required{atributos}>' + self.opciones({r.identificador_local: f'{r.nombre} · {r.identificador_local.upper()}' for r in referencias}, valores[clave], 'Selecciona un traje') + '</select>'
                else:
                    extra = 'type="number" min="1" max="9999" step="1"' if campo == 'cantidad' else 'type="text" maxlength="60" placeholder="Ej.: 4 M y 2 L, o por definir"'
                    control = f'<input id="{clave}" name="{clave}" {extra} value="{escape(valores[clave])}" required{atributos}>'
                campos.append(f'<p class="campo campo-{campo}"><label for="{clave}">{etiqueta} <span aria-hidden="true">*</span></label>{control}{error}</p>')
            quitar = f'<button type="submit" name="quitar" value="{n}" formaction="/cotizar/quitar#modelos" formnovalidate aria-label="Quitar modelo {n}">Quitar modelo</button>' if int(valores['lineas']) > 1 else ''
            filas.append(f"""<fieldset class="modelo-consulta"><legend>Modelo {n}</legend><div class="campos-modelo">{''.join(campos)}</div>{quitar}</fieldset>""")
        return self.plantilla('cotizar.html', errores=resumen, **marcadores, modelos=''.join(filas), agregar_desactivado=' disabled' if int(valores['lineas']) >= MAX_MODELOS else '', opciones_servicios=self.opciones(SERVICIOS, valores['servicio'], 'Selecciona un servicio'), opciones_entrega=self.opciones(ENTREGAS, valores['entrega'], 'Selecciona una modalidad'), minimo_fecha=hoy_peru().isoformat(), fecha_obligatoria=' required' if valores['servicio'] in {'alquiler', 'confeccion'} else '', alquiler_obligatorio=' required' if valores['servicio'] == 'alquiler' else '', resumen_lateral=self.resumen_cotizacion(valores, referencias))

    def resultado_cotizacion(self, solicitud: SolicitudCotizacion, token='', datos=None, error='') -> str:
        datos = datos or {}
        campos = ''.join(f'<input type="hidden" name="{escape(campo)}" value="{escape(valor)}">' for campo, valor in solicitud.campos().items())
        controles = ''.join(f'<p class="campo"><label for="registro-{c}">{nombre}</label><input id="registro-{c}" name="{c}" type="{tipo}" maxlength="{limite}" value="{escape(str(datos.get(c,'')))}"{requerido}></p>' for c,nombre,tipo,limite,requerido in [('contacto','Nombre de contacto *','text',100,' required'),('telefono','Teléfono *','tel',30,' required'),('correo','Correo (opcional)','email',150,'')])
        guardar = f'<section class="registro-consulta" aria-labelledby="titulo-registro"><h2 id="titulo-registro">¿Quieres dejar registrada tu consulta?</h2><p>El negocio podrá revisarla desde su panel. Se guardarán los modelos, las fechas y los datos de contacto que indiques para atender esta solicitud.</p><form action="/cotizar/guardar" method="post" class="formulario">{campos}<input type="hidden" name="token_solicitud" value="{escape(token)}">{controles}<label class="casilla-registro"><input name="autorizar" type="checkbox" value="1" required> Deseo registrar estos datos para que El Zótano atienda mi consulta.</label><button class="boton" type="submit">Guardar mi solicitud en El Zótano</button></form></section>'
        errores = f'<div class="errores" role="alert">{escape(error)}</div>' if error else ''
        return self.plantilla('solicitud.html', nombre=escape(solicitud.nombre), mensaje=escape(solicitud.mensaje()), campos=campos, whatsapp=escape(enlace_whatsapp(self.contacto['whatsapp'], solicitud.mensaje())), telefono=escape(self.contacto['whatsapp_mostrar']), registro=guardar, errores_registro=errores)

    def consulta_registrada(self, registro, solicitud):
        mensaje = solicitud.mensaje() + '\nCódigo de consulta: ' + registro['codigo']
        return self.plantilla('consulta_registrada.html', codigo=escape(registro['codigo']), whatsapp=escape(enlace_whatsapp(self.contacto['whatsapp'],mensaje)))

    def catalogo(self, contexto):
        buscar, coleccion, orden, categoria = contexto['filtros']
        referencias = contexto['referencias']
        return self.plantilla('catalogo.html', detalle=self.detalle_danza(contexto['danza']) if contexto['danza'] else '', filtros=self.filtros_catalogo(buscar, coleccion, orden, contexto['slug'], categoria, contexto['categorias']), resumen=f"{len(referencias)} de {contexto['total']} referencias", sin_resultados='<div class="sin-resultados" role="status"><h3>No encontramos referencias con esos filtros.</h3><p>Prueba otro nombre o una referencia como REF-021.</p><div class="acciones"><a class="boton" href="/catalogo#referencias">Ver todos los modelos</a><a href="/asistente" data-abrir-chat>Ayúdame a encontrar un traje</a></div></div>' if not referencias else '', estrenos=self.grupo_referencias(referencias, 'estrenos', 'Estrenos'), trajes=self.grupo_referencias(referencias, 'general', 'Trajes folclóricos'))

    def resumen_cotizacion(self, valores, referencias):
        indice = {r.identificador_local: r for r in referencias}
        filas = []
        total = 0
        completas = True
        for n in range(1, int(valores['lineas']) + 1):
            referencia = indice.get(valores[campo_linea('referencia', n)])
            cantidad = valores[campo_linea('cantidad', n)].strip()
            valida = cantidad.isascii() and cantidad.isdigit() and (1 <= len(cantidad) <= 4) and (1 <= int(cantidad) <= 9999)
            if valida:
                total += int(cantidad)
            else:
                completas = False
            nombre = referencia.nombre if referencia else f'Modelo {n}: por elegir'
            talla = valores[campo_linea('talla', n)].strip() or 'Tallas por definir'
            filas.append(f"<li><strong>{escape(nombre)}</strong><span>{(escape(cantidad) if valida else 'Revisar cantidad')} traje(s) · {escape(talla)}</span></li>")
        total_texto = str(total) if completas else 'Por completar'
        servicio = SERVICIOS.get(valores['servicio'], 'Por elegir')
        return f"""<ul id="resumen-modelos">{''.join(filas)}</ul><p class="resumen-total">Total de trajes <strong id="resumen-total">{total_texto}</strong></p><dl class="resumen-datos"><dt>Servicio</dt><dd id="resumen-servicio">{escape(servicio)}</dd><dt>Evento</dt><dd id="resumen-fecha">{escape(valores['fecha'] or 'Por definir')}</dd><dt>Ciudad</dt><dd id="resumen-ciudad">{escape(valores['ciudad'] or 'Por definir')}</dd></dl>"""

    def panel_chat(self, ruta):
        referencia = ruta.removeprefix('/trajes/') if ruta.startswith('/trajes/') else ''
        return self.plantilla('componentes/chat.html', saludo=escape(self.chat_saludo), referencia=escape(referencia), whatsapp=escape(enlace_whatsapp(self.contacto['whatsapp'])), telefono=escape(self.contacto['whatsapp_mostrar']))

    def asistente(self, respuesta=None, mensaje=''):
        texto = respuesta['texto'] if respuesta else self.chat_saludo
        contexto = escape(json.dumps(respuesta['contexto'] if respuesta else {}, ensure_ascii=False))
        enlaces = ''.join((f'''<a class="boton boton-secundario" href="{escape(e['url'])}">{escape(e['texto'])}</a>''' for e in (respuesta or {}).get('enlaces', [])))
        modelos = ''.join((f'''<a class="asistente-modelo" href="{escape(r['url'])}"><img src="{escape(r['imagen'])}" alt="{escape(r['nombre'])}" width="72" height="96"><span>{escape(r['nombre'])}</span></a>''' for r in (respuesta or {}).get('modelos', [])))
        opciones = (respuesta or {}).get('opciones', ['Ver modelos', 'Consultar alquiler', 'Pedidos para grupos', 'Hablar con el negocio'])
        botones = ''.join((f'<form action="/asistente" method="post"><input type="hidden" name="contexto" value="{contexto}"><button type="submit" name="mensaje" value="{escape(opcion)}">{escape(opcion)}</button></form>' for opcion in opciones))
        return self.plantilla('asistente.html', texto=escape(texto), mensaje=escape(mensaje), contexto=contexto, enlaces=enlaces, modelos=modelos, opciones=botones)
