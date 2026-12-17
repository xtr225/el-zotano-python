"""Operaciones locales del propietario: accesos y copias de seguridad."""
import argparse
import getpass
from datetime import datetime
from aplicacion import APLICACION
from servicios.acceso import derivar_clave
from modelos.gestion import ROLES, NoEncontrado


def main():
    parser = argparse.ArgumentParser(description='Administración local de El Zótano.')
    comandos = parser.add_subparsers(dest='comando',required=True)
    comandos.add_parser('codigo-activacion',help='Mostrar el código local mientras no exista una cuenta.')
    crear = comandos.add_parser('crear-usuario')
    crear.add_argument('--usuario',required=True)
    crear.add_argument('--nombre',required=True)
    crear.add_argument('--rol',choices=ROLES,default='administrador')
    cambiar = comandos.add_parser('restablecer-clave')
    cambiar.add_argument('--usuario',required=True)
    copia = comandos.add_parser('respaldo')
    copia.add_argument('--destino')
    args = parser.parse_args()
    try:
        if args.comando == 'codigo-activacion':
            if APLICACION.acceso.repositorio.hay_usuarios():
                parser.exit(1,'El panel ya está activado.\n')
            print(APLICACION.base.archivo_activacion.read_text(encoding='ascii'))
        elif args.comando == 'respaldo':
            destino = args.destino or APLICACION.base.archivo.parent/'copias'/('zotano-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite3')
            print('Copia guardada:',APLICACION.base.respaldo(destino))
        else:
            clave = getpass.getpass('Contraseña nueva (12 a 128 caracteres): ')
            confirmar = getpass.getpass('Repite la contraseña: ')
            if clave != confirmar: raise ValueError('Las contraseñas no coinciden.')
            if args.comando == 'crear-usuario':
                primero = not APLICACION.acceso.repositorio.hay_usuarios()
                if primero and args.rol != 'administrador': raise ValueError('La primera cuenta debe ser de administrador.')
                datos = {'usuario':args.usuario,'nombre':args.nombre,'rol':args.rol,'clave':clave,'confirmar':confirmar}
                if primero: datos['codigo'] = APLICACION.base.archivo_activacion.read_text(encoding='ascii')
                APLICACION.acceso.crear_usuario(datos,primero=primero)
            else:
                APLICACION.acceso.repositorio.cambiar_clave(args.usuario,derivar_clave(clave))
            print('Acceso actualizado. Las contraseñas no se guardan en texto plano.')
    except (ValueError,NoEncontrado) as error:
        parser.exit(1,str(error)+'\n')


if __name__ == '__main__':
    main()
