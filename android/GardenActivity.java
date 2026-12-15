package com.nanoer.petgarden;

import android.app.Activity;
import android.provider.Settings;
import android.net.Uri;
import android.widget.Toast;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.util.Base64;
import android.view.WindowInsets;
import android.webkit.*;
import android.widget.FrameLayout;
import org.json.*;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.HttpsURLConnection;

public final class GardenActivity extends Activity {
    private static final String HOME = "file:///android_asset/index.html";
    private static final String ALIAS = "garden.api.v1";
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private SharedPreferences prefs;
    private WebView browser;
    private TextToSpeech speaker;
    private boolean speechReady;
    private int speechId;
    private boolean listening;
    private boolean pendingFloat, notified, pageReady;
    private String pendingTarget;
    private void startCompanion(){
        if(!Settings.canDrawOverlays(this)){
            new android.app.AlertDialog.Builder(this)
                .setTitle("让伙伴走出小屋")
                .setMessage("需要允许在其他应用上层显示。长按伙伴可以收纳或关闭，回到小屋也会自动结束悬浮。")
                .setNegativeButton("先留在小屋",null)
                .setPositiveButton("去授权",(dialog,which)->{
                    pendingFloat=true;
                    try{
                        startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                Uri.parse("package:"+getPackageName())));
                    }catch(RuntimeException e){
                        pendingFloat=false;
                        Toast.makeText(this,"请在系统设置中允许悬浮窗",Toast.LENGTH_LONG).show();
                    }
                }).show();
            return;
        }
        if(Build.VERSION.SDK_INT>=33 && !notified &&
                checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0){
            notified=true;
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},32);
            return;
        }
        try{
            startForegroundService(new Intent(this,PetOverlay.class));
            browser.postDelayed(()->{if(PetOverlay.active)moveTaskToBack(true);},400);
        }catch(RuntimeException e){
            Toast.makeText(this,"暂时无法悬浮，请检查系统权限。",Toast.LENGTH_LONG).show();
        }
    }
    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code==32)browser.post(this::startCompanion);
    }

    private void deliverTarget(){
        if(!pageReady||pendingTarget==null)return;
        js("window.gardenResume("+JSONObject.quote(pendingTarget)+")");
        pendingTarget=null;
    }
    @Override protected void onResume(){
        super.onResume();
        if(pendingFloat){
            pendingFloat=false;
            if(Settings.canDrawOverlays(this))browser.post(this::startCompanion);
            return;
        }
        if(PetOverlay.active||!PetOverlay.target.isEmpty()){
            pendingTarget=PetOverlay.target;
            PetOverlay.target="";
            PetOverlay.active=false;
            stopService(new Intent(this,PetOverlay.class));
            deliverTarget();
        }
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        prefs = getSharedPreferences("garden", MODE_PRIVATE);
        browser = new WebView(this);
        FrameLayout frame = new FrameLayout(this);
        frame.addView(browser);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            frame.setOnApplyWindowInsetsListener((v,insets)-> {
                android.graphics.Insets edges = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(edges.left,edges.top,edges.right,edges.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        frame.setBackgroundColor(0xffdef4fd);
        setContentView(frame);
        WebSettings settings = browser.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setBlockNetworkLoads(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        browser.setWebChromeClient(new WebChromeClient());
        browser.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view,String url){
                pageReady=HOME.equals(url);
                deliverTarget();
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                String path = request.getUrl().toString();
                if (path.matches("file:///android_asset/(index\\.html|garden\\.(css|js|png)|art\\.js|perch\\.css|companion\\.js)")) return null;
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
        });
        browser.addJavascriptInterface(new Bridge(),"GardenAndroid");
        browser.loadUrl(HOME);
        speaker = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS && speaker != null)
                speechReady = speaker.setLanguage(Locale.SIMPLIFIED_CHINESE) >= 0;
        });
    }

    private void js(String script) {
        runOnUiThread(()->{
            if (browser != null && HOME.equals(browser.getUrl())) browser.evaluateJavascript(script,null);
        });
    }

    private void event(String key,String value) {
        js("window.gardenEvent("+JSONObject.quote(key)+","+JSONObject.quote(value)+")");
    }

    public final class Bridge {
        @JavascriptInterface public void request(int id,String op,String args) {
            worker.execute(()->{
                JSONObject result;
                try {
                    result = handle(op,new JSONObject(args));
                } catch (Exception error) {
                    result = new JSONObject();
                    try {result.put("error",op.equals("relay")?"接力失败，请检查同一 Wi-Fi 下的电脑地址、配对码和接力是否已开启。":op.equals("chat")?"连接失败，请检查网络与模型设置。":"本机保存失败，请检查存储空间或重新设置密钥。");}
                    catch(JSONException ignored) {}
                }
                js("window.gardenResult("+id+","+result.toString()+")");
            });
        }
    }

    private JSONObject handle(String op,JSONObject args) throws Exception {
        JSONObject result = new JSONObject();
        switch(op) {
            case "float":
                runOnUiThread(GardenActivity.this::startCompanion);
                break;
            case "relay":
                return new JSONObject(PetRelay.exchange(args.getString("host"),args.getString("code"),
                        args.getJSONObject("request").toString(),38571));
            case "init":
                result = new JSONObject(prefs.getString("state","{}"));
                result.put("ready",prefs.contains("token"));
                result.put("endpoint",prefs.getString("endpoint","https://api.deepseek.com"));
                result.put("model",prefs.getString("model","deepseek-flash"));
                break;
            case "settings":
                String base = args.getString("endpoint");
                URL url = new URL(base);
                if (!"https".equals(url.getProtocol()) || url.getHost().isEmpty() || url.getUserInfo()!=null
                        || url.getQuery()!=null || url.getRef()!=null)
                    return result.put("error","安卓端需要 HTTPS 基础地址。");
                String token = args.getString("key").trim();
                SharedPreferences.Editor editor = prefs.edit();
                if (args.getBoolean("forget")) editor.remove("token");
                else if (!token.isEmpty()) editor.putString("token",encrypt(token));
                else if (prefs.contains("token") && !base.equals(prefs.getString("endpoint","")))
                    return result.put("error","更换端点请重新输入密钥。");
                if (!editor.putString("endpoint",base).putString("model",args.getString("model")).commit())
                    throw new IOException();
                result.put("ready",prefs.contains("token"));
                break;
            case "write":
                args.remove("ready");
                args.remove("reply");
                if (!prefs.edit().putString("state",args.toString()).commit()) throw new IOException();
                break;
            case "chat":
                return chat(args);
            case "listen":
                runOnUiThread(()->startInput());
                break;
            case "stop":
                runOnUiThread(()->{listening=false;if(speaker!=null)speaker.stop();});
                break;
            case "speak":
                String line = args.getString("text");
                runOnUiThread(()->{
                    if(!speechReady)event("status","请先安装系统中文语音包");
                    else speaker.speak(line,TextToSpeech.QUEUE_FLUSH,null,"garden");
                });
                break;
        }
        return result;
    }

    private SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if(store.containsAlias(ALIAS))return (SecretKey)store.getKey(ALIAS,null);
        KeyGenerator gen = KeyGenerator.getInstance("AES","AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return gen.generateKey();
    }

    private String encrypt(String text) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key());
        return Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+
            Base64.encodeToString(c.doFinal(text.getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
    }

    private String decrypt() throws Exception {
        String[] parts=prefs.getString("token","").split(":");
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(parts[0],Base64.NO_WRAP)));
        return new String(c.doFinal(Base64.decode(parts[1],Base64.NO_WRAP)),StandardCharsets.UTF_8);
    }

    private JSONObject chat(JSONObject args) throws Exception {
        String base=prefs.getString("endpoint","https://api.deepseek.com");
        String model=prefs.getString("model","deepseek-flash");
        JSONObject request=new JSONObject().put("model",model).put("messages",args.getJSONArray("messages"))
                .put("stream",false);
        if (model.startsWith("deepseek") || "api.deepseek.com".equals(new URL(base).getHost())) {
            boolean thinking=args.optBoolean("thinking");
            request.put("thinking",new JSONObject().put("type",thinking?"enabled":"disabled"));
            if(thinking)request.put("reasoning_effort","high");
        }
        HttpsURLConnection connection=(HttpsURLConnection)new URL(base+"/chat/completions").openConnection();
        try {
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(12000);
            connection.setReadTimeout(60000);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type","application/json; charset=utf-8");
            connection.setRequestProperty("Authorization","Bearer "+decrypt());
            connection.setDoOutput(true);
            try(OutputStream out=connection.getOutputStream()){
                out.write(request.toString().getBytes(StandardCharsets.UTF_8));
            }
            int code=connection.getResponseCode();
            if(code!=200)return new JSONObject().put("error",code==401?"密钥无效，请检查 AI 设置。":
                   code==402?"模型账户余额不足。":code==429?"请求过快，请稍后重试。":"模型服务返回 "+code);
            StringBuilder body=new StringBuilder();
            try(BufferedReader reader=new BufferedReader(new InputStreamReader(connection.getInputStream(),StandardCharsets.UTF_8))){
                String line;
                while((line=reader.readLine())!=null) {
                    if(body.length()+line.length()>4000000)throw new IOException();
                    body.append(line);
                }
            }
            String reply=new JSONObject(body.toString()).getJSONArray("choices").getJSONObject(0)
                    .getJSONObject("message").getString("content");
            return new JSONObject().put("reply",reply);
        } finally {connection.disconnect();}
    }

    private void startInput(){
        if(speaker!=null)speaker.stop();
        Intent i=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE,"zh-CN");
        try {
            listening=true;
            speechId=(speechId+1)%30000+1;
            startActivityForResult(i,speechId);
        } catch(Exception e) {
            listening=false;
            event("voice","");
            event("status","设备上没有可用的语音识别服务。");
        }
    }

    @Override protected void onActivityResult(int id,int status,Intent data){
        super.onActivityResult(id,status,data);
        if(id!=speechId || !listening)return;
        listening=false;
        ArrayList<String> matches=data==null?null:data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
        String text=status==RESULT_OK&&matches!=null&&!matches.isEmpty()?matches.get(0):"";
        event("voice",text);
        if(text.isEmpty())event("status","已取消语音输入");
    }

    @Override public void onBackPressed(){
        browser.evaluateJavascript("window.gardenBack && window.gardenBack()",r->{if(!"true".equals(r))finish();});
    }

    @Override protected void onDestroy(){
        worker.shutdownNow();
        if(speaker!=null){speaker.shutdown();speaker=null;}
        browser.destroy();
        browser=null;
        super.onDestroy();
    }
}
