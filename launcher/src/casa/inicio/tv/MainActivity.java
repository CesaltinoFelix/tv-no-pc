package casa.inicio.tv;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.GridView;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Random;

public class MainActivity extends Activity {
    static final String[][] ATALHOS = {
            {"com.hisilicon.tvui", "TV e HDMI"},
            {"com.google.android.youtube.tv", "YouTube"},
            {"com.spotify.tv.android", "Spotify"},
            {"com.android.chrome", "Chrome"},
            {"com.android.vending", "Play Store"},
            {"com.hisilicon.miracast", "Miracast"},
            {"com.ionitech.airscreen", "AirScreen"},
            {"com.android.tv.settings", "Definições"},
    };
    static final String FONTES_PKG = "com.hisilicon.tvsetting";
    static final String FONTES_ATIV = "com.hisilicon.tvsetting.main.QuickSourceActivity";
    static final String INICIO_ORIGINAL_PKG = "com.zeasn.launcher";
    static final String INICIO_ORIGINAL_ATIV = "com.zeasn.launcher.ui.MainActivity";
    static final long INTERVALO = 9000;
    static final long FUNDIR = 1800;
    static final long ESCONDER = 9000;

    float dp;
    Handler h;
    PackageManager pm;
    FrameLayout raiz;
    ImageView[] imgs = new ImageView[2];
    Bitmap[] bms = new Bitmap[2];
    int frente = 0;
    List<File> fotos = new ArrayList<File>();
    int pos = 0;
    volatile Bitmap pendente;
    volatile boolean aCarregar;
    boolean ativo;
    TextView hora, data;
    View blocoRelogio;
    HorizontalScrollView barraScroll;
    LinearLayout barra;
    boolean barraVisivel;
    int ultimoFoco = 0;
    FrameLayout grelha;
    GridView gv;
    boolean grelhaVisivel;
    List<ResolveInfo> todas;
    SimpleDateFormat fmtHora = new SimpleDateFormat("HH:mm", new Locale("pt", "PT"));
    SimpleDateFormat fmtData = new SimpleDateFormat("EEEE, d 'de' MMMM", new Locale("pt", "PT"));

    int p(float v) {
        return (int) (v * dp + 0.5f);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        dp = getResources().getDisplayMetrics().density;
        h = new Handler(Looper.getMainLooper());
        pm = getPackageManager();
        getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        construir();
        carregarLista();
    }

    GradientDrawable cartao(int cor) {
        GradientDrawable g = new GradientDrawable();
        g.setCornerRadius(p(16));
        g.setColor(cor);
        return g;
    }

