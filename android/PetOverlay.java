package com.nanoer.petgarden;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.PixelFormat;
import android.os.*;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.*;
import android.webkit.*;
import org.json.*;

/** Activated only by the user's action in the garden. Owns a single small touch surface. */
public final class PetOverlay extends Service {
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WindowManager manager;
    private WindowManager.LayoutParams frame;
    private WebView pet;
    private int maxX, maxY;
    private float density;
    private float startX,startY;
    private int left,top;
    private boolean dragging;
    private String view="pet";
    private SharedPreferences store;
    static volatile boolean active;
    static String target="";

    @Override public IBinder onBind(Intent i){ return null; }

    @Override public int onStartCommand(Intent input,int flags,int id) {
        if(input==null||"stop".equals(input.getAction())||!Settings.canDrawOverlays(this)){
            stopSelf();
            return START_NOT_STICKY;
        }
        if(pet!=null)return START_NOT_STICKY;
        NotificationManager notices=getSystemService(NotificationManager.class);
        notices.createNotificationChannel(new NotificationChannel("perch","桌面陪伴",NotificationManager.IMPORTANCE_LOW));
        int immutable=PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT;
        PendingIntent back=PendingIntent.getActivity(this,1,new Intent(this,GardenActivity.class),immutable);
        PendingIntent stop=PendingIntent.getService(this,2,new Intent(this,PetOverlay.class).setAction("stop"),immutable);
        Notification note=new Notification.Builder(this,"perch")
                .setSmallIcon(android.R.drawable.btn_star_big_on).setContentTitle("桌面伙伴正在陪你")
                .setContentText("轻触摸头，长按打开菜单，拖动换位置。")
                .setOngoing(true).setContentIntent(back)
                .addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,"关闭悬浮",stop).build())
                .build();
        startForeground(31,note);
        active=true;
        target="home";
        manager=getSystemService(WindowManager.class);
        store=getSharedPreferences("garden",MODE_PRIVATE);
        frame=new WindowManager.LayoutParams(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
             WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
             PixelFormat.TRANSLUCENT);
        frame.gravity=Gravity.TOP|Gravity.LEFT;
        measure();
        frame.x=maxX;
        frame.y=maxY/2;
        layout("pet");
        pet=new WebView(this);
        pet.setBackgroundColor(0);
        pet.setVerticalScrollBarEnabled(false);
        pet.setHorizontalScrollBarEnabled(false);
        pet.setOverScrollMode(View.OVER_SCROLL_NEVER);
        pet.setLongClickable(false);
        pet.setOnLongClickListener(v->true);
        WebSettings web=pet.getSettings();
        web.setJavaScriptEnabled(true);
        web.setBlockNetworkLoads(true);
        web.setAllowContentAccess(false);
        web.setAllowFileAccess(false);
        web.setAllowFileAccessFromFileURLs(false);
        web.setAllowUniversalAccessFromFileURLs(false);
        pet.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return true;}
        });
        Bridge bridge=new Bridge();
        pet.addJavascriptInterface(bridge,"PetOverlay");
        pet.addJavascriptInterface(bridge,"GardenAndroid");
        pet.setOnTouchListener((v,event)->{
            switch(event.getActionMasked()){
                case MotionEvent.ACTION_DOWN:
                    startX=event.getRawX();startY=event.getRawY();
                    left=frame.x;top=frame.y;dragging=false;break;
                case MotionEvent.ACTION_MOVE:
                    float dx=event.getRawX()-startX,dy=event.getRawY()-startY;
                    if(!view.equals("menu")&&Math.hypot(dx,dy)>6*density)dragging=true;
                    if(dragging){
                        frame.x=left+Math.round(dx);
                        frame.y=top+Math.round(dy);
                        place();
                    }
                    break;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    if(dragging&&view.equals("mini")){
                        frame.x=frame.x<maxX/2?0:maxX;
                        place();
                    }
                    dragging=false;
                    break;
            }
            return false;
        });
        try {
            manager.addView(pet,frame);
            pet.loadUrl("file:///android_asset/index.html");
        } catch(RuntimeException problem){
            android.widget.Toast.makeText(this,"请检查悬浮窗权限",android.widget.Toast.LENGTH_LONG).show();
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    private void measure(){
        DisplayMetrics d=getResources().getDisplayMetrics();
        maxX=d.widthPixels;maxY=d.heightPixels;density=d.density;
    }
    private void layout(String mode){
        view=mode;
        int cx=frame.x+frame.width/2, cy=frame.y+frame.height/2;
        int width=mode.equals("menu")?316:mode.equals("mini")?80:168;
        int height=mode.equals("menu")?320:mode.equals("mini")?78:202;
        frame.width=Math.min(maxX,Math.round(width*density));
        frame.height=Math.min(maxY,Math.round(height*density));
        frame.x=cx-frame.width/2;frame.y=cy-frame.height/2;
        place();
    }
    private void place(){
        frame.x=Math.max(0,Math.min(maxX-frame.width,frame.x));
        frame.y=Math.max(0,Math.min(maxY-frame.height,frame.y));
        if(pet!=null&&pet.isAttachedToWindow())manager.updateViewLayout(pet,frame);
    }
    @Override public void onConfigurationChanged(Configuration config){
        super.onConfigurationChanged(config);
        if(frame!=null){measure();layout(view);}
    }

    public final class Bridge {
        @JavascriptInterface public void surface(String op,String value){
            ui.post(()->{
                if(pet==null)return;
                if(op.equals("quit")){stopSelf();return;}
                if(op.equals("view"))layout(value);
                if(op.equals("open")){
                    target=value;
                    startActivity(new Intent(PetOverlay.this,GardenActivity.class)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP));
                    stopSelf();
                }
            });
        }
        @JavascriptInterface public void request(int id,String op,String raw){
            JSONObject result=new JSONObject();
            try {
                if(op.equals("init")){
                    result=new JSONObject(store.getString("state","{}"));
                }else if(op.equals("write")&&active){
                    JSONObject data=new JSONObject(raw);
                    data.remove("model");data.remove("endpoint");data.remove("ready");data.remove("reply");
                    store.edit().putString("state",data.toString()).apply();
                }
            }catch(Exception ignored){}
            String js="window.gardenResult("+id+","+result.toString()+")";
            ui.post(()->{if(pet!=null)pet.evaluateJavascript(js,null);});
        }
    }
    @Override public void onDestroy(){
        active=false;
        ui.removeCallbacksAndMessages(null);
        if(pet!=null){
            if(pet.isAttachedToWindow())manager.removeViewImmediate(pet);
            pet.destroy();
            pet=null;
        }
        stopForeground(true);
        super.onDestroy();
    }
}
