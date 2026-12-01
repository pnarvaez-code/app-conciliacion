package py.edu.columbia.conciliachain

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.view.View
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.bottomnavigation.BottomNavigationView

class MainActivity : AppCompatActivity() {

    private lateinit var toolbar: MaterialToolbar
    private lateinit var toolbarTitle: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var bottomNav: BottomNavigationView

    private lateinit var swipePyme: SwipeRefreshLayout
    private lateinit var swipeBanco: SwipeRefreshLayout
    private lateinit var swipeAuditor: SwipeRefreshLayout

    private lateinit var webPyme: WebView
    private lateinit var webBanco: WebView
    private lateinit var webAuditor: WebView

    private var activeTabId: Int = R.id.nav_pyme
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val urlPyme = "https://conciliachain-pyme-pn26.azurewebsites.net"
    private val urlBanco = "https://conciliachain-banco-pn26.azurewebsites.net"
    private val urlAuditor = "https://conciliachain-auditor-pn26.azurewebsites.net"

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val callback = filePathCallback ?: return@registerForActivityResult
        val uris = WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data)
        callback.onReceiveValue(uris)
        filePathCallback = null
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        toolbar = findViewById(R.id.toolbar)
        toolbarTitle = findViewById(R.id.toolbarTitle)
        progressBar = findViewById(R.id.progressBar)
        bottomNav = findViewById(R.id.bottomNav)

        swipePyme = findViewById(R.id.swipePyme)
        swipeBanco = findViewById(R.id.swipeBanco)
        swipeAuditor = findViewById(R.id.swipeAuditor)

        webPyme = findViewById(R.id.webPyme)
        webBanco = findViewById(R.id.webBanco)
        webAuditor = findViewById(R.id.webAuditor)

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webPyme, true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webBanco, true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webAuditor, true)

        setupWebView(webPyme, swipePyme, urlPyme)
        setupWebView(webBanco, swipeBanco, urlBanco)
        setupWebView(webAuditor, swipeAuditor, urlAuditor)

        checkBiometricAuth()

        toolbar.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                R.id.action_reload -> {
                    activeWebView().reload()
                    true
                }
                R.id.action_home -> {
                    activeWebView().loadUrl(activeBaseUrl())
                    true
                }
                R.id.action_logout -> {
                    CookieManager.getInstance().removeAllCookies(null)
                    CookieManager.getInstance().flush()
                    webPyme.clearCache(true)
                    webPyme.clearHistory()
                    webBanco.clearCache(true)
                    webBanco.clearHistory()
                    webAuditor.clearCache(true)
                    webAuditor.clearHistory()
                    activeWebView().loadUrl(activeBaseUrl())
                    Toast.makeText(this, "Sesión cerrada", Toast.LENGTH_SHORT).show()
                    true
                }
                R.id.action_about -> {
                    AlertDialog.Builder(this)
                        .setTitle("Acerca de ConciliaChain")
                        .setMessage("ConciliaChain-Android\n\nDesarrollado por:\n• Pedro Narváez\n• Ariel Torres\n\nRepositorio GitHub:\nhttps://github.com/pedronarvaez/ConciliaChain-Android")
                        .setPositiveButton("Cerrar") { dialog, _ -> dialog.dismiss() }
                        .show()
                    true
                }
                else -> false
            }
        }

        bottomNav.setOnItemSelectedListener { item ->
            switchTab(item.itemId)
            true
        }

        switchTab(R.id.nav_pyme)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val wv = activeWebView()
                if (wv.canGoBack()) {
                    wv.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView(webView: WebView, swipe: SwipeRefreshLayout, initialUrl: String) {
        with(webView.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = true
            loadWithOverviewMode = true
            useWideViewPort = true
            builtInZoomControls = true
            displayZoomControls = false
        }

        swipe.setColorSchemeResources(R.color.emerald, R.color.navy)
        swipe.setOnRefreshListener { webView.reload() }

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?
            ): Boolean {
                val url = request?.url?.toString() ?: return false
                return if (url.startsWith("http://") || url.startsWith("https://")) {
                    false
                } else {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    true
                }
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                swipe.isRefreshing = false
                if (view == activeWebView()) {
                    progressBar.visibility = View.GONE
                }
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView?, newProgress: Int) {
                if (view == activeWebView()) {
                    if (newProgress < 100) {
                        progressBar.visibility = View.VISIBLE
                        progressBar.progress = newProgress
                    } else {
                        progressBar.visibility = View.GONE
                    }
                }
            }

            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback
                val intent = fileChooserParams?.createIntent()
                    ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "*/*"
                    }
                fileChooserLauncher.launch(intent)
                return true
            }
        }

        webView.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            try {
                val request = DownloadManager.Request(Uri.parse(url)).apply {
                    setMimeType(mimeType)
                    val cookies = CookieManager.getInstance().getCookie(url)
                    if (!cookies.isNullOrEmpty()) addRequestHeader("cookie", cookies)
                    addRequestHeader("User-Agent", userAgent)
                    val filename = URLUtil.guessFileName(url, contentDisposition, mimeType)
                    setTitle(filename)
                    setDescription("Descargando desde ConciliaChain")
                    setNotificationVisibility(
                        DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                    )
                    setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename)
                }
                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                dm.enqueue(request)
                Toast.makeText(this, "Descargando en Descargas...", Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            }
        }

        webView.loadUrl(initialUrl)
    }

    private fun switchTab(tabId: Int) {
        activeTabId = tabId
        swipePyme.visibility = if (tabId == R.id.nav_pyme) View.VISIBLE else View.GONE
        swipeBanco.visibility = if (tabId == R.id.nav_banco) View.VISIBLE else View.GONE
        swipeAuditor.visibility = if (tabId == R.id.nav_auditor) View.VISIBLE else View.GONE
        toolbarTitle.text = when (tabId) {
            R.id.nav_pyme -> "ConciliaChain · PYME"
            R.id.nav_banco -> "ConciliaChain · Banco"
            else -> "ConciliaChain · Conciliador"
        }
        progressBar.visibility = View.GONE
    }

    private fun activeWebView(): WebView = when (activeTabId) {
        R.id.nav_pyme -> webPyme
        R.id.nav_banco -> webBanco
        else -> webAuditor
    }

    private fun activeBaseUrl(): String = when (activeTabId) {
        R.id.nav_pyme -> urlPyme
        R.id.nav_banco -> urlBanco
        else -> urlAuditor
    }

    private fun checkBiometricAuth() {
        val biometricManager = BiometricManager.from(this)
        when (biometricManager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)) {
            BiometricManager.BIOMETRIC_SUCCESS -> {
                val executor = ContextCompat.getMainExecutor(this)
                val biometricPrompt = BiometricPrompt(this, executor,
                    object : BiometricPrompt.AuthenticationCallback() {
                        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                            super.onAuthenticationError(errorCode, errString)
                            Toast.makeText(applicationContext, "Autenticación requerida: $errString", Toast.LENGTH_SHORT).show()
                        }

                        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                            super.onAuthenticationSucceeded(result)
                            Toast.makeText(applicationContext, "Acceso autorizado", Toast.LENGTH_SHORT).show()
                        }

                        override fun onAuthenticationFailed() {
                            super.onAuthenticationFailed()
                            Toast.makeText(applicationContext, "Autenticación fallida", Toast.LENGTH_SHORT).show()
                        }
                    })

                val promptInfo = BiometricPrompt.PromptInfo.Builder()
                    .setTitle("ConciliaChain - Seguridad")
                    .setSubtitle("Autentícate para acceder a la aplicación")
                    .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                    .build()

                biometricPrompt.authenticate(promptInfo)
            }
            else -> {
                // Biometrics not available/enrolled
            }
        }
    }
}