    View gradiente(int c1, int c2, int altura, int gravidade) {
        View v = new View(this);
        v.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{c1, c2}));
        raiz.addView(v, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, p(altura), gravidade));
        return v;
    }

    TextView texto(float tamanho, int cor, Typeface tf) {
        TextView t = new TextView(this);
        t.setTextSize(TypedValue.COMPLEX_UNIT_PX, p(tamanho));
        t.setTextColor(cor);
        t.setTypeface(tf);
        t.setShadowLayer(p(8), 0, p(2), 0x99000000);
        t.setIncludeFontPadding(false);
        return t;
    }

    View tile(CharSequence nome, Drawable icone, boolean focavel) {
        LinearLayout t = new LinearLayout(this);
        t.setOrientation(LinearLayout.VERTICAL);
        t.setGravity(Gravity.CENTER_HORIZONTAL);
        t.setPadding(p(14), p(14), p(14), p(12));
        ImageView i = new ImageView(this);
        i.setImageDrawable(icone);
        t.addView(i, new LinearLayout.LayoutParams(p(64), p(64)));
        TextView l = texto(15, Color.WHITE, Typeface.DEFAULT);
        l.setText(nome);
        l.setSingleLine(true);
        l.setEllipsize(TextUtils.TruncateAt.END);
        l.setGravity(Gravity.CENTER);
        l.setPadding(0, p(9), 0, 0);
        t.addView(l, new LinearLayout.LayoutParams(p(112), ViewGroup.LayoutParams.WRAP_CONTENT));
        if (focavel) {
            t.setBackground(cartao(0x2EFFFFFF));
            t.setFocusable(true);
            t.setClickable(true);
            t.setOnFocusChangeListener(new View.OnFocusChangeListener() {
                public void onFocusChange(View v, boolean f) {
                    v.setBackground(cartao(f ? 0x73FFFFFF : 0x2EFFFFFF));
                    v.animate().scaleX(f ? 1.12f : 1f).scaleY(f ? 1.12f : 1f).setDuration(140).start();
                }
            });
        }
        return t;
    }

    Drawable icone(String pkg) {
        try {
            return pm.getApplicationIcon(pkg);
        } catch (Exception e) {
            return null;
        }
    }

    Intent intentDe(String pkg) {
        Intent i = pm.getLeanbackLaunchIntentForPackage(pkg);
        if (i == null) i = pm.getLaunchIntentForPackage(pkg);
        if (i != null) i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return i;
    }

    void abrir(Intent i) {
        if (i == null) return;
        try {
            startActivity(i);
        } catch (Exception e) {
        }
    }

    void abrirFontes() {
        Intent i = new Intent(Intent.ACTION_MAIN);
        i.setComponent(new ComponentName(FONTES_PKG, FONTES_ATIV));
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        abrir(i);
    }

    Drawable iconeGrelha() {
        int s = p(64);
        Bitmap bm = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bm);
        Paint pt = new Paint(Paint.ANTI_ALIAS_FLAG);
        pt.setColor(0xFFFFFFFF);
        float cel = s / 3f, r = cel * 0.34f;
        for (int a = 0; a < 3; a++)
            for (int b = 0; b < 3; b++)
                c.drawRoundRect(new RectF(b * cel + cel * 0.5f - r, a * cel + cel * 0.5f - r, b * cel + cel * 0.5f + r, a * cel + cel * 0.5f + r), r * 0.4f, r * 0.4f, pt);
        return new BitmapDrawable(getResources(), bm);
    }

    void construir() {
        raiz = new FrameLayout(this);
        raiz.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{0xFF1B1E24, 0xFF0E0F12}));
        for (int k = 0; k < 2; k++) {
            ImageView v = new ImageView(this) {
                @Override
                public boolean hasOverlappingRendering() {
                    return false;
                }
            };
            v.setScaleType(ImageView.ScaleType.CENTER_CROP);
            v.setAlpha(0f);
            raiz.addView(v, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            imgs[k] = v;
        }
        gradiente(0x8C000000, 0x00000000, 230, Gravity.TOP);
        gradiente(0x00000000, 0xD9000000, 300, Gravity.BOTTOM);

        LinearLayout relogio = new LinearLayout(this);
        relogio.setOrientation(LinearLayout.VERTICAL);
        hora = texto(68, Color.WHITE, Typeface.create("sans-serif-light", Typeface.NORMAL));
        data = texto(21, 0xE6FFFFFF, Typeface.create("sans-serif", Typeface.NORMAL));
        data.setPadding(p(4), p(6), 0, 0);
        relogio.addView(hora);
        relogio.addView(data);
        FrameLayout.LayoutParams rl = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
        rl.leftMargin = p(56);
        rl.topMargin = p(36);
        raiz.addView(relogio, rl);
        blocoRelogio = relogio;

        barra = new LinearLayout(this);
        barra.setOrientation(LinearLayout.HORIZONTAL);
        barra.setPadding(p(48), p(20), p(48), p(20));
        barra.setClipChildren(false);
        barra.setClipToPadding(false);
        Drawable icFontes = icone("com.hisilicon.tvui");
        if (icFontes != null) {
            adicionar("Entradas", icFontes, new Runnable() {
                public void run() {
                    abrirFontes();
                }
            });
        }
        for (final String[] a : ATALHOS) {
            Drawable ic = icone(a[0]);
            final Intent in = intentDe(a[0]);
            if (ic == null || in == null) continue;
            adicionar(a[1], ic, new Runnable() {
                public void run() {
                    abrir(in);
                }
            });
        }
        adicionar("Todas as apps", iconeGrelha(), new Runnable() {
            public void run() {
                abrirGrelha();
            }
        });
        Drawable orig = icone(INICIO_ORIGINAL_PKG);
        if (orig != null) {
            adicionar("Início original", orig, new Runnable() {
                public void run() {
                    Intent i = new Intent(Intent.ACTION_MAIN);
                    i.setComponent(new ComponentName(INICIO_ORIGINAL_PKG, INICIO_ORIGINAL_ATIV));
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    abrir(i);
                }
            });
        }
        barraScroll = new HorizontalScrollView(this);
        barraScroll.setHorizontalScrollBarEnabled(false);
        barraScroll.setClipChildren(false);
        barraScroll.setClipToPadding(false);
        barraScroll.addView(barra);
        barraScroll.setVisibility(View.INVISIBLE);
        barraScroll.setAlpha(0f);
        FrameLayout.LayoutParams bl = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        bl.bottomMargin = p(24);
        raiz.addView(barraScroll, bl);

        grelha = new FrameLayout(this);
        grelha.setBackgroundColor(0xF5101114);
        grelha.setVisibility(View.GONE);
        TextView titulo = texto(26, Color.WHITE, Typeface.create("sans-serif-light", Typeface.NORMAL));
        titulo.setText("Todas as apps");
        FrameLayout.LayoutParams tl = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
        tl.leftMargin = p(56);
        tl.topMargin = p(34);
        grelha.addView(titulo, tl);
        gv = new GridView(this);
        gv.setNumColumns(6);
        gv.setVerticalSpacing(p(10));
        gv.setHorizontalSpacing(p(10));
        gv.setSelector(cartao(0x59FFFFFF));
        gv.setDrawSelectorOnTop(false);
        gv.setClipToPadding(false);
        gv.setPadding(p(56), p(10), p(56), p(30));
        gv.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        gv.setOnItemClickListener(new android.widget.AdapterView.OnItemClickListener() {
            public void onItemClick(android.widget.AdapterView<?> a, View v, int i, long id) {
                ResolveInfo ri = todas.get(i);
                Intent in = new Intent(Intent.ACTION_MAIN);
                in.setComponent(new ComponentName(ri.activityInfo.packageName, ri.activityInfo.name));
                in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                fecharGrelha();
                abrir(in);
            }
        });
        FrameLayout.LayoutParams gl = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        gl.topMargin = p(90);
        grelha.addView(gv, gl);
        raiz.addView(grelha, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(raiz);
    }

    void adicionar(String nome, Drawable ic, final Runnable acao) {
        View t = tile(nome, ic, true);
        final int idx = barra.getChildCount();
        t.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                acao.run();
            }
        });
        final View.OnFocusChangeListener base = t.getOnFocusChangeListener();
        t.setOnFocusChangeListener(new View.OnFocusChangeListener() {
            public void onFocusChange(View v, boolean f) {
                base.onFocusChange(v, f);
                if (f) ultimoFoco = idx;
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.rightMargin = p(10);
        barra.addView(t, lp);
    }

    void carregarTodas() {
        Intent a = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER);
        Intent b = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> l = new ArrayList<ResolveInfo>(pm.queryIntentActivities(a, 0));
        for (ResolveInfo r : pm.queryIntentActivities(b, 0)) {
            boolean ha = false;
            for (ResolveInfo x : l)
                if (x.activityInfo.packageName.equals(r.activityInfo.packageName)) ha = true;
            if (!ha) l.add(r);
        }
        List<ResolveInfo> fora = new ArrayList<ResolveInfo>();
        for (ResolveInfo r : l) if (r.activityInfo.packageName.equals(getPackageName())) fora.add(r);
        l.removeAll(fora);
        Collections.sort(l, new Comparator<ResolveInfo>() {
            public int compare(ResolveInfo x, ResolveInfo y) {
                return x.loadLabel(pm).toString().compareToIgnoreCase(y.loadLabel(pm).toString());
            }
        });
        todas = l;
    }

    void abrirGrelha() {
        if (todas == null) carregarTodas();
        gv.setAdapter(new BaseAdapter() {
            public int getCount() {
                return todas.size();
            }

            public Object getItem(int i) {
                return todas.get(i);
            }

            public long getItemId(int i) {
                return i;
            }

            public View getView(int i, View v, ViewGroup parent) {
                ResolveInfo r = todas.get(i);
                return tile(r.loadLabel(pm), r.loadIcon(pm), false);
            }
        });
        grelha.setVisibility(View.VISIBLE);
        blocoRelogio.setVisibility(View.INVISIBLE);
        grelhaVisivel = true;
        mostrarBarra(false);
        gv.requestFocus();
        gv.setSelection(0);
    }

    void fecharGrelha() {
        grelha.setVisibility(View.GONE);
        blocoRelogio.setVisibility(View.VISIBLE);
        grelhaVisivel = false;
        gv.setAdapter(null);
    }

    Runnable esconder = new Runnable() {
        public void run() {
            mostrarBarra(false);
        }
    };

    void agendarEsconder() {
        h.removeCallbacks(esconder);
        h.postDelayed(esconder, ESCONDER);
    }

    void mostrarBarra(boolean ver) {
        if (ver == barraVisivel) return;
        barraVisivel = ver;
        h.removeCallbacks(esconder);
        if (ver) {
            barraScroll.setVisibility(View.VISIBLE);
            barraScroll.setTranslationY(p(24));
            barraScroll.animate().alpha(1f).translationY(0).setDuration(220).setListener(null).start();
            View t = barra.getChildAt(Math.min(ultimoFoco, barra.getChildCount() - 1));
            if (t != null) t.requestFocus();
            agendarEsconder();
        } else {
            barraScroll.animate().alpha(0f).translationY(p(24)).setDuration(220)
                    .withEndAction(new Runnable() {
                        public void run() {
                            if (!barraVisivel) barraScroll.setVisibility(View.INVISIBLE);
                        }
                    }).start();
        }
    }

    boolean navegacao(int c) {
        return c == KeyEvent.KEYCODE_DPAD_UP || c == KeyEvent.KEYCODE_DPAD_DOWN || c == KeyEvent.KEYCODE_DPAD_LEFT
                || c == KeyEvent.KEYCODE_DPAD_RIGHT || c == KeyEvent.KEYCODE_DPAD_CENTER || c == KeyEvent.KEYCODE_ENTER
                || c == KeyEvent.KEYCODE_MENU;
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        int c = e.getKeyCode();
        boolean baixo = e.getAction() == KeyEvent.ACTION_DOWN;
        if (c == KeyEvent.KEYCODE_TV_INPUT) {
            if (baixo && e.getRepeatCount() == 0) {
                if (grelhaVisivel) fecharGrelha();
                abrirFontes();
            }
            return true;
        }
        if (grelhaVisivel) {
            if (c == KeyEvent.KEYCODE_BACK) {
                if (baixo) fecharGrelha();
                return true;
            }
            return super.dispatchKeyEvent(e);
        }
        if (c == KeyEvent.KEYCODE_BACK) {
            if (baixo && barraVisivel) mostrarBarra(false);
            return true;
        }
        if (navegacao(c)) {
            if (!barraVisivel) {
                if (baixo) mostrarBarra(true);
                return true;
            }
            if (baixo) agendarEsconder();
        }
        return super.dispatchKeyEvent(e);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (grelhaVisivel) fecharGrelha();
        mostrarBarra(false);
    }

    void carregarLista() {
        fotos.clear();
        File d = getExternalFilesDir("fotos");
        File[] fs = d == null ? null : d.listFiles();
        if (fs != null) {
            for (File f : fs) {
                String n = f.getName().toLowerCase();
                if (n.endsWith(".jpg") || n.endsWith(".jpeg") || n.endsWith(".png")) fotos.add(f);
            }
        }
        Collections.shuffle(fotos, new Random(System.currentTimeMillis()));
        pos = 0;
    }

    Bitmap ler(File f) {
        try {
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inPreferredConfig = Bitmap.Config.ARGB_8888;
            return BitmapFactory.decodeFile(f.getAbsolutePath(), o);
        } catch (Throwable t) {
            return null;
        }
    }

    void prepararProxima() {
        if (fotos.isEmpty() || aCarregar || pendente != null) return;
        aCarregar = true;
        final File f = fotos.get(pos % fotos.size());
        new Thread(new Runnable() {
            public void run() {
                Bitmap b = ler(f);
                pendente = b;
                aCarregar = false;
            }
        }).start();
    }

    void mostrar(Bitmap bm) {
        final int novo = 1 - frente, velho = frente;
        final ImageView vn = imgs[novo], vv = imgs[velho];
        final Bitmap antigo = bms[velho];
        bms[novo] = bm;
        vn.animate().cancel();
        vn.setImageBitmap(bm);
        vv.animate().cancel();
        if (novo == 1) {
            vn.setAlpha(0f);
            vn.animate().alpha(1f).setDuration(FUNDIR).setStartDelay(0).start();
            h.postDelayed(new Runnable() {
                public void run() {
                    vv.setAlpha(0f);
                    vv.setImageDrawable(null);
                    vv.animate().cancel();
                    if (antigo != null) antigo.recycle();
                    bms[velho] = null;
                }
            }, FUNDIR + 80);
        } else {
            vn.setAlpha(1f);
            vv.animate().alpha(0f).setDuration(FUNDIR).setStartDelay(0).withEndAction(new Runnable() {
                public void run() {
                    vv.setImageDrawable(null);
                    vv.animate().cancel();
                    if (antigo != null) antigo.recycle();
                    bms[velho] = null;
                }
            }).start();
        }
        frente = novo;
        pos++;
        prepararProxima();
    }

    Runnable passo = new Runnable() {
        public void run() {
            if (!ativo) return;
            Bitmap b = pendente;
            if (b != null) {
                pendente = null;
                mostrar(b);
            } else {
                prepararProxima();
            }
            h.postDelayed(this, pendente != null || b != null ? INTERVALO : 1500);
        }
    };

    Runnable relogio = new Runnable() {
        public void run() {
            if (!ativo) return;
            long agora = System.currentTimeMillis();
            hora.setText(fmtHora.format(new Date(agora)));
            String d = fmtData.format(new Date(agora));
            data.setText(d.substring(0, 1).toUpperCase(new Locale("pt", "PT")) + d.substring(1));
            h.postDelayed(this, 60000 - agora % 60000 + 60);
        }
    };

    @Override
    protected void onResume() {
        super.onResume();
        ativo = true;
        relogio.run();
        if (!fotos.isEmpty()) {
            if (bms[frente] == null) {
                Bitmap b = ler(fotos.get(pos % fotos.size()));
                if (b != null) {
                    pos++;
                    mostrar(b);
                }
            }
            h.removeCallbacks(passo);
            h.postDelayed(passo, INTERVALO);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        ativo = false;
        h.removeCallbacks(passo);
        h.removeCallbacks(relogio);
        h.removeCallbacks(esconder);
    }
}
