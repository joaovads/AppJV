package br.com.residenciapro.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.CookieManager;
import android.webkit.MimeTypeMap;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Locale;

/**
 * Residência PRO para Android.
 *
 * Abre o mesmo app Streamlit usado no computador: os dados ficam no mesmo Firestore,
 * então tudo o que é feito no celular aparece no Desktop e no bot do Telegram (e vice-versa).
 *
 * O que este app nativo acrescenta ao navegador comum:
 *  - envio de PDFs e imagens (simulados, caderno, cronograma), inclusive vários arquivos;
 *  - microfone para os recursos de voz;
 *  - downloads (PDFs da Biblioteca, backups) direto na pasta Downloads;
 *  - links do Telegram, WhatsApp, e-mail e sites externos abrem no app certo;
 *  - login "manter conectado" preservado (cookies salvos);
 *  - tela cheia do visualizador de imagens, tela sem internet e botão Voltar do Android.
 */
public class MainActivity extends Activity {

    private static final int REQ_ARQUIVO = 101;
    private static final int REQ_MICROFONE = 102;
    private static final String PREFS = "residenciapro";
    private static final String KEY_URL = "app_url";
    private static final String COR_FUNDO = "#070B14";
    private static final String COR_DESTAQUE = "#2F6BFF";
    private static final String ESQUEMA_INTERNO = "residenciapro";

    private WebView web;
    private ProgressBar barra;
    private FrameLayout telaCheia;
    private View viewTelaCheia;
    private WebChromeClient.CustomViewCallback callbackTelaCheia;
    private ValueCallback<Uri[]> callbackArquivo;
    private PermissionRequest pedidoMicrofone;
    private String urlApp;

