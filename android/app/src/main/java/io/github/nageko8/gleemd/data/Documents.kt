/*
 * Acceso a documentos y carpetas con el Storage Access Framework (SAF).
 *
 * En Android no hay rutas: el usuario elige archivos y carpetas con el
 * selector del sistema y la app recibe URIs content://. Aquí está:
 *
 *  * leer y escribir un documento, saber su nombre y conservar el permiso
 *    entre reinicios (takePersistableUriPermission);
 *  * escanear una carpeta y quedarse con sus .md y las subcarpetas que los
 *    contienen (como folders.scan_markdown_tree en escritorio), con una sola
 *    consulta al proveedor por carpeta;
 *  * resolver rutas relativas (enlaces a otros .md, imágenes) dentro de una
 *    carpeta abierta en el panel.
 */
package io.github.nageko8.gleemd.data

import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import androidx.documentfile.provider.DocumentFile

/** Extensiones que se muestran en el árbol de carpetas y se abren en la app. */
val MARKDOWN_EXTENSIONS = listOf(".md", ".markdown", ".mdown", ".mkd")

/** Límites del escaneo, como en escritorio. */
const val MAX_SCAN_FILES = 2000
const val MAX_SCAN_DEPTH = 8

/**
 * Nodo del árbol de una carpeta.
 *
 * @param path ruta relativa a la raíz, con «/» (vacía en la raíz).
 */
data class Node(
    val name: String,
    val uri: Uri,
    val isDir: Boolean,
    val path: String,
    val children: List<Node> = emptyList(),
)

/** Documento abierto. `uri` es `null` en un documento nuevo sin guardar. */
data class OpenDoc(
    val uri: Uri?,
    val name: String,
    /** Carpeta del panel que lo contiene, si se conoce (para rutas relativas). */
    val treeUri: Uri? = null,
    /** Carpeta del documento relativa a `treeUri` («notas/2024»), o "" en la raíz. */
    val relDir: String = "",
)

class Documents(private val context: Context) {
    private val resolver: ContentResolver get() = context.contentResolver

