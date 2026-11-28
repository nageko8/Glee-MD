# Documento de ejemplo

Este archivo sirve para **probar** cómo se ve Pastel MD. Tiene un poco de
todo lo que admite el Markdown de la aplicación.

[TOC]

## Texto

Párrafo con *cursiva*, **negrita**, `código en línea` y un
[enlace externo](https://www.debian.org). Los enlaces a otros archivos
`.md` se abren dentro de la app: [ver la arquitectura](ARQUITECTURA.md).

> Una cita. Los temas pastel colorean el borde y el fondo.

## Listas

1. Primero
2. Segundo
   - Anidado
   - Otro más
3. Tercero

## Tabla

| Tema      | Tono | Sensación   |
|-----------|-----:|-------------|
| Lavanda   |  265 | Tranquila   |
| Menta     |  150 | Fresca      |
| Melocotón |   22 | Cálida      |

## Código

```python
def saludar(nombre: str) -> str:
    """Devuelve un saludo."""
    return f"Hola, {nombre}"
```

## Imagen

Las rutas relativas se resuelven respecto a la carpeta del archivo:

![Icono de Pastel MD](../data/pastelmd.svg)

---

Nota al pie de ejemplo[^1].

[^1]: Las notas al pie salen al final del documento.
