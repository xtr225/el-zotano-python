"""Orientación local por intenciones, contexto limitado y datos reales del negocio.

No utiliza un proveedor de IA externo, no guarda conversaciones y no confirma stock.
"""
import re
from urllib.parse import urlencode
from modelos.cotizacion import SERVICIOS, enlace_whatsapp
from servicios.catalogo import normalizar


class ServicioAsistente:
    def __init__(self, catalogo, contacto, conocimiento):
        self.catalogo = catalogo
        self.contacto = contacto
        self.conocimiento = conocimiento
        self.saludo = conocimiento['saludo']

    def contexto_valido(self, contexto):
        salida = {}
        if isinstance(contexto, dict):
            referencia = contexto.get('referencia')
            if isinstance(referencia, str) and self.catalogo.repositorio.obtener(referencia):
                salida['referencia'] = referencia
            if isinstance(contexto.get('servicio'), str) and contexto['servicio'] in SERVICIOS:
                salida['servicio'] = contexto['servicio']
        return salida

    def responder(self, mensaje, contexto=None):
        if not isinstance(mensaje, str) or not mensaje.strip() or len(mensaje) > 500 or any((ord(c) < 32 and c not in '\n\r\t') or 0xD800 <= ord(c) <= 0xDFFF for c in mensaje):
            raise ValueError('Escribe una consulta de entre 1 y 500 caracteres.')
        ctx = self.contexto_valido(contexto)
        texto = normalizar(mensaje.strip())
        opciones = ['Ver modelos', 'Consultar alquiler', 'Pedidos para grupos', 'Hablar con el negocio']
        enlaces = []
        modelos = []

        def terminar(respuesta, siguientes=None):
            return {'texto': respuesta, 'opciones': siguientes or opciones, 'enlaces': enlaces,
                    'modelos': modelos, 'contexto': ctx}

        def enlace_cotizar():
            parametros = {k: ctx[k] for k in ('referencia', 'servicio') if k in ctx}
            return '/cotizar' + ('?' + urlencode(parametros) if parametros else '')

        def tarjeta(r):
            return {'referencia': r.identificador_local, 'nombre': r.nombre,
                    'imagen': r.miniatura or r.imagen, 'url': '/trajes/' + r.identificador_local}

        encontrada = None
        identificador = re.search(r'(?<!\w)ref[\s-]*(\d{1,3})(?!\d)', texto)
        nombre = re.search(r'(estreno|traje\s+folklorico)\s+(\d{1,2})', texto)
        if identificador:
            encontrada = self.catalogo.repositorio.obtener(f'ref-{int(identificador[1]):03d}')
        elif nombre:
            resultados = self.catalogo.buscar(nombre.group())
            encontrada = resultados[0] if resultados else None
        if identificador or nombre:
            if encontrada is None:
                ctx.pop('referencia', None)
                enlaces.append({'texto':'Explorar el catálogo','url':'/catalogo#referencias'})
                return terminar('No encuentro esa referencia en nuestro catálogo. Puedes buscar por nombre o por una referencia como REF-021. ¿Quieres explorar los modelos?')
            ctx['referencia'] = encontrada.identificador_local
        referencia = self.catalogo.repositorio.obtener(ctx.get('referencia',''))

        if re.search(r'\b(humano|persona|asesor|whatsapp|negocio|contacto|telefono|llamar)\b', texto):
            enlaces.append({'texto':'Escribir por WhatsApp','url':enlace_whatsapp(self.contacto['whatsapp'])})
            return terminar(f'Puedes conversar directamente con El Zótano en {self.contacto["whatsapp_mostrar"]}. El negocio confirmará precios, disponibilidad y condiciones. El enlace abre WhatsApp; tú decides cuándo enviar tu mensaje.')
        if re.search(r'\b(horario|horarios|abren|atienden|abierto|hora|horas)\b', texto):
            return terminar(f'El horario publicado es {self.contacto["horario"]}. Si necesitas coordinar una visita especial, consulta con el negocio.')
        if any(p in texto for p in ('direccion','ubicacion','donde','llegar','tienda')):
            enlaces.append({'texto':'Cómo llegar','url':self.contacto['mapa_enlace']})
            return terminar(f'Estamos en {self.contacto["direccion"]}. Puedes acercarte para consultar diseños, medidas y condiciones.')
        if re.search(r'\b(galeria|album)\b', texto):
            enlaces.append({'texto':'Explorar la galería','url':'/galeria'})
            return terminar('En la galería puedes filtrar las fotografías del álbum y ampliarlas. Para elegir un traje y preparar una cotización, utiliza las referencias del catálogo.')
        if 'servicios' in texto:
            enlaces.append({'texto':'Conocer los servicios','url':'/servicios'})
            return terminar('Puedes consultar alquiler, venta y confección a medida. En Servicios encontrarás qué datos preparar para cada opción; las condiciones de tu pedido se confirman con el negocio.')
        if re.search(r'\b(nosotros|historia)\b', texto) or texto in {'taller', 'conocer el taller'}:
            enlaces.extend([{'texto':'Conocer El Zótano','url':'/nosotros'}, {'texto':'Explorar el taller','url':'/taller'}])
            return terminar('Conoce el trabajo de El Zótano en la página Nosotros y explora las fotografías de sus bordados en Taller. Si imaginas un diseño propio, prepara una consulta de confección.')
        if 'preguntas frecuentes' in texto:
            enlaces.append({'texto':'Resolver mis dudas','url':'/preguntas'})
            return terminar('Encontrarás orientación sobre cotizaciones, medidas, fechas, accesorios y entregas en Preguntas frecuentes. También puedes escribirme tu duda aquí.')
        if re.search(r'\b(precio|precios|cuanto|cuesta|costo|costos|stock|disponible|disponibilidad)\b', texto):
            enlaces.append({'texto':'Preparar mi consulta','url':enlace_cotizar()})
            detalle = f' de {referencia.nombre} ({referencia.identificador_local.upper()})' if referencia else ''
            return terminar(f'El precio y la disponibilidad{detalle} los confirma el negocio según el servicio, las fechas y la cantidad. Puedo ayudarte a preparar la consulta con esos datos. No tengo un inventario en tiempo real.', ['Consultar alquiler','Consultar venta','Confección a medida','Hablar con el negocio'])
        if any(p in texto for p in ('incluye','incluido','accesorio','piezas','componentes')):
            if referencia and (referencia.piezas or referencia.accesorios):
                respuesta = f'Para {referencia.nombre}, la ficha indica estas piezas: {", ".join(referencia.piezas) or "por confirmar"}. Accesorios: {", ".join(referencia.accesorios) or "por confirmar"}. Confirma el conjunto de tu pedido con el negocio.'
            else:
                respuesta = 'Las piezas y accesorios pueden variar por modelo. Pide confirmar la relación de prendas, tocado, máscara, botas y otros componentes que correspondan; no todos están incluidos automáticamente.'
            enlaces.append({'texto':'Consultar este diseño' if referencia else 'Elegir un modelo','url':enlace_cotizar() if referencia else '/catalogo'})
            return terminar(respuesta)

        for servicio, palabras in (('alquiler',('alquiler','alquilar','rentar')),('venta',('venta','comprar','compra')),('confeccion',('confeccion','a medida','fabricar','personalizado'))):
            if any(p in texto for p in palabras):
                ctx['servicio'] = servicio
                requisitos = {'alquiler':'la fecha del evento, el recojo, la devolución, las tallas y la cantidad',
                              'venta':'el modelo, las tallas y la cantidad; la fecha del evento es opcional',
                              'confeccion':'la fecha del evento, las tallas, la cantidad y tus preferencias de diseño'}[servicio]
                enlaces.append({'texto':f'Preparar consulta de {SERVICIOS[servicio].lower()}','url':enlace_cotizar()})
                if referencia:
                    modelos.append(tarjeta(referencia))
                return terminar(f'Para consultar {SERVICIOS[servicio].lower()}, indica {requisitos}. Añade la ciudad y cómo quieres coordinar la entrega. El negocio confirmará si puede atender tu solicitud.', ['Ver modelos','Qué medidas necesito','Pedidos para grupos','Hablar con el negocio'])

        for pregunta in self.conocimiento['preguntas']:
            if any(clave in texto for clave in pregunta['claves']):
                enlaces.append({'texto':'Preparar mi cotización','url':enlace_cotizar()})
                if pregunta['id'] in {'condiciones','proceso'}:
                    enlaces.append({'texto':'Cómo coordinar el pedido','url':'/como-alquilar'})
                return terminar(pregunta['respuesta'])

        danza = next((d for d in self.catalogo.danzas.listar() if normalizar(d.nombre).replace(' punena','') in texto or d.slug.replace('-',' ') in texto), None)
        if danza:
            confirmados = self.catalogo.buscar(categoria=danza.slug)
            enlaces.append({'texto':f'Conocer {danza.nombre}','url':f'/danzas?danza={danza.slug}#coleccion'})
            if confirmados:
                modelos.extend(tarjeta(r) for r in confirmados[:3])
                return terminar(f'Estos son modelos clasificados como {danza.nombre}. Revisa sus fichas y consulta las opciones para tu presentación.')
            enlaces.append({'texto':'Ver fotografías del catálogo','url':'/catalogo#referencias'})
            return terminar(f'Puedo orientarte sobre {danza.nombre}. El taller puede ayudarte a identificar el personaje y diseño que buscas. Elige una fotografía para consultar si corresponde a esta danza y qué opciones hay para tu presentación.')
        if referencia and (encontrada or any(p in texto for p in ('modelo','traje','diseño','verlo','ese'))):
            modelos.append(tarjeta(referencia))
            enlaces.append({'texto':'Cotizar este modelo','url':enlace_cotizar()})
            return terminar(f'Encontré {referencia.nombre}, referencia {referencia.identificador_local.upper()}. Puedes abrir su ficha o preparar una consulta. ¿Lo necesitas para alquiler, venta o confección?', ['Consultar alquiler','Consultar venta','Confección a medida','Qué incluye'])
        if any(p in texto for p in ('catalogo','modelos','trajes','vestido','busco','buscar','ver')):
            modelos.extend(tarjeta(r) for r in self.catalogo.repositorio.listar()[:3])
            enlaces.append({'texto':'Explorar todos los modelos','url':'/catalogo#referencias'})
            return terminar('Puedes explorar las fotografías, ampliar sus detalles y reunir varios modelos en «Mi cotización». Si ya conoces una referencia, escríbela aquí, por ejemplo REF-021.')
        if texto in {'hola','buenas','buenos dias','buenas tardes','buenas noches','ayuda','inicio','menu','gracias'}:
            return terminar(self.saludo)
        return terminar('No tengo información suficiente para responder esa consulta. Puedo orientarte sobre modelos, alquiler, venta, confección, medidas, pedidos para grupos y ubicación. Para condiciones especiales, conversemos con el negocio.')
