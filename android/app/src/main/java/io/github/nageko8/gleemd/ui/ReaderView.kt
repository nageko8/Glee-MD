/*
 * Vista de lectura: un WebView con el documento renderizado por :core.
 *
 * Equivalente de gleemd/viewer.py:
 *
 *  * Carga el HTML con la base https://gleemd.local/doc/<carpeta>/ y atiende
 *    esas peticiones en shouldInterceptRequest: /_assets/ sale de los assets
 *    de la app (highlight.js, mermaid.min.js) y /doc/ de la carpeta abierta en el panel
 *    (imágenes relativas). Nada sale a la red salvo imágenes http(s).
 *  * El script del documento (core/Markdown.kt) habla con la app por el
 *    puente `GleeBridge`: un toque fuera de un enlace (muestra u oculta el
 *    dock), cada desplazamiento (seguir donde lo dejé) y los enlaces.
 *  * Buscar texto con findAllAsync (ReaderController).
 *  * Índice: el script avisa del título que se lee (onHeading) y
 *    ReaderController.goTo(id) salta a uno con evaluateJavascript (lo inyecta
 *    la app, así que la Content-Security-Policy del documento no lo bloquea).
 *  * Sin recargas (ReaderPage): la página entera solo se carga al abrir otro
 *    documento o cambiar de tema. Al escribir solo cambia el cuerpo, que se
 *    manda con `gleeSetBody` (evaluateJavascript). Un WebView nuevo (al entrar
 *    en edición o cambiar de vista) vuelve a la posición actual con
 *    `gleeRestore`, no a la que llevaba la página al generarse.
 *  * Los assets (highlight.js, 127 KB) se leen una sola vez y se guardan en memoria.
 *    mermaid.min.js (5,7 MB) solo se pide si el documento tiene un diagrama.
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
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.util.concurrent.ConcurrentHashMap

/**
 * Lo que muestra la vista.
 *
 * @param key identifica la página entera (documento + tema). Si no cambia, solo cambia [body].
 * @param html página completa (buildDocument), generada con [pageBody].
 * @param body cuerpo actual; si es distinto de [pageBody], se manda con `gleeSetBody`.
 */
data class ReaderPage(val key: Any, val html: String, val pageBody: String, val body: String)

/** Estado de carga de un WebView (va en su `tag`). */
private class LoadState {
    var html: String? = null
    var base: String? = null
    var loaded = false
    var shownBody: String? = null
    var wantBody: String? = null
    var restoreOnLoad = false

    /** Manda el cuerpo pendiente a la página, si ya ha cargado. */
    fun sync(view: WebView) {
        val want = wantBody ?: return
        if (!loaded || want === shownBody || want == shownBody) return
        shownBody = want
        view.evaluateJavascript("window.gleeSetBody && window.gleeSetBody(${org.json.JSONObject.quote(want)})", null)
    }
}

/** Assets ya leídos (highlight.js y sus estilos): se leen una sola vez. */
private val assetCache = ConcurrentHashMap<String, ByteArray>()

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

    /** Se cargó otra página: la búsqueda anterior ya no vale. */
    internal fun onPageLoaded() {
        lastQuery = ""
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
    page: ReaderPage?,
    baseUrl: String,
    modifier: Modifier = Modifier,
    controller: ReaderController? = null,
    scrollFraction: () -> Double = { 0.0 },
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
    val fraction by rememberUpdatedState(scrollFraction)

    AndroidView(
        modifier = modifier,
        factory = { context ->
            WebView(context).apply {
                tag = LoadState()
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
                                    val bytes = assetCache.getOrPut(name) { context.assets.open(name).use { it.readBytes() } }
                                    WebResourceResponse(mime, "utf-8", ByteArrayInputStream(bytes))
                                }
                                path.startsWith("/doc/") -> resource(path.removePrefix("/doc/"))
                                    ?.let { (mime, stream) -> WebResourceResponse(mime, null, stream) }
                                else -> null
                            }
                        }.getOrNull() ?: WebResourceResponse("text/plain", "utf-8", 404, "No encontrado", emptyMap(), null)
                    }

                    override fun onPageFinished(view: WebView, url: String?) {
                        val state = view.tag as? LoadState ?: return
                        state.loaded = true
                        controller?.onPageLoaded()
                        if (state.restoreOnLoad) {
                            state.restoreOnLoad = false
                            view.evaluateJavascript("window.gleeRestore && window.gleeRestore(${fraction()})", null)
                        }
                        state.sync(view)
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
            val state = view.tag as LoadState
            // page null: aún se está generando (ver GleeApp), se deja lo anterior.
            if (page != null) {
                if (state.html !== page.html || state.base != baseUrl) {
                    // Un WebView nuevo, o la misma página con otra base: la posición
                    // que lleva la página puede ser vieja; se restaura la actual.
                    state.restoreOnLoad = state.html == null || state.html === page.html
                    state.html = page.html
                    state.base = baseUrl
                    state.loaded = false
                    state.shownBody = page.pageBody
                    state.wantBody = page.body
                    view.loadDataWithBaseURL(baseUrl, page.html, "text/html", "utf-8", null)
                } else {
                    state.wantBody = page.body
                    state.sync(view)
                }
            }
        },
    )
}
