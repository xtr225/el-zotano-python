"""Punto de entrada: ejecutar El Zótano con Python estándar."""
import argparse
from infraestructura.http import Manejador, crear_servidor


def main():
    parser = argparse.ArgumentParser(description="Ejecutar El Zótano en este equipo.")
    parser.add_argument("--puerto", type=int, default=8000)
    argumentos = parser.parse_args()
    try:
        servidor = crear_servidor(argumentos.puerto)
    except (OSError, OverflowError) as error:
        parser.exit(1, f"No se pudo iniciar el servidor: {error}\n")
    with servidor:
        print(f"El Zótano: http://127.0.0.1:{servidor.server_port}", flush=True)
        print(f"Panel privado: http://127.0.0.1:{servidor.server_port}/admin", flush=True)
        if not Manejador.aplicacion.acceso.repositorio.hay_usuarios():
            print("Primer acceso: crea tu cuenta usando el código local de .privado/activacion_inicial.txt",flush=True)
        print("Detener con Ctrl+C. Servidor para desarrollo local.", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            print("\nServidor detenido.")


if __name__ == "__main__":
    main()
