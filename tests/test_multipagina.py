"""Navegación multipágina, enlaces reales y exploración sin JavaScript."""
import json
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aplicacion import APLICACION
from test_servidor import ServidorTest as _Base, LectorEnlaces


class Estructura(HTMLParser):
    def __init__(self):
        super().__init__()
        self.h1 = 0
        self.activos = []
        self.main = False
        self.principal = False
        self.hojas_estilo = []
        self.estilos_incrustados = []

    def handle_starttag(self, tag, atributos):
        datos = dict(atributos)
        if tag == "link" and datos.get("rel") == "stylesheet": self.hojas_estilo.append(datos.get("href"))
        if tag == "style" or "style" in datos: self.estilos_incrustados.append(tag)
        if tag == 'h1': self.h1 += 1
        if tag == 'main': self.main = True
        if tag == 'nav' and datos.get('aria-label') == 'Navegación principal': self.principal = True
        if self.principal and tag == 'a' and datos.get('aria-current'): self.activos.append((datos['href'], datos['aria-current']))

    def handle_endtag(self, tag):
        if tag == 'nav': self.principal = False


class MultipaginaTest(unittest.TestCase):
    setUpClass = _Base.__dict__['setUpClass']
    tearDownClass = _Base.__dict__['tearDownClass']
    solicitar = _Base.solicitar
    paginas = ('/', '/catalogo', '/servicios', '/nosotros', '/taller', '/galeria', '/contacto', '/preguntas', '/danzas', '/como-alquilar', '/cotizar', '/asistente', '/trajes/ref-021')

    def test_paginas_independientes_con_titulo_unico_chat_y_head(self):
        titulos = set()
        for ruta in self.paginas:
            with self.subTest(ruta=ruta):
                estado, cabeceras, cuerpo = self.solicitar(ruta)
                texto = cuerpo.decode('utf-8')
                self.assertEqual(estado, 200)
                estructura = Estructura(); estructura.feed(texto)
                self.assertEqual(estructura.h1, 1)
                self.assertTrue(estructura.main)
                titulo = texto.split('<title>')[1].split('</title>')[0]
                self.assertNotIn(titulo, titulos); titulos.add(titulo)
                self.assertIn('id="chat-dialog"', texto)
                self.assertIn('aria-label="Ruta de navegación"', texto) if ruta != '/' else None
                self.assertEqual(cabeceras['Cache-Control'], 'no-store')
                self.assertEqual(self.solicitar(ruta, 'HEAD')[2], b'')

    def test_todas_las_paginas_comparten_un_css_externo_sin_estilos_incrustados(self):
        for ruta in (*self.paginas, "/admin", "/danzas?danza=diablada", "/catalogo?danza=morenada"):
            with self.subTest(ruta=ruta):
                estado, cabeceras, cuerpo = self.solicitar(ruta)
                if estado in {302, 303}:
                    estado, _, cuerpo = self.solicitar(cabeceras["Location"])
                self.assertEqual(estado, 200)
                estructura = Estructura()
                estructura.feed(cuerpo.decode("utf-8"))
                self.assertEqual(estructura.hojas_estilo, ["/estaticos/estilos.css"])
                self.assertEqual(estructura.estilos_incrustados, [])
        css = self.solicitar("/estaticos/estilos.css")[2].decode("utf-8")
        self.assertNotIn("@import", css)
        for ruta in ("/estaticos/admin.css", "/estaticos/experiencia.css", "/estaticos/paginas.css", "/estaticos/fuentes/poppins.css"):
            self.assertEqual(self.solicitar(ruta)[0], 404)

    def test_menu_senala_pagina_o_seccion_activa(self):
        for ruta in ('/', '/catalogo', '/servicios', '/nosotros', '/galeria', '/contacto'):
            estructura = Estructura(); estructura.feed(self.solicitar(ruta)[2].decode())
            self.assertEqual(estructura.activos, [(ruta, 'page')])
        for ruta, padre in (('/trajes/ref-021', '/catalogo'), ('/taller', '/nosotros')):
            estructura = Estructura(); estructura.feed(self.solicitar(ruta)[2].decode())
            self.assertEqual(estructura.activos, [(padre, 'location')])

    def test_enlaces_imagenes_y_anclas_internas_no_quedan_rotos(self):
        cache = {}
        def obtener(ruta):
            if ruta not in cache: cache[ruta] = self.solicitar(ruta)
            return cache[ruta]
        for pagina in self.paginas:
            lector = LectorEnlaces(); lector.feed(obtener(pagina)[2].decode())
            for href in (*lector.enlaces, *lector.imagenes, *lector.scripts):
                partes = urlsplit(href)
                if partes.scheme or partes.netloc or partes.path == '/admin': continue
                ruta = partes.path or pagina
                if partes.query: ruta += '?' + partes.query
                with self.subTest(pagina=pagina, enlace=href):
                    estado, cabeceras, cuerpo = obtener(ruta)
                    self.assertEqual(estado, 200)
                    if partes.fragment and cabeceras['Content-Type'].startswith('text/html'):
                        destino = LectorEnlaces(); destino.feed(cuerpo.decode())
                        self.assertIn(unquote(partes.fragment), destino.ids)

    def test_galeria_filtra_sin_javascript_y_rechaza_temas_desconocidos(self):
        lector = LectorEnlaces(); lector.feed(self.solicitar('/galeria')[2].decode())
        fotos = {f for f in lector.imagenes if '/album/' in f}
        self.assertEqual(len(fotos), 4)
        estado, _, cuerpo = self.solicitar('/galeria?tema=morenada')
        texto = cuerpo.decode()
        self.assertEqual(estado, 200)
        self.assertIn('1 de 4 fotografías', texto)
        self.assertIn('album-02.webp', texto)
        self.assertNotIn('album-01.webp', texto)
        self.assertIn('action="/galeria#fotografias" method="get"', texto)
        self.assertEqual(self.solicitar('/galeria?tema=no-existe')[0], 400)
        self.assertEqual(self.solicitar('/galeria?tema=%3Cscript%3E')[0], 400)

    def test_danzas_en_pagina_propia_con_fuentes_y_sin_inventario_inventado(self):
        texto = self.solicitar('/danzas')[2].decode()
        self.assertEqual(texto.count('class="danza-card '), 8)
        self.assertNotIn('<article class="tarjeta">', texto)
        self.assertIn('ni confirma trajes disponibles', texto)
        texto = self.solicitar('/danzas?danza=diablada')[2].decode()
        self.assertIn('id="titulo-danza">Diablada Puneña', texto)
        self.assertIn('Fuentes culturales', texto)
        self.assertIn('href="/catalogo#referencias"', texto)
        self.assertEqual(self.solicitar('/danzas?danza=no-existe')[0], 404)
        self.assertNotIn('class="danza-card ', self.solicitar('/catalogo')[2].decode())

    def test_publicacion_incluye_paginas_y_no_indexa_cotizacion_o_asistente(self):
        with patch.dict(APLICACION.publicacion.configuracion, {'url_publica':'https://ejemplo.test', 'indexar':True}):
            sitemap = self.solicitar('/sitemap.xml')[2].decode()
            for ruta in self.paginas:
                if ruta in {'/cotizar', '/asistente'}:
                    self.assertNotIn('<loc>https://ejemplo.test' + ruta + '</loc>', sitemap)
                    self.assertIn('content="noindex, nofollow"', self.solicitar(ruta)[2].decode())
                else:
                    self.assertIn('<loc>https://ejemplo.test' + ruta + '</loc>', sitemap)
            self.assertIn('href="https://ejemplo.test/contacto"', self.solicitar('/contacto')[2].decode())

    def test_asistente_orienta_hacia_las_nuevas_pantallas(self):
        for pregunta, destino in (('ver la galería', '/galeria'), ('qué servicios tienen', '/servicios'), ('conocer el taller', '/taller'), ('preguntas frecuentes', '/preguntas')):
            with self.subTest(pregunta=pregunta):
                respuesta = APLICACION.servicio_asistente.responder(pregunta)
                self.assertIn(destino, [e['url'] for e in respuesta['enlaces']])


del _Base

if __name__ == '__main__':
    unittest.main()
