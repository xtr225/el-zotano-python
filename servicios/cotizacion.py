"""Casos de uso de consulta y validación; no genera HTML ni guarda reservas."""
import re
from datetime import date
from modelos.cotizacion import (SERVICIOS, ENTREGAS, COMUNES, MAX_MODELOS, CAMPOS, SolicitudCotizacion, ModeloCotizado, campo_linea, hoy_peru)
from modelos.contratos import RepositorioReferencias

def borrador(datos: dict[str, str] | None=None) -> dict[str, str]:
    datos = datos or {}
    try:
        total = min(MAX_MODELOS, max(1, int(datos.get('lineas', '1'))))
    except ValueError:
        total = 1
    valores = {campo: str(datos.get(campo, '')) for campo in COMUNES}
    valores['lineas'] = str(total)
    for n in range(1, total + 1):
        for campo in ('referencia', 'talla', 'cantidad'):
            clave = campo_linea(campo, n)
            valores[clave] = str(datos.get(clave, '1' if campo == 'cantidad' else ''))
    return valores

def ajustar_lineas(datos: dict[str, str], quitar: int | None=None) -> dict[str, str]:
    valores = borrador(datos)
    filas = [tuple((valores[campo_linea(c, n)] for c in ('referencia', 'talla', 'cantidad'))) for n in range(1, int(valores['lineas']) + 1)]
    if quitar is not None:
        if 1 <= quitar <= len(filas):
            filas.pop(quitar - 1)
        filas = filas or [('', '', '1')]
    elif len(filas) < MAX_MODELOS:
        filas.append(('', '', '1'))
    resultado = {campo: valores[campo] for campo in COMUNES}
    resultado['lineas'] = str(len(filas))
    for n, fila in enumerate(filas, 1):
        resultado.update({campo_linea(c, n): v for c, v in zip(('referencia', 'talla', 'cantidad'), fila)})
    return resultado

def validar_solicitud(datos: dict[str, str], repositorio: RepositorioReferencias) -> tuple[SolicitudCotizacion | None, dict[str, str]]:
    valores = {c: v.strip() for c, v in borrador(datos).items()}
    errores = {}
    if not re.fullmatch('[0-9]{1,2}', datos.get('lineas', '1')) or not 1 <= int(datos.get('lineas', '1')) <= MAX_MODELOS:
        errores['lineas'] = f'Selecciona entre 1 y {MAX_MODELOS} modelos.'
    if valores['servicio'] not in SERVICIOS:
        errores['servicio'] = 'Selecciona alquiler, venta o confección a medida.'
    fechas = {}
    for campo in ('fecha', 'recojo', 'devolucion'):
        obligatorio = campo == 'fecha' and valores['servicio'] in {'alquiler', 'confeccion'} or (campo != 'fecha' and valores['servicio'] == 'alquiler')
        valor = valores[campo]
        if campo != 'fecha' and valores['servicio'] != 'alquiler':
            valores[campo] = ''
            continue
        if not valor:
            if obligatorio:
                errores[campo] = 'Indica esta fecha para consultar el servicio.'
            continue
        try:
            if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', valor):
                raise ValueError
            fechas[campo] = date.fromisoformat(valor)
            if fechas[campo] < hoy_peru():
                errores[campo] = 'Selecciona hoy o una fecha futura.'
        except ValueError:
            errores[campo] = 'Introduce una fecha válida.'
    if 'recojo' in fechas and 'fecha' in fechas and (fechas['recojo'] > fechas['fecha']):
        errores['recojo'] = 'El recojo debe ser el día del evento o antes.'
    if 'devolucion' in fechas and 'fecha' in fechas and (fechas['devolucion'] < fechas['fecha']):
        errores['devolucion'] = 'La devolución debe ser el día del evento o después.'
    if 'recojo' in fechas and 'devolucion' in fechas and (fechas['devolucion'] < fechas['recojo']):
        errores['devolucion'] = 'La devolución no puede ser anterior al recojo.'
    for campo, limite, obligatorio in (('ciudad', 80, True), ('agrupacion', 100, False), ('notas', 600, False)):
        if obligatorio and (not valores[campo]) or len(valores[campo]) > limite or any((ord(c) < 32 and c not in '\n\r\t' for c in valores[campo])):
            errores[campo] = f'Completa este campo con un máximo de {limite} caracteres de texto.'
    if valores['entrega'] not in ENTREGAS:
        errores['entrega'] = 'Selecciona recojo en tienda o consulta de entrega.'
    modelos = []
    for n in range(1, int(valores['lineas']) + 1):
        clave_ref, clave_talla, clave_cantidad = (campo_linea(c, n) for c in ('referencia', 'talla', 'cantidad'))
        referencia = repositorio.obtener(valores[clave_ref])
        if referencia is None:
            errores[clave_ref] = 'Selecciona una referencia válida del catálogo.'
        talla = valores[clave_talla]
        if not talla or len(talla) > 60 or any((ord(c) < 32 for c in talla)):
            errores[clave_talla] = 'Indica tallas o «por definir», con un máximo de 60 caracteres.'
        cantidad = valores[clave_cantidad]
        if not re.fullmatch('[0-9]{1,4}', cantidad) or int(cantidad) < 1:
            errores[clave_cantidad] = 'Introduce una cantidad entera entre 1 y 9999.'
        if referencia and clave_talla not in errores and (clave_cantidad not in errores):
            modelos.append(ModeloCotizado(referencia.identificador_local, referencia.nombre, talla, int(cantidad), referencia.imagen_original))
    if errores:
        return (None, errores)
    return (SolicitudCotizacion(tuple(modelos), **{c: valores[c] for c in COMUNES}), {})


class ServicioCotizacion:
    def __init__(self, repositorio):
        self.repositorio = repositorio

    def iniciar(self, consulta):
        from servicios.errores import NoEncontrado
        valores = {c: consulta[c] for c in ('referencia', 'servicio') if c in consulta}
        if consulta.get('seleccion'):
            seleccion = consulta['seleccion'].split(',')
            if len(seleccion) > MAX_MODELOS or any(self.repositorio.obtener(r) is None for r in seleccion):
                raise ValueError('Revisa los modelos de tu selección.')
            valores['lineas'] = str(len(seleccion))
            valores.update({campo_linea('referencia', n): r for n, r in enumerate(seleccion, 1)})
        if valores.get('referencia') and self.repositorio.obtener(valores['referencia']) is None:
            raise NoEncontrado('No encontramos ese modelo.')
        return valores

    def validar(self, datos):
        return validar_solicitud(datos, self.repositorio)

    def ajustar(self, datos, quitar=None):
        return ajustar_lineas(datos, quitar)

    def referencias(self):
        return self.repositorio.listar()
