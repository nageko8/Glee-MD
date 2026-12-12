"""Leer y escribir documentos de texto sin estropear su codificación.

Antes, los archivos se leían como UTF-8 cambiando lo que no encajaba por
``�``: un ``.md`` en Latin-1 o Windows-1252 perdía sus tildes y eñes, y al
guardar se escribían los ``�`` para siempre. Ahora:

* :func:`decode` prueba UTF-8 estricto. Si el archivo empieza por la marca
  BOM de UTF-8, se quita del texto y se recuerda (``utf-8-sig``) para volver a
  ponerla al guardar.
* Si no es UTF-8, se lee como Windows-1252 (Latin-1 con comillas tipográficas,
  €, etc.), que es lo más habitual en archivos antiguos. Si tiene algún byte
  que Windows-1252 no define, como Latin-1, que acepta cualquier byte. En los
  dos casos el texto se lee sin perder nada.
* :func:`encode` guarda en la misma codificación con la que se abrió. Si el
  texto tiene algo que esa codificación no puede guardar (por ejemplo, un
  emoji en un archivo Latin-1), lanza :class:`UnencodableError` y la ventana
  pregunta si guardar en UTF-8.

Los saltos de línea se normalizan a ``\\n`` al leer (``\\r\\n`` y ``\\r``),
igual que hacía ``open()`` en modo texto, y se guardan como ``\\n``.

Este módulo no depende de GTK.
"""

from __future__ import annotations

import codecs

#: Codificación de los documentos nuevos y la que se prueba primero.
DEFAULT_ENCODING = "utf-8"

#: Codificaciones que se prueban si el archivo no es UTF-8, en orden. La
#: última (Latin-1) acepta cualquier secuencia de bytes.
FALLBACK_ENCODINGS = ("cp1252", "latin-1")

#: Nombre para mostrar de cada codificación.
ENCODING_NAMES = {
    "utf-8": "UTF-8",
    "utf-8-sig": "UTF-8 con BOM",
    "cp1252": "Windows-1252",
    "latin-1": "Latin-1 (ISO-8859-1)",
}


class UnencodableError(ValueError):
    """El texto tiene caracteres que la codificación del archivo no puede guardar."""

    def __init__(self, encoding: str, char: str):
        self.encoding = encoding
        self.char = char
        super().__init__(f"«{char}» no se puede guardar en {display_name(encoding)}")


def display_name(encoding: str) -> str:
    """Nombre legible de ``encoding`` (``"cp1252"`` → ``"Windows-1252"``)."""
    return ENCODING_NAMES.get(encoding, encoding)


def is_utf8(encoding: str) -> bool:
    """``True`` para UTF-8 con o sin BOM."""
    return encoding in ("utf-8", "utf-8-sig")


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def decode(data: bytes) -> tuple[str, str]:
    """Convierte los bytes de un archivo en ``(texto, codificación)``.

    Nunca falla y nunca pierde información: con la codificación devuelta,
    :func:`encode` vuelve a dar los mismos bytes (salvo los saltos de línea,
    que quedan como ``\\n``).
    """
    if data.startswith(codecs.BOM_UTF8):
        encodings: tuple[str, ...] = ("utf-8-sig",)
    else:
        encodings = (DEFAULT_ENCODING,)
    for encoding in encodings + FALLBACK_ENCODINGS:
        try:
            return _normalize_newlines(data.decode(encoding)), encoding
        except UnicodeDecodeError:
            continue
    raise AssertionError("latin-1 acepta cualquier byte")  # pragma: no cover


def encode(text: str, encoding: str) -> bytes:
    """Convierte ``text`` en bytes con ``encoding``.

    Lanza :class:`UnencodableError` (con el primer carácter que no cabe) si
    la codificación no puede guardarlo todo: nunca escribe ``?`` en su lugar.
    """
    try:
        return text.encode(encoding)
    except UnicodeEncodeError as exc:
        raise UnencodableError(encoding, exc.object[exc.start : exc.end]) from exc


def read_file(path: str) -> tuple[str, str]:
    """Lee ``path`` y devuelve ``(texto, codificación)``. Ver :func:`decode`."""
    with open(path, "rb") as fh:
        return decode(fh.read())