    // ------------------------------------------------------------------ ciclo de vida

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);
        Window janela = getWindow();
        janela.setStatusBarColor(Color.parseColor(COR_FUNDO));
        janela.setNavigationBarColor(Color.parseColor(COR_FUNDO));

        FrameLayout raiz = new FrameLayout(this);
        raiz.setBackgroundColor(Color.parseColor(COR_FUNDO));

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor(COR_FUNDO));
        raiz.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        barra = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        barra.setMax(100);
        barra.setProgressTintList(ColorStateList.valueOf(Color.parseColor(COR_DESTAQUE)));
        FrameLayout.LayoutParams lpBarra = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3));
        lpBarra.gravity = Gravity.TOP;
        raiz.addView(barra, lpBarra);

        telaCheia = new FrameLayout(this);
        telaCheia.setBackgroundColor(Color.BLACK);
        telaCheia.setVisibility(View.GONE);
        raiz.addView(telaCheia, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        setContentView(raiz);
        configurarWebView();

        urlApp = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_URL, BuildConfig.APP_URL);
        if (estado != null && web.restoreState(estado) != null) {
            return;
        }
        if (!urlValida(urlApp)) {
            pedirEndereco(false);
        } else {
            carregar();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle saida) {
        super.onSaveInstanceState(saida);
        web.saveState(saida);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onPause() {
        CookieManager.getInstance().flush(); // mantém o login salvo
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    // ------------------------------------------------------------------ WebView

    @SuppressLint("SetJavaScriptEnabled")
    private void configurarWebView() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setUserAgentString(s.getUserAgentString() + " ResidenciaPRO-Android/" + BuildConfig.VERSION_NAME);

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest pedido) {
                return tratarLink(pedido.getUrl());
            }

            @Override
            public void onPageStarted(WebView v, String url, Bitmap icone) {
                barra.setVisibility(View.VISIBLE);
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                barra.setVisibility(View.GONE);
                CookieManager.getInstance().flush();
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest pedido, WebResourceError erro) {
                if (pedido.isForMainFrame()) {
                    mostrarTelaSemConexao();
                }
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView v, int progresso) {
                barra.setProgress(progresso);
                barra.setVisibility(progresso < 100 ? View.VISIBLE : View.GONE);
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback, FileChooserParams params) {
                return abrirSeletorDeArquivos(callback, params);
            }

            @Override
            public void onPermissionRequest(PermissionRequest pedido) {
                runOnUiThread(() -> tratarPermissaoWeb(pedido));
            }

            @Override
            public void onShowCustomView(View view, CustomViewCallback callback) {
                entrarTelaCheia(view, callback);
            }

            @Override
            public void onHideCustomView() {
                sairTelaCheia();
            }
        });

        web.setDownloadListener((url, agente, disposicao, mime, tamanho) -> baixar(url, agente, disposicao, mime));
    }

    private void carregar() {
        if (!temInternet()) {
            mostrarTelaSemConexao();
            return;
        }
        web.loadUrl(urlApp);
    }

    /** true = o app cuida do link (abre fora); false = continua dentro do app. */
    private boolean tratarLink(Uri uri) {
        if (uri == null) {
            return false;
        }
        String esquema = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
        if (ESQUEMA_INTERNO.equals(esquema)) {
            String acao = uri.getHost() == null ? "" : uri.getHost();
            if ("endereco".equals(acao)) {
                pedirEndereco(true);
            } else {
                carregar();
            }
            return true;
        }
        if ("http".equals(esquema) || "https".equals(esquema)) {
            return !hostDoApp(uri.getHost()) && abrirFora(uri);
        }
        if ("intent".equals(esquema)) {
            try {
                Intent i = Intent.parseUri(uri.toString(), Intent.URI_INTENT_SCHEME);
                startActivity(i);
            } catch (Exception e) {
                Toast.makeText(this, "Não foi possível abrir este link.", Toast.LENGTH_SHORT).show();
            }
            return true;
        }
        // tg:, mailto:, tel:, whatsapp: etc.
        return abrirFora(uri);
    }

    /** Domínios que continuam dentro do app: o próprio app e o login/hospedagem do Streamlit. */
    private boolean hostDoApp(String host) {
        if (host == null) {
            return true;
        }
        host = host.toLowerCase(Locale.ROOT);
        Uri base = Uri.parse(urlApp == null ? "" : urlApp);
        String hostBase = base.getHost() == null ? "" : base.getHost().toLowerCase(Locale.ROOT);
        return host.equals(hostBase)
                || host.endsWith(".streamlit.app") || host.equals("streamlit.app")
                || host.endsWith(".streamlit.io") || host.equals("streamlit.io")
                || host.endsWith(".streamlitapp.com")
                || host.equals("github.com");
    }

    private boolean abrirFora(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Nenhum app encontrado para abrir este link.", Toast.LENGTH_SHORT).show();
        }
        return true;
    }

    // ------------------------------------------------------------------ envio de arquivos

    private boolean abrirSeletorDeArquivos(ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams params) {
        if (callbackArquivo != null) {
            callbackArquivo.onReceiveValue(null);
        }
        callbackArquivo = callback;

        // O Streamlit informa extensões (".pdf", ".png"); o Android precisa de tipos (application/pdf, image/png).
        LinkedHashSet<String> tipos = new LinkedHashSet<>();
        String[] aceitos = params.getAcceptTypes();
        if (aceitos != null) {
            for (String bruto : aceitos) {
                if (bruto == null) {
                    continue;
                }
                for (String t : bruto.split(",")) {
                    t = t.trim().toLowerCase(Locale.ROOT);
                    if (t.isEmpty()) {
                        continue;
                    }
                    if (t.startsWith(".")) {
                        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(t.substring(1));
                        if (mime == null && t.equals(".jpg")) {
                            mime = "image/jpeg";
                        }
                        if (mime != null) {
                            tipos.add(mime);
                        }
                    } else if (t.contains("/")) {
                        tipos.add(t);
                    }
                }
            }
        }

        Intent escolher = new Intent(Intent.ACTION_GET_CONTENT);
        escolher.addCategory(Intent.CATEGORY_OPENABLE);
        if (tipos.size() == 1) {
            escolher.setType(tipos.iterator().next());
        } else {
            escolher.setType("*/*");
            if (!tipos.isEmpty()) {
                escolher.putExtra(Intent.EXTRA_MIME_TYPES, tipos.toArray(new String[0]));
            }
        }
        if (params.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE) {
            escolher.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        }
        try {
            startActivityForResult(Intent.createChooser(escolher, "Escolher arquivo"), REQ_ARQUIVO);
        } catch (ActivityNotFoundException e) {
            callbackArquivo.onReceiveValue(null);
            callbackArquivo = null;
            Toast.makeText(this, "Nenhum gerenciador de arquivos encontrado.", Toast.LENGTH_SHORT).show();
            return false;
        }
        return true;
    }

    @Override
    protected void onActivityResult(int codigo, int resultado, Intent dados) {
        if (codigo == REQ_ARQUIVO) {
            if (callbackArquivo == null) {
                return;
            }
            Uri[] escolhidos = null;
            if (resultado == RESULT_OK && dados != null) {
                ArrayList<Uri> lista = new ArrayList<>();
                ClipData clip = dados.getClipData();
                if (clip != null) {
                    for (int i = 0; i < clip.getItemCount(); i++) {
                        lista.add(clip.getItemAt(i).getUri());
                    }
                } else if (dados.getData() != null) {
                    lista.add(dados.getData());
                }
                if (!lista.isEmpty()) {
                    escolhidos = lista.toArray(new Uri[0]);
                }
            }
            callbackArquivo.onReceiveValue(escolhidos);
            callbackArquivo = null;
            return;
        }
        super.onActivityResult(codigo, resultado, dados);
    }

    // ------------------------------------------------------------------ microfone

    private void tratarPermissaoWeb(PermissionRequest pedido) {
        boolean querAudio = false;
        for (String recurso : pedido.getResources()) {
            if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(recurso)) {
                querAudio = true;
            }
        }
        if (!querAudio) {
            pedido.deny();
            return;
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            pedido.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else {
            pedidoMicrofone = pedido;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MICROFONE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int codigo, String[] permissoes, int[] resultados) {
        super.onRequestPermissionsResult(codigo, permissoes, resultados);
        if (codigo == REQ_MICROFONE && pedidoMicrofone != null) {
            if (resultados.length > 0 && resultados[0] == PackageManager.PERMISSION_GRANTED) {
                pedidoMicrofone.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                pedidoMicrofone.deny();
                Toast.makeText(this, "Sem permissão de microfone. Ative em Configurações do Android.", Toast.LENGTH_LONG).show();
            }
            pedidoMicrofone = null;
        }
    }

    // ------------------------------------------------------------------ downloads

    private void baixar(String url, String agente, String disposicao, String mime) {
        if (url == null || url.startsWith("blob:") || url.startsWith("data:")) {
            Toast.makeText(this, "Este arquivo não pode ser baixado pelo app. Abra o Residência PRO no navegador para baixá-lo.", Toast.LENGTH_LONG).show();
            return;
        }
        try {
            String nome = URLUtil.guessFileName(url, disposicao, mime);
            DownloadManager.Request pedido = new DownloadManager.Request(Uri.parse(url));
            if (mime != null) {
                pedido.setMimeType(mime);
            }
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null) {
                pedido.addRequestHeader("Cookie", cookie);
            }
            pedido.addRequestHeader("User-Agent", agente);
            pedido.setTitle(nome);
            pedido.setDescription("Residência PRO");
            pedido.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            pedido.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, nome);
            DownloadManager gerenciador = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            gerenciador.enqueue(pedido);
            Toast.makeText(this, "Baixando " + nome + " para a pasta Downloads…", Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            abrirFora(Uri.parse(url));
        }
    }

    // ------------------------------------------------------------------ tela cheia (visualizador de imagens)

    private void entrarTelaCheia(View view, WebChromeClient.CustomViewCallback callback) {
        if (viewTelaCheia != null) {
            callback.onCustomViewHidden();
            return;
        }
        viewTelaCheia = view;
        callbackTelaCheia = callback;
        telaCheia.addView(view, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        telaCheia.setVisibility(View.VISIBLE);
        esconderBarrasDoSistema(true);
    }

    private void sairTelaCheia() {
        if (viewTelaCheia == null) {
            return;
        }
        telaCheia.removeView(viewTelaCheia);
        telaCheia.setVisibility(View.GONE);
        viewTelaCheia = null;
        if (callbackTelaCheia != null) {
            callbackTelaCheia.onCustomViewHidden();
            callbackTelaCheia = null;
        }
        esconderBarrasDoSistema(false);
    }

    @SuppressWarnings("deprecation")
    private void esconderBarrasDoSistema(boolean esconder) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController controle = getWindow().getInsetsController();
            if (controle == null) {
                return;
            }
            if (esconder) {
                controle.hide(WindowInsets.Type.systemBars());
                controle.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            } else {
                controle.show(WindowInsets.Type.systemBars());
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(esconder
                    ? View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    : View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    // ------------------------------------------------------------------ botão Voltar

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (viewTelaCheia != null) {
            sairTelaCheia();
            return;
        }
        if (web.canGoBack()) {
            web.goBack();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Residência PRO")
                .setItems(new String[]{"Recarregar", "Trocar endereço do app", "Sair do app"}, (d, qual) -> {
                    if (qual == 0) {
                        carregar();
                    } else if (qual == 1) {
                        pedirEndereco(true);
                    } else {
                        finish();
                    }
                })
                .show();
    }

    // ------------------------------------------------------------------ endereço do app

    private boolean urlValida(String url) {
        return url != null && (url.startsWith("https://") || url.startsWith("http://")) && url.length() > 10;
    }

    private void pedirEndereco(boolean cancelavel) {
        final EditText campo = new EditText(this);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setSingleLine(true);
        campo.setHint("https://seu-app.streamlit.app");
        campo.setText(urlValida(urlApp) ? urlApp : "https://");
        campo.setSelection(campo.getText().length());
        LinearLayout caixa = new LinearLayout(this);
        caixa.setPadding(dp(22), dp(8), dp(22), 0);
        caixa.addView(campo, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        AlertDialog.Builder dialogo = new AlertDialog.Builder(this)
                .setTitle("Endereço do Residência PRO")
                .setMessage("Cole o endereço que você abre no computador (o mesmo app, os mesmos dados).")
                .setView(caixa)
                .setCancelable(cancelavel)
                .setPositiveButton("Abrir", (d, w) -> {
                    String digitado = campo.getText().toString().trim();
                    if (!digitado.startsWith("http")) {
                        digitado = "https://" + digitado;
                    }
                    if (digitado.endsWith("/")) {
                        digitado = digitado.substring(0, digitado.length() - 1);
                    }
                    if (!urlValida(digitado)) {
                        Toast.makeText(this, "Endereço inválido.", Toast.LENGTH_SHORT).show();
                        pedirEndereco(cancelavel);
                        return;
                    }
                    urlApp = digitado;
                    SharedPreferences.Editor ed = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
                    ed.putString(KEY_URL, urlApp).apply();
                    carregar();
                });
        if (cancelavel) {
            dialogo.setNegativeButton("Cancelar", null);
        }
        dialogo.show();
    }

    // ------------------------------------------------------------------ sem internet

    private void mostrarTelaSemConexao() {
        String html = "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
                + "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:" + COR_FUNDO + ";"
                + "font-family:sans-serif;color:#E8ECF5;text-align:center}div{padding:28px;max-width:340px}"
                + "h1{font-size:22px;margin:18px 0 8px}p{color:#8C96AB;line-height:1.5;font-size:15px}"
                + "a{display:block;margin:12px 0 0;padding:15px;border-radius:999px;text-decoration:none;font-weight:700}"
                + ".p{background:" + COR_DESTAQUE + ";color:#fff}.s{border:1px solid #1F2A3F;color:#E8ECF5}</style></head><body><div>"
                + "<svg width='56' height='56' viewBox='0 0 28 28'><rect width='28' height='28' rx='8' fill='" + COR_DESTAQUE + "'/>"
                + "<path d='M3 15h6l2-5 3 10 3-13 2 8h6' fill='none' stroke='#fff' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/></svg>"
                + "<h1>Sem conexão</h1><p>Não foi possível abrir o Residência PRO. Verifique a internet e tente de novo.</p>"
                + "<a class='p' href='" + ESQUEMA_INTERNO + "://recarregar'>Tentar de novo</a>"
                + "<a class='s' href='" + ESQUEMA_INTERNO + "://endereco'>Trocar endereço do app</a>"
                + "</div></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
        barra.setVisibility(View.GONE);
    }

    private boolean temInternet() {
        ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
        if (cm == null) {
            return true;
        }
        Network rede = cm.getActiveNetwork();
        if (rede == null) {
            return false;
        }
        NetworkCapabilities cap = cm.getNetworkCapabilities(rede);
        return cap != null && cap.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
