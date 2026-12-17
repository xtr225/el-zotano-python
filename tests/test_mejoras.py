"""Flujos de agrupaciones, logística, catálogo y preparación de publicación."""
import json
import sys
import tempfile
import unittest
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repositorios.referencias_json import RepositorioReferencias
from modelos.cotizacion import hoy_peru
from aplicacion import APLICACION
PUBLICACION = APLICACION.publicacion.configuracion
from servidor import Manejador
from test_servidor import ServidorTest as _ServidorBase, LectorEnlaces


class CamposOcultos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.campos = {}

    def handle_starttag(self, tag, attrs):
        datos = dict(attrs)
        if tag == "input" and datos.get("type") == "hidden":
            self.campos[datos["name"]] = datos.get("value", "")


class PruebasMejoras(unittest.TestCase):
    setUpClass = _ServidorBase.__dict__["setUpClass"]
    tearDownClass = _ServidorBase.__dict__["tearDownClass"]
    solicitar = _ServidorBase.solicitar
    consulta_valida = _ServidorBase.consulta_valida

    def test_cotizacion_de_dos_modelos_y_descarga_sin_perder_datos(self):
        datos = self.consulta_valida()
        datos.update(lineas="2", referencia_2="ref-001", talla_2="S", cantidad_2="3", agrupacion='Grupo "A" <Puno>')
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
        self.assertEqual(estado, 200)
        texto = cuerpo.decode()
        lector = LectorEnlaces()
        lector.feed(texto)
        enlace = next(e for e in lector.enlaces if "wa.me/" in e and "text=" in e)
        mensaje = parse_qs(urlsplit(enlace).query)["text"][0]
        for fragmento in ("Modelo: Estreno 1", "Modelo: Traje Folklórico 19", "Total de trajes solicitados: 5", "Ciudad: Puno", "Devolución solicitada:"):
            self.assertIn(fragmento, mensaje)
        self.assertNotIn('<Puno>', texto)
        ocultos = CamposOcultos()
        ocultos.feed(texto)
        self.assertEqual(ocultos.campos["referencia_2"], "ref-001")
        self.assertEqual(ocultos.campos["agrupacion"], datos["agrupacion"])
        estado, _, descarga = self.solicitar("/cotizar/descargar", "POST", ocultos.campos)
        self.assertEqual(estado, 200)
        self.assertEqual(descarga.decode(), mensaje)
        estado, _, edicion = self.solicitar("/cotizar/editar", "POST", ocultos.campos)
        self.assertEqual(estado, 200)
        self.assertIn('name="referencia_2"', edicion.decode())

    def test_agregar_y_quitar_funcionan_con_borrador_incompleto(self):
        datos = {"referencia": "ref-021", "cantidad": "7", "talla": "M", "ciudad": "Juliaca", "notas": "Grupo"}
        estado, _, cuerpo = self.solicitar("/cotizar/agregar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertIn('name="referencia_2"', cuerpo.decode())
        self.assertIn('value="7"', cuerpo.decode())
        datos.update(lineas="2", referencia_2="ref-001", cantidad_2="4", talla_2="L", quitar="1")
        estado, _, cuerpo = self.solicitar("/cotizar/quitar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertIn('<option value="ref-001" selected>', cuerpo.decode())
        self.assertNotIn('name="referencia_2"', cuerpo.decode())
        self.assertIn('value="Juliaca"', cuerpo.decode())

    def test_fechas_logistica_y_modelos_adicionales_se_validan(self):
        casos = [("recojo", ""), ("devolucion", ""), ("ciudad", ""), ("entrega", "gratis"), ("lineas", "13"),
                 ("recojo", (hoy_peru() + timedelta(days=32)).isoformat()),
                 ("devolucion", (hoy_peru() + timedelta(days=28)).isoformat())]
        for campo, valor in casos:
            with self.subTest(campo=campo, valor=valor):
                datos = self.consulta_valida()
                datos[campo] = valor
                estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
                self.assertEqual(estado, 400)
                self.assertIn(f'id="error-{campo}"', cuerpo.decode())
        datos = self.consulta_valida()
        datos.update(lineas="2", referencia_2="ref-001", talla_2="L", cantidad_2="0")
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
        self.assertEqual(estado, 400)
        self.assertIn('id="error-cantidad_2"', cuerpo.decode())

    def test_seleccion_del_catalogo_y_limite_de_modelos(self):
        estado, _, cuerpo = self.solicitar('/cotizar?' + urlencode({"seleccion": "ref-001,ref-021"}))
        self.assertEqual(estado, 200)
        for referencia in ("ref-001", "ref-021"):
            self.assertIn(f'<option value="{referencia}" selected>', cuerpo.decode())
        for seleccion in ("ref-999", ",".join(["ref-001"] * 13)):
            self.assertEqual(self.solicitar('/cotizar?' + urlencode({"seleccion": seleccion}))[0], 400)
        datos = self.consulta_valida()
        datos.update(lineas="12")
        for n in range(2, 13):
            datos.update({f"referencia_{n}": "ref-001", f"talla_{n}": "M", f"cantidad_{n}": "1"})
        self.assertEqual(self.solicitar("/cotizar", "POST", datos)[0], 200)

    def test_venta_no_exige_ni_publica_fechas_de_alquiler(self):
        datos = self.consulta_valida()
        datos.update(servicio="venta", fecha="", recojo="incorrecta", devolucion="incorrecta")
        estado, _, cuerpo = self.solicitar("/cotizar", "POST", datos)
        self.assertEqual(estado, 200)
        self.assertNotIn("Devolución solicitada:", cuerpo.decode())

    def test_filtro_usa_solo_clasificacion_confirmada(self):
        original = self.servidor.RequestHandlerClass.aplicacion.servicio_catalogo.repositorio
        registros = json.loads((self.servidor.RequestHandlerClass.aplicacion.raiz/'datos'/'referencias.json').read_text(encoding="utf-8"))
        registros["referencias"][0].update(danza="diablada", personaje="Diablo")
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "referencias.json"
            archivo.write_text(json.dumps(registros), encoding="utf-8")
            with patch.object(Manejador.aplicacion.servicio_catalogo, "repositorio", RepositorioReferencias(archivo)):
                datos = json.loads(self.solicitar('/api/catalogo?categoria=diablada')[2])
                self.assertEqual(datos["total"], 1)
                self.assertEqual(datos["referencias"][0]["identificador_local"], "ref-001")
                self.assertIn('Diablo', self.solicitar('/trajes/ref-001')[2].decode())
        self.assertEqual(self.solicitar('/api/catalogo?categoria=inexistente')[0], 400)

    def test_miniaturas_responsivas_y_cache_condicional(self):
        referencias = json.loads(self.solicitar('/api/catalogo')[2])["referencias"]
        original_bytes = 0
        miniaturas_bytes = 0
        for referencia in referencias:
            for clave in ("miniatura", "imagen_mediana"):
                estado, cabeceras, _ = self.solicitar(referencia[clave], "HEAD")
                self.assertEqual(estado, 200)
                self.assertEqual(cabeceras["Content-Type"], "image/webp")
            original_bytes += int(self.solicitar(referencia["imagen"], "HEAD")[1]["Content-Length"])
            miniaturas_bytes += int(self.solicitar(referencia["miniatura"], "HEAD")[1]["Content-Length"])
        self.assertLess(miniaturas_bytes, original_bytes * .15)
        texto = self.solicitar('/catalogo')[2].decode()
        self.assertIn('srcset=', texto)
        estado, cabeceras, _ = self.solicitar(referencias[0]["miniatura"])
        self.assertIn('max-age=86400', cabeceras["Cache-Control"])
        estado, _, cuerpo = self.solicitar(referencias[0]["miniatura"], cabeceras={"If-None-Match": cabeceras["ETag"]})
        self.assertEqual(estado, 304)
        self.assertEqual(cuerpo, b'')

    def test_guias_y_metadatos_para_publicacion(self):
        for ruta in ('/como-alquilar', '/taller'):
            self.assertEqual(self.solicitar(ruta)[0], 200)
        self.assertIn('noindex, nofollow', self.solicitar('/')[2].decode())
        self.assertIn('Disallow: /', self.solicitar('/robots.txt')[2].decode())
        self.assertEqual(self.solicitar('/sitemap.xml')[0], 404)
        with patch.dict(PUBLICACION, {"url_publica": "https://ejemplo.test", "indexar": True}):
            texto = self.solicitar('/')[2].decode()
            self.assertIn('content="index, follow"', texto)
            self.assertIn('rel="canonical" href="https://ejemplo.test/"', texto)
            self.assertIn('"@type": "ClothingStore"', texto)
            self.assertIn('noindex, nofollow', self.solicitar('/cotizar')[2].decode())
            estado, _, cuerpo = self.solicitar('/sitemap.xml')
            self.assertEqual(estado, 200)
            self.assertIn('https://ejemplo.test/trajes/ref-021', cuerpo.decode())
            self.assertIn('Sitemap: https://ejemplo.test/sitemap.xml', self.solicitar('/robots.txt')[2].decode())


del _ServidorBase

if __name__ == '__main__':
    unittest.main()
