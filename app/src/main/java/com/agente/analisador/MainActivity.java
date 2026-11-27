package com.agente.analisador;

import android.app.Activity;
import android.app.AppOpsManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageStatsManager;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.content.Intent;
import android.net.Uri;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.List;

public class MainActivity extends Activity {
    static final String URL = "http://127.0.0.1:8080";
    WebView w;
    int tentativas = 0;
    boolean iniciou = false;
    Handler h = new Handler(Looper.getMainLooper());
    ValueCallback<Uri[]> envio;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        w = new WebView(this);
        setContentView(w);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        w.addJavascriptInterface(new Ponte(), "Android");
        w.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (envio != null) envio.onReceiveValue(null);
                envio = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                try {
                    startActivityForResult(Intent.createChooser(i, "Escolha o personagem"), 7);
                } catch (Exception e) { envio = null; return false; }
                return true;
            }
        });
        w.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (!r.isForMainFrame()) return;
                if (!iniciou) { iniciou = true; iniciarTermux(); }
                if (tentativas++ < 30) {
                    v.loadData("<h2 style='font-family:sans-serif;text-align:center;margin-top:30%'>🤖 Acordando o agente...</h2>", "text/html; charset=utf-8", "utf-8");
                    h.postDelayed(new Runnable() { public void run() { w.loadUrl(URL); } }, 2000);
                } else {
                    tentativas = 0; iniciou = false;
                    v.loadData("<h3 style='font-family:sans-serif;padding:20px'>Não consegui acordar o agente.<br><br>No Termux, cole esta linha e aperte Enter:<br><br><code>sed -i '/allow-external-apps/d' ~/.termux/termux.properties; echo 'allow-external-apps=true' &gt;&gt; ~/.termux/termux.properties; termux-reload-settings</code><br><br>Depois feche o Termux por completo e toque em: <a href='http://127.0.0.1:8080'>Tentar de novo</a><br><br>Se ainda falhar: rode <code>bash instalar.sh</code> no Termux e ative 'Executar comandos no Termux' nas permissões do app.</h3>", "text/html; charset=utf-8", "utf-8");
                }
            }
        });
        w.loadUrl(URL);
    }

    void iniciarTermux() {
        try {
            Intent i = new Intent("com.termux.RUN_COMMAND");
            i.setClassName("com.termux", "com.termux.app.RunCommandService");
            i.putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/bash");
            i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{"-c", "cd ~/agente && python app.py"});
            i.putExtra("com.termux.RUN_COMMAND_WORKDIR", "/data/data/com.termux/files/home");
            i.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(i); else startService(i);
        } catch (Exception e) { }
    }

    class Ponte {
        String rotulo(String pkg) throws Exception {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString();
        }

        @JavascriptInterface
        public String listarApps() {
            JSONArray a = new JSONArray();
            try {
                PackageManager pm = getPackageManager();
                Intent i = new Intent(Intent.ACTION_MAIN);
                i.addCategory(Intent.CATEGORY_LAUNCHER);
                List<ResolveInfo> l = pm.queryIntentActivities(i, 0);
                for (ResolveInfo ri : l) {
                    if (ri.activityInfo.packageName.equals(getPackageName())) continue;
                    JSONObject o = new JSONObject();
                    o.put("pkg", ri.activityInfo.packageName);
                    o.put("label", ri.loadLabel(pm).toString());
                    a.put(o);
                }
            } catch (Exception e) { }
            return a.toString();
        }

        @JavascriptInterface
        public void abrirPermissaoUso() {
            Intent i = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        }

        @JavascriptInterface
        public String appAberto() {
            try {
                AppOpsManager ops = (AppOpsManager) getSystemService(APP_OPS_SERVICE);
                int m = ops.checkOpNoThrow("android:get_usage_stats", android.os.Process.myUid(), getPackageName());
                if (m != AppOpsManager.MODE_ALLOWED) return "{\"erro\":\"permissao\"}";
                ResolveInfo hr = getPackageManager().resolveActivity(
                        new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY);
                String home = hr != null ? hr.activityInfo.packageName : "";
                UsageStatsManager u = (UsageStatsManager) getSystemService(USAGE_STATS_SERVICE);
                long fim = System.currentTimeMillis();
                UsageEvents ev = u.queryEvents(fim - 600000, fim);
                UsageEvents.Event e = new UsageEvents.Event();
                String ultimo = null;
                while (ev.hasNextEvent()) {
                    ev.getNextEvent(e);
                    String p = e.getPackageName();
                    if (e.getEventType() == UsageEvents.Event.MOVE_TO_FOREGROUND && !p.equals(getPackageName())
                            && !p.equals(home) && !p.equals("com.termux")) ultimo = p;
                }
                if (ultimo == null) return "{\"erro\":\"nenhum\"}";
                JSONObject o = new JSONObject();
                o.put("pkg", ultimo);
                o.put("label", rotulo(ultimo));
                return o.toString();
            } catch (Exception ex) {
                return "{\"erro\":\"nenhum\"}";
            }
        }

        @JavascriptInterface
        public void abrirApp(String pkg) {
            Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
            if (i != null) startActivity(i);
        }

        @JavascriptInterface
        public void enviarApk(final String pkg) {
            new Thread(new Runnable() {
                public void run() {
                    String resp;
                    try {
                        ApplicationInfo ai = getPackageManager().getApplicationInfo(pkg, 0);
                        File f = new File(ai.sourceDir);
                        HttpURLConnection c = (HttpURLConnection) new java.net.URL(URL + "/api/apk?pkg="
                                + URLEncoder.encode(pkg, "UTF-8") + "&label=" + URLEncoder.encode(rotulo(pkg), "UTF-8")).openConnection();
                        c.setRequestMethod("POST");
                        c.setDoOutput(true);
                        c.setReadTimeout(1200000);
                        c.setFixedLengthStreamingMode(f.length());
                        InputStream in = new FileInputStream(f);
                        OutputStream out = c.getOutputStream();
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                        out.close();
                        in.close();
                        BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                        StringBuilder sb = new StringBuilder();
                        String linha;
                        while ((linha = r.readLine()) != null) sb.append(linha);
                        resp = sb.toString();
                    } catch (Exception e) {
                        resp = "{\"status\":\"erro\",\"msg\":" + JSONObject.quote(String.valueOf(e)) + "}";
                    }
                    final String js = "onApk(" + JSONObject.quote(resp) + ")";
                    runOnUiThread(new Runnable() { public void run() { w.evaluateJavascript(js, null); } });
                }
            }).start();
        }
    }

    @Override
    protected void onActivityResult(int rc, int res, Intent d) {
        if (rc == 7 && envio != null) {
            envio.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, d));
            envio = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (w.canGoBack()) w.goBack(); else super.onBackPressed();
    }
}
