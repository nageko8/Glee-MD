/*
 * Vista de lectura: un WebView con el documento renderizado por :core.
 *
 * Equivalente de gleemd/viewer.py:
 *
 *  * Carga el HTML con la base https://gleemd.local/doc/<carpeta>/ y atiende
 *    esas peticiones en shouldInterceptRequest: /_assets/ sale de los assets
 *    de la app (highlight.js) y /doc/ de la carpeta abierta en el panel
 *    (imágenes relativas). Nada sale a la red salvo imágenes http(s).
 *  * El script del documento (core/Markdown.kt) habla con la app por el
 *    puente `GleeBridge`: un toque fuera de un enlace (muestra u oculta el
 *    dock), cada desplazamiento (seguir donde lo dejé) y los enlaces.
 *  * Buscar texto con findAllAsync (ReaderController).
 *  * Índice: el script avisa del título que se lee (onHeading) y
 *    ReaderController.goTo(id) salta a uno con evaluateJavascript (lo inyecta
 *    la app, así que la Content-Security-Policy del documento no lo bloquea).
 */
package io.github.nageko8.gleemd.ui

import android.annotation.SuppressLint
import android.graphics.Color
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import java.io.InputStream

/** Acceso al WebView desde fuera (buscar, saltar a un título). */
class ReaderController {
    var webView: WebView? = null
    private var lastQuery = ""

    fun find(query: String, forward: Boolean = true) {
        val wv = webView ?: return
        if (query.isEmpty()) {
            clear()
        } else if (query != lastQuery) {
            lastQuery = query
            wv.findAllAsync(query)
        } else {
            wv.findNext(forward)
        }
    }

    fun clear() {
        lastQuery = ""
        webView?.clearMatches()
    }

    /** Salta al título con id [id] (índice del panel). */
    fun goTo(id: String) {
        val quoted = org.json.JSONObject.quote(id)
        webView?.evaluateJavascript("window.gleeGoTo && window.gleeGoTo($quoted)", null)
    }
}

/** Métodos que llama el JavaScript del documento (en un hilo del WebView). */
private class Bridge(
    private val view: WebView,
    private val tapCallback: () -> Unit,
    private val scrollCallback: (Double) -> Unit,
    private val scrollingCallback: () -> Unit,
    private val linkCallback: (String) -> Unit,
    private val headingCallback: (String) -> Unit,
) {
    @JavascriptInterface
    fun onTap() {
        view.post { tapCallback() }
    }

    @JavascriptInterface
    fun onScroll(fraction: Double) {
        view.post { scrollCallback(fraction) }
    }

    @JavascriptInterface
    fun onScrolling() {
        view.post { scrollingCallback() }
    }

    @JavascriptInterface
    fun openLink(href: String) {
        view.post { linkCallback(href) }
    }

    @JavascriptInterface
    fun onHeading(id: String) {
        view.post { headingCallback(id) }
    }
}

private const val HOST = "gleemd.local"

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun ReaderView(
    html: String,
    baseUrl: String,
    modifier: Modifier = Modifier,
    controller: ReaderController? = null,
    onTap: () -> Unit = {},
    onScroll: (Double) -> Unit = {},
    onScrolling: () -> Unit = {},
    onLink: (String) -> Unit = {},
    onHeading: (String) -> Unit = {},
    openResource: (String) -> Pair<String, InputStream>? = { null },
) {
    val tap by rememberUpdatedState(onTap)
    val scroll by rememberUpdatedState(onScroll)
    val scrolling by rememberUpdatedState(onScrolling)
    val link by rememberUpdatedState(onLink)
    val heading by rememberUpdatedState(onHeading)
    val resource by rememberUpdatedState(openResource)

    AndroidView(
        modifier = modifier,
        factory = { context ->
            WebView(context).apply {
                setBackgroundColor(Color.TRANSPARENT)
                settings.javaScriptEnabled = true
                settings.allowFileAccess = false
                settings.allowContentAccess = false
                settings.builtInZoomControls = false
                settings.textZoom = 100
                isHorizontalScrollBarEnabled = false
                webViewClient = object : WebViewClient() {
                    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                        val url = request.url
                        if (url.host != HOST) return null
                        val path = url.encodedPath.orEmpty()
                        return runCatching {
                            when {
                                path.startsWith("/_assets/") -> {
                                    val name = path.removePrefix("/_assets/")
                                    val mime = if (name.endsWith(".css")) "text/css" else "application/javascript"
                                    WebResourceResponse(mime, "utf-8", context.assets.open(name))
                                }
                                path.startsWith("/doc/") -> resource(path.removePrefix("/doc/"))
                                    ?.let { (mime, stream) -> WebResourceResponse(mime, null, stream) }
                                else -> null
                            }
                        }.getOrNull() ?: WebResourceResponse("text/plain", "utf-8", 404, "No encontrado", emptyMap(), null)
                    }

                    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                        // Normalmente los enlaces los intercepta el script; esto es por si acaso.
                        val url = request.url
                        if (url.host == HOST && url.fragment != null) return false
                        link(url.toString())
                        return true
                    }
                }
                addJavascriptInterface(
                    Bridge(this, { tap() }, { scroll(it) }, { scrolling() }, { link(it) }, { heading(it) }),
                    "GleeBridge",
                )
                controller?.webView = this
            }
        },
        // Al salir de la composición (cambiar entre lectura y edición...) se
        // libera el WebView; si no, cada cambio dejaría uno vivo.
        onRelease = { view ->
            controller?.let { if (it.webView === view) it.webView = null }
            view.destroy()
        },
        update = { view ->
            val key = baseUrl + "\u0000" + html
            // html vacío: aún se está generando (ver GleeApp), se deja lo anterior.
            if (html.isNotEmpty() && view.tag != key) {
                view.tag = key
                view.loadDataWithBaseURL(baseUrl, html, "text/html", "utf-8", null)
            }
        },
    )
}
