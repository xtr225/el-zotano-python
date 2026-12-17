"""Pruebas de integracion del servidor con HTTP real y un puerto temporal."""

import json
import re
import sys
import unittest
from datetime import timedelta
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from servidor import crear_servidor
from modelos.cotizacion import hoy_peru


class LectorEnlaces(HTMLParser):
    def __init__(self):
        super().__init__()
        self.enlaces = []
        self.imagenes = []
        self.ids = []
        self.scripts = []

    def handle_starttag(self, etiqueta, atributos):
        datos = dict(atributos)
        if etiqueta == "a":
            self.enlaces.append(datos.get("href", ""))
        if etiqueta == "img" and datos.get("src"):
            self.imagenes.append(datos.get("src", ""))
        if etiqueta == "script" and datos.get("src"):
            self.scripts.append(datos["src"])
        if datos.get("id"):
            self.ids.append(datos["id"])


class ServidorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = crear_servidor(0)
        cls.hilo = Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.hilo.join(timeout=3)

    def solicitar(self, ruta, metodo="GET", datos=None, cabeceras=None):
        conexion = HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=3)
        try:
            cabeceras = dict(cabeceras or {})
            if isinstance(datos, dict):
                datos = urlencode(datos).encode("utf-8")
                cabeceras.setdefault("Content-Type", "application/x-www-form-urlencoded")
            conexion.request(metodo, ruta, body=datos, headers=cabeceras)
            respuesta = conexion.getresponse()
            return respuesta.status, dict(respuesta.getheaders()), respuesta.read()
        finally:
            conexion.close()

    def test_inicio_y_estilos_son_accesibles(self):
        for ruta, tipo in (("/", "text/html"), ("/estaticos/estilos.css", "text/css")):
            with self.subTest(ruta=ruta):
                estado, cabeceras, cuerpo = self.solicitar(ruta)
                self.assertEqual(estado, 200)
                self.assertTrue(cabeceras["Content-Type"].startswith(tipo))
                self.assertEqual(int(cabeceras["Content-Length"]), len(cuerpo))

    def test_catalogo_conserva_las_referencias_y_la_ruta_conocida(self):
        for ruta in ("/catalogo", "/catalogo.html"):
            with self.subTest(ruta=ruta):
                estado, _, cuerpo = self.solicitar(ruta)
                texto = cuerpo.decode("utf-8")
                self.assertEqual(estado, 200)
                self.assertEqual(texto.count('<article class="tarjeta">'), 21)
                self.assertIn("Traje Folklórico 19", texto)
                self.assertIn('class="foto-producto"', texto)
                self.assertNotIn("Fotografía pendiente", texto)

    def test_api_no_presenta_referencias_como_inventario(self):
        estado, _, cuerpo = self.solicitar("/api/catalogo")
        datos = json.loads(cuerpo)
        self.assertEqual(estado, 200)
        self.assertFalse(datos["es_inventario"])
        self.assertEqual(datos["estado"], "pendiente_de_validacion")
        self.assertEqual(datos["total"], 21)
        self.assertEqual(len({r["identificador_local"] for r in datos["referencias"]}), 21)

    def test_head_envia_las_cabeceras_sin_cuerpo(self):
        estado, cabeceras, cuerpo = self.solicitar("/catalogo", "HEAD")
        self.assertEqual(estado, 200)
        self.assertGreater(int(cabeceras["Content-Length"]), 0)
        self.assertEqual(cuerpo, b"")

    def test_rutas_privadas_y_recorridos_de_directorios_no_se_publican(self):
        for ruta in ("/no-existe", "/servidor.py", "/datos/referencias.json", "/estaticos/../servidor.py", "/estaticos/%2e%2e/servidor.py"):
            with self.subTest(ruta=ruta):
                estado, _, cuerpo = self.solicitar(ruta)
                self.assertEqual(estado, 404)
                self.assertNotIn(b"BaseHTTPRequestHandler", cuerpo)

    def test_danzas_tienen_fuentes_y_paletas_diferentes(self):
        estado, _, cuerpo = self.solicitar("/api/danzas")
        datos = json.loads(cuerpo)
        self.assertEqual(estado, 200)
        self.assertEqual(datos["total"], 8)
        self.assertEqual(len({d["slug"] for d in datos["danzas"]}), 8)
        self.assertEqual(len({d["paleta"]["principal"] for d in datos["danzas"]}), 8)
        self.assertEqual(datos["paletas"], "propuestas_de_diseno_no_colores_oficiales")
        for danza in datos["danzas"]:
            with self.subTest(danza=danza["slug"]):
                self.assertTrue(danza["fuentes"])
                self.assertTrue(all(f["url"].startswith("https://") for f in danza["fuentes"]))

    def test_cada_danza_muestra_su_tema_sin_reclasificar_las_referencias(self):
        _, _, cuerpo = self.solicitar("/api/danzas")
        css = self.solicitar("/estaticos/estilos.css")[2].decode("utf-8")
        for danza in json.loads(cuerpo)["danzas"]:
            with self.subTest(danza=danza["slug"]):
                estado, _, respuesta = self.solicitar(f'/catalogo?danza={danza["slug"]}')
                texto = respuesta.decode("utf-8")
                self.assertEqual(estado, 200)
                self.assertIn(f'danza-{danza["slug"]}', texto)
                regla = re.search(r"\.danza-" + re.escape(danza["slug"]) + r"\s*\{([^}]+)\}", css)
                self.assertIsNotNone(regla)
                for nombre, color in danza["paleta"].items():
                    self.assertRegex(regla.group(1), r"--danza-" + nombre + r":\s*" + re.escape(color))
                self.assertNotIn('style=', texto)
                self.assertIn(f'<h2 id="titulo-danza">{danza["nombre"]}</h2>', texto)
                self.assertIn("Fuentes culturales", texto)
                self.assertIn("Explora las fotografías del catálogo", texto)
                self.assertIn("Explora nuestros trajes", texto)
                self.assertEqual(texto.count('<article class="tarjeta">'), 21)

    def test_danza_desconocida_o_con_html_devuelve_404(self):
        for ruta in ("/catalogo?danza=no-existe", "/catalogo?danza=%3Cscript%3E"):
            with self.subTest(ruta=ruta):
                estado, _, respuesta = self.solicitar(ruta)
                self.assertEqual(estado, 404)
                self.assertNotIn(b"<script>", respuesta)

    def test_textos_de_las_paletas_conservan_contraste(self):
        def luminancia(color):
            canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            lineales = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in canales]
            return sum(c * peso for c, peso in zip(lineales, (.2126, .7152, .0722)))

        _, _, cuerpo = self.solicitar("/api/danzas")
        css = self.solicitar("/estaticos/estilos.css")[2].decode("utf-8")
        for danza in json.loads(cuerpo)["danzas"]:
            for uso in ("principal", "tinta"):
                with self.subTest(danza=danza["slug"], uso=uso):
                    valores = sorted((luminancia(danza["paleta"][uso]), luminancia(danza["paleta"]["fondo"])))
                    contraste = (valores[1] + .05) / (valores[0] + .05)
                    self.assertGreaterEqual(contraste, 4.5)

    def consulta_valida(self):
        return {"referencia": "ref-021", "servicio": "alquiler", "fecha": (hoy_peru() + timedelta(days=30)).isoformat(), "recojo": (hoy_peru() + timedelta(days=29)).isoformat(), "devolucion": (hoy_peru() + timedelta(days=31)).isoformat(), "ciudad": "Puno", "entrega": "tienda", "talla": "M y L", "cantidad": "2", "notas": "Accesorios y colores del grupo"}

    def test_busqueda_sin_tildes_mayusculas_y_por_referencia(self):
        for consulta in ("TRAJE FOLKLORICO 19", "ref-021"):
            with self.subTest(consulta=consulta):
                estado, _, cuerpo = self.solicitar("/api/catalogo?" + urlencode({"buscar": consulta}))
                datos = json.loads(cuerpo)
                self.assertEqual(estado, 200)
                self.assertEqual(datos["total"], 1)
                self.assertEqual(datos["referencias"][0]["identificador_local"], "ref-021")

    def test_filtros_conservan_coleccion_y_orden_natural(self):
        for coleccion, total in (("estrenos", 2), ("general", 19)):
            with self.subTest(coleccion=coleccion):
                estado, _, cuerpo = self.solicitar(f"/api/catalogo?coleccion={coleccion}&orden=nombre")
                datos = json.loads(cuerpo)
                self.assertEqual(estado, 200)
                self.assertEqual(datos["total"], total)
                self.assertTrue(all(r["coleccion"] == coleccion for r in datos["referencias"]))
                self.assertTrue(datos["referencias"][0]["nombre"].endswith(" 1"))
                self.assertTrue(datos["referencias"][1]["nombre"].endswith(" 2"))

    def test_busqueda_vacia_y_parametros_invalidos_no_provocan_error_interno(self):
        estado, _, cuerpo = self.solicitar("/catalogo?buscar=no-existe")
        self.assertEqual(estado, 200)
        self.assertIn("0 de 21 referencias", cuerpo.decode("utf-8"))
        self.assertIn("No encontramos referencias", cuerpo.decode("utf-8"))
        for ruta in ("/catalogo?coleccion=no-existe", "/api/catalogo?orden=incorrecto", "/catalogo?buscar=a&buscar=b"):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.solicitar(ruta)[0], 400)
        texto = self.solicitar("/catalogo?" + urlencode({"buscar": '"><script>alert(1)</script>'}))[2].decode("utf-8")
        self.assertNotIn("<script>alert(1)</script>", texto)
        self.assertIn("&lt;script&gt;", texto)

    def test_todas_las_referencias_tienen_ficha_y_enlace_de_cotizacion(self):
        referencias = json.loads(self.solicitar("/api/catalogo")[2])["referencias"]
        for referencia in referencias:
            with self.subTest(referencia=referencia["identificador_local"]):
                estado, _, cuerpo = self.solicitar("/trajes/" + referencia["identificador_local"])
                self.assertEqual(estado, 200)
                self.assertIn(referencia["nombre"], cuerpo.decode("utf-8"))
                self.assertIn(f'/cotizar?referencia={referencia["identificador_local"]}', cuerpo.decode("utf-8"))
                self.assertIn(referencia["imagen"], cuerpo.decode("utf-8"))
        self.assertEqual(self.solicitar("/trajes/no-existe")[0], 404)

    def test_formulario_preselecciona_la_referencia_y_el_servicio(self):
        estado, _, cuerpo = self.solicitar("/cotizar?referencia=ref-021&servicio=alquiler")
        texto = cuerpo.decode("utf-8")
        self.assertEqual(estado, 200)
        self.assertIn('<option value="ref-021" selected>', texto)
        self.assertIn('<option value="alquiler" selected>', texto)
        self.assertIn(f'min="{hoy_peru().isoformat()}"', texto)
        self.assertEqual(self.solicitar("/cotizar?referencia=no-existe")[0], 404)
        self.assertEqual(self.solicitar("/estaticos/interacciones.js")[0], 200)

    def test_cotizacion_prepara_whatsapp_correcto_sin_confirmar_reserva(self):
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", self.consulta_valida())
        texto = cuerpo.decode("utf-8")
        self.assertEqual(estado, 200)
        lector = LectorEnlaces()
        lector.feed(texto)
        enlace = next(e for e in lector.enlaces if "wa.me/" in e and "text=" in e)
        partes = urlsplit(enlace)
        self.assertEqual(partes.netloc, "wa.me")
        self.assertEqual(partes.path, "/51915140505")
        mensaje = parse_qs(partes.query)["text"][0]
        self.assertIn("Modelo: Traje Folklórico 19", mensaje)
        self.assertIn("Cantidad: 2", mensaje)
        self.assertIn("Talla(s): M y L", mensaje)
        self.assertIn("https://elzotano.com/img/catalog/foto19.webp", mensaje)
        self.assertIn("todavía no se ha enviado", texto)
        self.assertNotIn("Reserva confirmada", texto)

    def test_validacion_servidor_rechaza_datos_incorrectos_y_conserva_notas(self):
        casos = (
            ("referencia", "no-existe"), ("servicio", "otro"), ("fecha", ""),
            ("fecha", "2026-99-99"), ("fecha", (hoy_peru() - timedelta(days=1)).isoformat()),
            ("cantidad", "0"), ("cantidad", "1.5"), ("cantidad", "10000"),
            ("talla", ""), ("talla", "x" * 61), ("notas", "x" * 601),
        )
        for campo, valor in casos:
            with self.subTest(campo=campo, valor=valor[:30]):
                datos = self.consulta_valida()
                datos[campo] = valor
                estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
                texto = cuerpo.decode("utf-8")
                self.assertEqual(estado, 400)
                self.assertIn(f'id="error-{campo}"', texto)
                self.assertIn('aria-invalid="true"', texto)
                self.assertNotIn("Tu mensaje está listo", texto)
        datos = self.consulta_valida()
        datos["cantidad"] = "0"
        self.assertIn("Accesorios y colores del grupo", self.solicitar("/cotizar", "POST", datos)[2].decode("utf-8"))

    def test_venta_admite_fecha_por_definir(self):
        datos = self.consulta_valida()
        datos.update(servicio="venta", fecha="")
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertIn("Fecha del evento: Por definir", cuerpo.decode("utf-8"))

    def test_edicion_y_descarga_preservan_la_consulta(self):
        datos = self.consulta_valida()
        datos["notas"] = 'Azul & oro, "grupo" <especial> 🎭'
        estado, _, cuerpo = self.solicitar("/cotizar/editar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertIn("&lt;especial&gt;", cuerpo.decode("utf-8"))
        self.assertIn('value="2"', cuerpo.decode("utf-8"))
        estado, cabeceras, cuerpo = self.solicitar("/cotizar/descargar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertIn("attachment", cabeceras["Content-Disposition"])
        self.assertTrue(cabeceras["Content-Type"].startswith("text/plain"))
        self.assertIn(datos["notas"], cuerpo.decode("utf-8"))

    def test_formato_de_post_y_textos_html_se_validan(self):
        self.assertEqual(self.solicitar("/cotizar", "POST", b"{}", {"Content-Type": "application/json"})[0], 415)
        self.assertEqual(self.solicitar("/cotizar", "POST", b"x" * 17000, {"Content-Type": "application/x-www-form-urlencoded"})[0], 413)
        self.assertEqual(self.solicitar("/cotizar", "POST", b"cantidad=1&cantidad=2", {"Content-Type": "application/x-www-form-urlencoded"})[0], 400)
        datos = self.consulta_valida()
        datos["notas"] = "<script>alert('prueba')</script>"
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertNotIn("<script>alert", cuerpo.decode("utf-8"))
        self.assertIn("&lt;script&gt;", cuerpo.decode("utf-8"))

    def test_inicio_breve_y_enlaces_a_paginas_independientes(self):
        estado, _, cuerpo = self.solicitar("/")
        texto = cuerpo.decode("utf-8")
        lector = LectorEnlaces()
        lector.feed(texto)
        self.assertEqual(estado, 200)
        self.assertIn("inicio", lector.ids)
        for seccion in ("servicios", "especialidades", "nosotros", "album", "contacto", "preguntas"):
            self.assertNotIn(seccion, lector.ids)
        for ruta in ("/servicios", "/nosotros", "/galeria", "/contacto", "/preguntas", "/catalogo"):
            self.assertIn(ruta, lector.enlaces)
        self.assertFalse(any(e.startswith("/#") for e in lector.enlaces))
        self.assertEqual(len(lector.ids), len(set(lector.ids)))
        self.assertTrue(all(r.startswith("/estaticos/") for r in lector.scripts))
        self.assertNotIn("Fotografía pendiente", texto)
        self.assertIn("Av. El Sol 1767, Puno", texto)
        self.assertIn("bordados.elzotano@gmail.com", texto)

    def test_fotografias_de_paginas_y_portada_se_sirven_localmente(self):
        fotos = {"/estaticos/img/hero/portada.webp"}
        for ruta in ("/", "/nosotros", "/galeria", "/taller"):
            lector = LectorEnlaces()
            lector.feed(self.solicitar(ruta)[2].decode("utf-8"))
            fotos.update(lector.imagenes)
        self.assertGreaterEqual(len(fotos), 10)
        for foto in fotos:
            with self.subTest(foto=foto):
                estado, cabeceras, cuerpo = self.solicitar(foto, "HEAD")
                self.assertEqual(estado, 200)
                self.assertTrue(cabeceras["Content-Type"].startswith("image/"))
                self.assertGreater(int(cabeceras["Content-Length"]), 0)
                self.assertEqual(cuerpo, b"")

    def test_las_21_fotografias_del_catalogo_existen_y_corresponden_al_original(self):
        referencias = json.loads(self.solicitar("/api/catalogo")[2])["referencias"]
        self.assertEqual(len({r["imagen"] for r in referencias}), 21)
        for referencia in referencias:
            with self.subTest(referencia=referencia["identificador_local"]):
                self.assertEqual(referencia["imagen_original"], "https://elzotano.com/" + referencia["imagen"].removeprefix("/estaticos/"))
                estado, cabeceras, _ = self.solicitar(referencia["imagen"], "HEAD")
                self.assertEqual(estado, 200)
                self.assertEqual(cabeceras["Content-Type"], "image/webp")
                self.assertGreater(int(cabeceras["Content-Length"]), 100)
        self.assertTrue(self.solicitar(referencias[0]["imagen"])[2].startswith(b"RIFF"))

    def test_tipografia_local_y_licencia_disponibles(self):
        estado, _, cuerpo = self.solicitar("/estaticos/estilos.css")
        self.assertEqual(estado, 200)
        fuentes = re.findall(r"url\((/estaticos/[^)]+)\)", cuerpo.decode("utf-8"))
        self.assertEqual(len(fuentes), 3)
        for fuente in fuentes:
            with self.subTest(fuente=fuente):
                estado, cabeceras, _ = self.solicitar(fuente, "HEAD")
                self.assertEqual(estado, 200)
                self.assertEqual(cabeceras["Content-Type"], "font/woff2")
        self.assertEqual(self.solicitar("/estaticos/fuentes/OFL.txt")[0], 200)

    def test_rutas_originales_y_limites_de_recursos_publicos(self):
        self.assertEqual(self.solicitar("/index.html")[0], 200)
        self.assertEqual(self.solicitar("/catalogo.html")[0], 200)
        for ruta in ("/estaticos/img/../../servidor.py", "/estaticos/%5c..%5cdatos%5cconfiguracion.json", "/estaticos/%00.webp", "/estaticos/img/no-existe.webp"):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.solicitar(ruta)[0], 404)

    def test_una_segunda_instancia_no_comparte_el_puerto(self):
        with self.assertRaises(OSError):
            crear_servidor(self.servidor.server_port)


if __name__ == "__main__":
    unittest.main()
