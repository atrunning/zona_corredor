"""Almacenamiento persistente de archivos de eventos."""
import os
from io import BytesIO
from pathlib import Path
import uuid
from urllib.parse import quote

from flask import send_from_directory
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename, safe_join

RAIZ_APP = Path(__file__).resolve().parent
CARPETAS = {
    "eventos": RAIZ_APP / "static" / "eventos",
    "mapas": RAIZ_APP / "static" / "mapas",
    "documentos": RAIZ_APP / "static" / "documentos",
}


class ErrorAlmacenamiento(RuntimeError):
    pass


class ArchivoInvalido(ErrorAlmacenamiento):
    pass


MAX_IMAGEN_BYTES = 10 * 1024 * 1024
MAX_DOCUMENTO_BYTES = 20 * 1024 * 1024
MAX_PIXELES = 25_000_000
MAX_LADO = 10_000
FORMATOS = {"JPEG": (".jpg", ".jpeg"), "PNG": (".png",),
            "WEBP": (".webp",), "GIF": (".gif",)}


def leer_limitado(archivo, limite):
    datos = archivo.stream.read(limite + 1)
    if not datos or len(datos) > limite:
        raise ArchivoInvalido("El archivo está vacío o supera el tamaño permitido.")
    return datos


def procesar_imagen(archivo, tipo, extension):
    datos = leer_limitado(archivo, MAX_IMAGEN_BYTES)
    try:
        with Image.open(BytesIO(datos)) as imagen:
            formato = imagen.format
            if formato not in FORMATOS or extension not in FORMATOS[formato]:
                raise ArchivoInvalido("El formato de la imagen no es válido.")
            ancho, alto = imagen.size
            if max(ancho, alto) > MAX_LADO or ancho * alto > MAX_PIXELES:
                raise ArchivoInvalido("Las dimensiones de la imagen superan el límite.")
            imagen.verify()
        with Image.open(BytesIO(datos)) as imagen:
            imagen.load()
            imagen.thumbnail((1200, 600) if tipo == "eventos" else (1200, 800))
            salida = BytesIO()
            # Pillow usa sus valores de compresión y calidad predeterminados,
            # como en las cargas originales mediante img.save(ruta).
            imagen.save(salida, format=formato)
            return salida.getvalue()
    except ArchivoInvalido:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ArchivoInvalido("La imagen está dañada o no es válida.") from exc


def validar_documento(archivo, extension):
    datos = leer_limitado(archivo, MAX_DOCUMENTO_BYTES)
    if extension == ".pdf":
        if not datos.startswith(b"%PDF-"):
            raise ArchivoInvalido("El documento no es un PDF válido.")
    elif extension == ".txt":
        try:
            texto = datos.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ArchivoInvalido("El texto debe estar codificado en UTF-8.") from exc
        if "\x00" in texto:
            raise ArchivoInvalido("El documento de texto no es válido.")
    else:
        raise ArchivoInvalido("Los documentos deben ser PDF o TXT.")
    return datos


def es_volumen_montado(ruta):
    if os.path.ismount(ruta):
        return True
    # Linux puede omitir montajes bind del mismo sistema de archivos.
    try:
        lineas = Path("/proc/self/mountinfo").read_text(encoding="utf8").splitlines()
        return any(linea.split()[4] == str(ruta) for linea in lineas)
    except (OSError, IndexError):
        return False


def raiz_persistente():
    configurada = os.getenv("ZC_STORAGE_DIR")
    railway = bool(os.getenv("RAILWAY_ENVIRONMENT_ID") or os.getenv("RAILWAY_PROJECT_ID")
                   or os.getenv("RAILWAY_SERVICE_ID"))
    if railway:
        raiz = Path("/data")
        if os.name == "nt" or not es_volumen_montado(raiz):
            raise ErrorAlmacenamiento("El volumen persistente /data no está disponible.")
    elif configurada:
        raiz = Path(configurada).expanduser()
    elif os.name == "nt":
        raiz = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "ZonaCorredor" / "storage"
    else:
        raiz = Path("/data")
        if not es_volumen_montado(raiz):
            raise ErrorAlmacenamiento("Configurá un volumen persistente para almacenar archivos.")
    if not raiz.is_absolute():
        raise ErrorAlmacenamiento("La ruta de almacenamiento debe ser absoluta.")
    return raiz


def guardar_archivo(archivo, tipo):
    if tipo not in CARPETAS:
        raise ValueError("Tipo de archivo inválido")
    nombre = secure_filename(archivo.filename or "")
    if not nombre:
        raise ErrorAlmacenamiento("El archivo no tiene un nombre válido.")
    extension = Path(nombre).suffix.lower()
    datos = (validar_documento(archivo, extension) if tipo == "documentos"
             else procesar_imagen(archivo, tipo, extension))
    # Evitar nombres demasiado largos en el sistema de archivos.
    nombre = f"{uuid.uuid4().hex}_{Path(nombre).stem[:120]}{extension}"
    try:
        carpeta = raiz_persistente() / tipo
        carpeta.mkdir(parents=True, exist_ok=True)
        # La apertura exclusiva evita sobrescribir cualquier archivo existente.
        with (carpeta / nombre).open("xb") as salida:
            salida.write(datos)
    except (OSError, ValueError) as exc:
        raise ErrorAlmacenamiento("No se pudo guardar el archivo en el volumen persistente.") from exc
    return nombre


def servir_archivo(tipo, nombre):
    if tipo not in CARPETAS:
        raise ValueError("Tipo de archivo inválido")
    try:
        carpeta = raiz_persistente() / tipo
        ruta = safe_join(str(carpeta), nombre)
        if ruta and Path(ruta).is_file():
            return send_from_directory(carpeta, nombre)
    except ErrorAlmacenamiento:
        # Los archivos versionados siguen disponibles si el volumen no está montado.
        pass
    # Las versiones anteriores también escribían eventos en data/eventos.
    if tipo == "eventos":
        antigua = RAIZ_APP / "data" / "eventos"
        ruta = safe_join(str(antigua), nombre)
        if ruta and Path(ruta).is_file():
            return send_from_directory(antigua, nombre)
    return send_from_directory(CARPETAS[tipo], nombre)


def url_archivo(tipo, nombre):
    prefijo = {"eventos": "/evento_imagen/", "mapas": "/mapa_archivo/",
               "documentos": "/documento_archivo/"}[tipo]
    return prefijo + quote(nombre, safe="")