    fun read(uri: Uri): String =
        resolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) }
            ?: throw IllegalStateException("No se pudo leer el documento")

    /**
     * Escribe `text` sustituyendo el contenido ("wt" = truncar).
     *
     * No se recurre a "w" si "wt" falla: en algunos proveedores "w" no trunca y
     * un texto más corto dejaría el final del anterior. Mejor un error (y la
     * opción de «Guardar como») que un archivo estropeado.
     */
    fun write(uri: Uri, text: String) {
        val stream = resolver.openOutputStream(uri, "wt")
            ?: throw IllegalStateException("No se pudo escribir el documento")
        stream.use { it.write(text.toByteArray(Charsets.UTF_8)) }
    }

    fun displayName(uri: Uri): String {
        runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0)?.let { return it }
            }
        }
        return uri.lastPathSegment?.substringAfterLast('/') ?: "Documento"
    }

    fun treeName(tree: Uri): String =
        DocumentFile.fromTreeUri(context, tree)?.name ?: tree.lastPathSegment?.substringAfterLast(':') ?: "Carpeta"

    /** Conserva el permiso de lectura (y escritura si se puede) tras reiniciar. */
    fun persist(uri: Uri) {
        val rw = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        runCatching { resolver.takePersistableUriPermission(uri, rw) }
            .recoverCatching { resolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
    }

    fun release(uri: Uri) {
        val rw = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        runCatching { resolver.releasePersistableUriPermission(uri, rw) }
    }

    /** `true` si el documento existe y se puede leer. */
    fun exists(uri: Uri): Boolean = runCatching { resolver.openInputStream(uri)?.use { true } ?: false }.getOrDefault(false)

    // --------------------------------------------------------------- carpetas

    /**
     * Árbol con los .md de `tree` (ignora ocultas y node_modules). Lento: llamar en IO.
     *
     * Una sola consulta al proveedor por carpeta (id, nombre y tipo de cada
     * hijo). Con DocumentFile serían tres por archivo (listFiles, name e
     * isDirectory), y con carpetas grandes se nota mucho.
     */
    fun scan(tree: Uri): Node? {
        val rootId = runCatching { DocumentsContract.getTreeDocumentId(tree) }.getOrNull() ?: return null
        var files = 0
        fun walk(parentId: String, path: String, depth: Int): List<Node> {
            if (depth > MAX_SCAN_DEPTH) return emptyList()
            val entries = children(tree, parentId)
                .filter { it.name.isNotEmpty() && !it.name.startsWith(".") && it.name != "node_modules" }
                .sortedWith(compareBy({ !it.isDir }, { it.name.lowercase() }))
            val result = mutableListOf<Node>()
            for (entry in entries) {
                if (files >= MAX_SCAN_FILES) break
                val childPath = if (path.isEmpty()) entry.name else "$path/${entry.name}"
                val uri = DocumentsContract.buildDocumentUriUsingTree(tree, entry.id)
                if (entry.isDir) {
                    val children = walk(entry.id, childPath, depth + 1)
                    if (children.isNotEmpty()) result += Node(entry.name, uri, true, childPath, children)
                } else if (MARKDOWN_EXTENSIONS.any { entry.name.lowercase().endsWith(it) }) {
                    files++
                    result += Node(entry.name, uri, false, childPath)
                }
            }
            return result
        }
        return Node(treeName(tree), tree, true, "", walk(rootId, "", 0))
    }

    /** Un hijo de una carpeta, tal como lo da el proveedor. */
    private class Child(val id: String, val name: String, val isDir: Boolean)

    /** Hijos de la carpeta `parentId` de `tree`, en una sola consulta. */
    private fun children(tree: Uri, parentId: String): List<Child> {
        val uri = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId)
        val projection = arrayOf(
            DocumentsContract.Document.COLUMN_DOCUMENT_ID,
            DocumentsContract.Document.COLUMN_DISPLAY_NAME,
            DocumentsContract.Document.COLUMN_MIME_TYPE,
        )
        return runCatching {
            resolver.query(uri, projection, null, null, null)?.use { c ->
                val list = mutableListOf<Child>()
                while (c.moveToNext()) {
                    val id = c.getString(0) ?: continue
                    val name = c.getString(1) ?: continue
                    list += Child(id, name, c.getString(2) == DocumentsContract.Document.MIME_TYPE_DIR)
                }
                list
            } ?: emptyList()
        }.getOrDefault(emptyList())
    }

    /**
     * Busca en las carpetas del panel la que contiene `uri` y devuelve
     * (carpeta, carpeta relativa del documento). Funciona con los proveedores
     * cuyos ids son rutas (almacenamiento interno, tarjeta SD).
     */
    fun locate(uri: Uri, trees: List<Uri>): Pair<Uri, String>? {
        val docId = runCatching { DocumentsContract.getDocumentId(uri) }.getOrNull() ?: return null
        for (tree in trees) {
            if (tree.authority != uri.authority) continue
            val treeId = runCatching { DocumentsContract.getTreeDocumentId(tree) }.getOrNull() ?: continue
            if (docId.startsWith("$treeId/")) {
                val rel = docId.removePrefix("$treeId/")
                return tree to rel.substringBeforeLast('/', "")
            }
        }
        return null
    }

    /** Archivo `relPath` («img/foto.png», «../otro.md») dentro de la carpeta `tree`. */
    fun resolve(tree: Uri, relPath: String): DocumentFile? {
        val parts = normalize(relPath) ?: return null
        return resolve(tree, parts)
    }

    /** Igual, con la ruta ya separada y decodificada (ver normalize). */
    fun resolve(tree: Uri, parts: List<String>): DocumentFile? {
        var current = DocumentFile.fromTreeUri(context, tree) ?: return null
        for (part in parts) {
            current = current.findFile(part) ?: return null
        }
        return current
    }

    fun mimeOf(name: String): String = when (name.substringAfterLast('.', "").lowercase()) {
        "png" -> "image/png"
        "jpg", "jpeg" -> "image/jpeg"
        "gif" -> "image/gif"
        "webp" -> "image/webp"
        "svg" -> "image/svg+xml"
        "bmp" -> "image/bmp"
        "css" -> "text/css"
        "js" -> "application/javascript"
        else -> "application/octet-stream"
    }

    fun open(uri: Uri) = resolver.openInputStream(uri)

    companion object {
        /**
         * Separa una ruta codificada como en una URL («a%20b/../c.md»), decodifica
         * cada parte una sola vez, quita «.» y resuelve «..». `null` si se sale de la raíz.
         */
        fun normalize(path: String): List<String>? {
            val out = ArrayDeque<String>()
            for (part in path.split('/')) {
                when (part) {
                    "", "." -> Unit
                    ".." -> if (out.isEmpty()) return null else out.removeLast()
                    else -> out.addLast(Uri.decode(part))
                }
            }
            return out.toList()
        }
    }
}
