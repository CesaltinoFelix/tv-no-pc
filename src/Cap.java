import android.graphics.Bitmap;
import android.os.IBinder;
import android.os.SystemClock;
import android.view.InputEvent;
import android.view.KeyEvent;
import android.view.MotionEvent;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;

public class Cap {
    static boolean verbose = true;
    static volatile Object token;
    static volatile int tiny = 0;
    static volatile int curQ = 75;
    static double writeEma = 0;
    static int calm = 0;
    static Constructor<?> builderCtor;
    static Method setSize, build, capture, asBitmap;

    static Class<?> loadDisplayControl() throws Exception {
        Class<?> f = Class.forName("com.android.internal.os.ClassLoaderFactory");
        Method create = f.getDeclaredMethod("createClassLoader", String.class, String.class, String.class,
                ClassLoader.class, int.class, boolean.class, String.class);
        ClassLoader cl = (ClassLoader) create.invoke(null, "/system/framework/services.jar", null, null,
                ClassLoader.getSystemClassLoader(), 0, true, null);
        Class<?> c = cl.loadClass("com.android.server.display.DisplayControl");
        Method load = Runtime.class.getDeclaredMethod("loadLibrary0", Class.class, String.class);
        load.setAccessible(true);
        load.invoke(Runtime.getRuntime(), c, "android_servers");
        return c;
    }

    static Class<?> dcClass;

    static void refreshToken() throws Exception {
        long[] ids = (long[]) dcClass.getMethod("getPhysicalDisplayIds").invoke(null);
        if (verbose) System.err.println("displays fisicos: " + ids.length + " primeiro=" + ids[0]);
        token = dcClass.getMethod("getPhysicalDisplayToken", long.class).invoke(null, ids[0]);
    }

    static void init() throws Exception {
        dcClass = loadDisplayControl();
        refreshToken();
        Class<?> cap = Class.forName("android.window.ScreenCapture");
        Class<?> bld = Class.forName("android.window.ScreenCapture$DisplayCaptureArgs$Builder");
        Class<?> args = Class.forName("android.window.ScreenCapture$DisplayCaptureArgs");
        builderCtor = bld.getConstructor(IBinder.class);
        setSize = bld.getMethod("setSize", int.class, int.class);
        build = bld.getMethod("build");
        capture = cap.getMethod("captureDisplay", args);
        Class<?> buf = Class.forName("android.window.ScreenCapture$ScreenshotHardwareBuffer");
        asBitmap = buf.getMethod("asBitmap");
    }

    static void log(String m) {
        try {
            FileOutputStream f = new FileOutputStream("/data/local/tmp/cap.log", true);
            f.write((m + "\n").getBytes());
            f.close();
        } catch (Throwable e) {
        }
    }

    static Object inputManager;
    static Method injectMethod;

    static void initInput() throws Exception {
        try {
            if (android.os.Looper.getMainLooper() == null) android.os.Looper.prepareMainLooper();
        } catch (Throwable e) {
            log("looper: " + e);
        }
        try {
            Class<?> c = Class.forName("android.hardware.input.InputManager");
            inputManager = c.getMethod("getInstance").invoke(null);
            injectMethod = c.getMethod("injectInputEvent", InputEvent.class, int.class);
            log("entrada: InputManager");
            return;
        } catch (Throwable e) {
            log("InputManager falhou: " + e + " / " + e.getCause());
        }
        Class<?> sm = Class.forName("android.os.ServiceManager");
        IBinder b = (IBinder) sm.getMethod("getService", String.class).invoke(null, "input");
        Class<?> stub = Class.forName("android.hardware.input.IInputManager$Stub");
        inputManager = stub.getMethod("asInterface", IBinder.class).invoke(null, b);
        injectMethod = inputManager.getClass().getMethod("injectInputEvent", InputEvent.class, int.class);
        log("entrada: IInputManager");
    }

    static void inject(InputEvent e) throws Exception {
        injectMethod.invoke(inputManager, e, 0);
    }

    static void key(int code) throws Exception {
        long now = SystemClock.uptimeMillis();
        inject(new KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0, 0, -1, 0, 0, 0x101));
        inject(new KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0, 0, -1, 0, 0, 0x101));
    }

    static void touch(int action, long down, float x, float y) throws Exception {
        MotionEvent m = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, x, y, 1.0f, 1.0f, 0, 1.0f, 1.0f, 0, 0);
        m.setSource(0x1002);
        inject(m);
        m.recycle();
    }

    static void tap(float x, float y) throws Exception {
        long down = SystemClock.uptimeMillis();
        touch(MotionEvent.ACTION_DOWN, down, x, y);
        touch(MotionEvent.ACTION_UP, down, x, y);
    }

    static void swipe(float x1, float y1, float x2, float y2, int ms) throws Exception {
        long down = SystemClock.uptimeMillis();
        touch(MotionEvent.ACTION_DOWN, down, x1, y1);
        int steps = Math.max(2, ms / 16);
        for (int i = 1; i <= steps; i++) {
            float f = (float) i / steps;
            touch(MotionEvent.ACTION_MOVE, down, x1 + (x2 - x1) * f, y1 + (y2 - y1) * f);
            Thread.sleep(ms / steps);
        }
        touch(MotionEvent.ACTION_UP, down, x2, y2);
    }

    static void handle(String line) throws Exception {
        String[] p = line.trim().split("\\s+");
        if (p.length == 0 || p[0].isEmpty()) return;
        if (p[0].equals("K")) {
            key(Integer.parseInt(p[1]));
        } else if (p[0].equals("KR")) {
            int n = Integer.parseInt(p[2]);
            for (int i = 0; i < n; i++) key(Integer.parseInt(p[1]));
        } else if (p[0].equals("T")) {
            tap(Float.parseFloat(p[1]), Float.parseFloat(p[2]));
        } else if (p[0].equals("W")) {
            swipe(Float.parseFloat(p[1]), Float.parseFloat(p[2]), Float.parseFloat(p[3]), Float.parseFloat(p[4]), Integer.parseInt(p[5]));
        } else if (p[0].equals("BL")) {
            FileOutputStream f = new FileOutputStream("/proc/msp/panel");
            f.write(("blenable " + (p[1].equals("0") ? "0" : "1") + "\n").getBytes());
            f.close();
        }
    }

    static void serve(final java.net.Socket sock) {
        Thread t = new Thread(new Runnable() {
            public void run() {
                try {
                    BufferedReader r = new BufferedReader(new InputStreamReader(sock.getInputStream()));
                    String line;
                    while ((line = r.readLine()) != null) {
                        try {
                            handle(line);
                        } catch (Throwable e) {
                            log("falhou: " + line + " -> " + e + " / " + e.getCause());
                        }
                    }
                } catch (Throwable e) {
                }
                try {
                    sock.close();
                } catch (Throwable e) {
                }
            }
        });
        t.setDaemon(true);
        t.start();
    }

    static void startCommandReader() {
        Thread t = new Thread(new Runnable() {
            public void run() {
                try {
                    initInput();
                    java.net.ServerSocket ss = null;
                    for (int i = 0; i < 20 && ss == null; i++) {
                        try {
                            ss = new java.net.ServerSocket();
                            ss.setReuseAddress(true);
                            ss.bind(new java.net.InetSocketAddress("127.0.0.1", 7777));
                        } catch (Throwable e) {
                            ss = null;
                            Thread.sleep(500);
                        }
                    }
                    if (ss == null) {
                        log("porta 7777 ocupada");
                        return;
                    }
                    log("comandos na porta 7777");
                    while (true) {
                        serve(ss.accept());
                    }
                } catch (Throwable e) {
                    log("leitor de comandos: " + e + " / " + e.getCause());
                }
            }
        });
        t.setDaemon(true);
        t.start();
    }

    static Bitmap grab(int w, int h) throws Exception {
        Object b = builderCtor.newInstance(token);
        if (w > 0) setSize.invoke(b, w, h);
        Object res = capture.invoke(null, build.invoke(b));
        if (res == null) return null;
        return (Bitmap) asBitmap.invoke(res);
    }

    static native int read(Object hb, java.nio.ByteBuffer dst);

    static volatile boolean fast = false;
    static Method getHb;
    static final java.util.concurrent.ArrayBlockingQueue<Bitmap> pool = new java.util.concurrent.ArrayBlockingQueue<Bitmap>(8);
    static final ThreadLocal<java.nio.ByteBuffer> bufs = new ThreadLocal<java.nio.ByteBuffer>();

    static void initFast() {
        try {
            System.load("/data/local/tmp/libfast.so");
            getHb = Class.forName("android.window.ScreenCapture$ScreenshotHardwareBuffer").getMethod("getHardwareBuffer");
            fast = true;
        } catch (Throwable e) {
            log("leitura directa indisponivel: " + e);
        }
    }

    static Bitmap grabFast(int w, int h) throws Exception {
        Object b = builderCtor.newInstance(token);
        if (w > 0) setSize.invoke(b, w, h);
        Object res = capture.invoke(null, build.invoke(b));
        if (res == null) return null;
        android.hardware.HardwareBuffer hb = (android.hardware.HardwareBuffer) getHb.invoke(res);
        int bw = hb.getWidth(), bh = hb.getHeight();
        java.nio.ByteBuffer buf = bufs.get();
        if (buf == null || buf.capacity() < bw * bh * 4) {
            buf = java.nio.ByteBuffer.allocateDirect(bw * bh * 4);
            bufs.set(buf);
        }
        int r = read(hb, buf);
        hb.close();
        if (r != 1) {
            fast = false;
            log("leitura directa recusada: " + r);
            return null;
        }
        Bitmap bmp = pool.poll();
        if (bmp == null || bmp.getWidth() != bw || bmp.getHeight() != bh) bmp = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888);
        buf.rewind();
        buf.limit(bw * bh * 4);
        bmp.copyPixelsFromBuffer(buf);
        buf.clear();
        return bmp;
    }

    static void release(Bitmap bmp) {
        if (bmp.isMutable()) {
            if (!pool.offer(bmp)) bmp.recycle();
        } else {
            bmp.recycle();
        }
    }

    static byte[] jpeg(Bitmap bmp, int q) {
        ByteArrayOutputStream bo = new ByteArrayOutputStream(64 * 1024);
        bmp.compress(Bitmap.CompressFormat.JPEG, q, bo);
        return bo.toByteArray();
    }

    public static void main(String[] a) throws Exception {
        String mode = a.length > 0 ? a[0] : "probe";
        int w = a.length > 1 ? Integer.parseInt(a[1]) : 640;
        int h = a.length > 2 ? Integer.parseInt(a[2]) : 360;
        int q = a.length > 3 ? Integer.parseInt(a[3]) : 70;
        if (mode.equals("list")) {
            String[] names = {"android.view.SurfaceControl", "android.view.DisplayControl", "android.window.ScreenCapture",
                    "android.window.ScreenCapture$DisplayCaptureArgs$Builder", "android.window.ScreenCapture$CaptureArgs$Builder",
                    "android.window.ScreenCapture$ScreenshotHardwareBuffer", "android.view.SurfaceControl$DisplayCaptureArgs",
                    "android.view.SurfaceControl$ScreenshotHardwareBuffer"};
            for (String n : names) {
                try {
                    Class<?> c = Class.forName(n);
                    System.err.println("## " + n);
                    for (Method m : c.getDeclaredMethods()) {
                        String nm = m.getName().toLowerCase();
                        if (nm.contains("display") || nm.contains("capture") || nm.contains("size") || nm.contains("bitmap") || nm.contains("screenshot") || nm.contains("build") || nm.contains("token"))
                            System.err.println("   " + m);
                    }
                } catch (Throwable t) {
                    System.err.println("## " + n + " -> " + t);
                }
            }
            return;
        }
        verbose = !mode.equals("stream");
        long t0 = System.nanoTime();
        init();
        if (verbose) System.err.println("init ms=" + (System.nanoTime() - t0) / 1000000);
        if (mode.equals("probe")) {
            for (int i = 0; i < 5; i++) {
                long t = System.nanoTime();
                Bitmap bmp = grab(w, h);
                long t1 = System.nanoTime();
                byte[] j = bmp == null ? null : jpeg(bmp, q);
                long t2 = System.nanoTime();
                System.err.println("captura " + i + ": grab ms=" + (t1 - t) / 1000000 + " jpeg ms=" + (t2 - t1) / 1000000
                        + " bytes=" + (j == null ? -1 : j.length) + " size=" + (bmp == null ? "null" : bmp.getWidth() + "x" + bmp.getHeight()));
                if (i == 4 && j != null) {
                    FileOutputStream f = new FileOutputStream("/data/local/tmp/cap.jpg");
                    f.write(j);
                    f.close();
                }
            }
            return;
        }
        initFast();
        startCommandReader();
        final int fps = a.length > 4 ? Integer.parseInt(a[4]) : 15;
        final int quality = q;
        curQ = q;
        final int fw = w, fh = h;
        final int capThreads = a.length > 5 ? Integer.parseInt(a[5]) : 2;
        final long slotNs = 1000000000L * capThreads / Math.max(1, fps);
        final long start = System.nanoTime();
        final OutputStream out = new BufferedOutputStream(new FileOutputStream(FileDescriptor.out), 1 << 16);
        final Object lock = new Object();
        final java.util.concurrent.atomic.AtomicInteger seqGen = new java.util.concurrent.atomic.AtomicInteger();
        final java.util.concurrent.ArrayBlockingQueue<Object[]> queue = new java.util.concurrent.ArrayBlockingQueue<Object[]>(3);
        for (int t = 0; t < 2; t++) {
            Thread th = new Thread(new Runnable() {
                public void run() {
                    try {
                        while (true) {
                            Object[] it = queue.take();
                            Bitmap bmp = (Bitmap) it[0];
                            byte[] j = jpeg(bmp, curQ);
                            release(bmp);
                            tiny = j.length < 6000 ? tiny + 1 : 0;
                            int seq = (Integer) it[1];
                            int ms = (Integer) it[2];
                            int n = j.length;
                            synchronized (lock) {
                                long tw = System.nanoTime();
                                out.write(new byte[]{(byte) (n >>> 24), (byte) (n >>> 16), (byte) (n >>> 8), (byte) n,
                                        (byte) (seq >>> 24), (byte) (seq >>> 16), (byte) (seq >>> 8), (byte) seq,
                                        (byte) (ms >>> 24), (byte) (ms >>> 16), (byte) (ms >>> 8), (byte) ms});
                                out.write(j);
                                out.flush();
                                long wms = (System.nanoTime() - tw) / 1000000;
                                writeEma = writeEma * 0.8 + wms * 0.2;
                                if (writeEma > 60 && curQ > 50) {
                                    curQ = Math.max(50, curQ - 5);
                                    writeEma = 30;
                                } else if (writeEma < 12 && curQ < quality && ++calm >= 20) {
                                    curQ++;
                                    calm = 0;
                                }
                            }
                        }
                    } catch (Throwable e) {
                        Runtime.getRuntime().halt(0);
                    }
                }
            });
            th.setDaemon(true);
            th.start();
        }
        for (int t = 0; t < capThreads; t++) {
            Thread th = new Thread(new Runnable() {
                public void run() {
                    while (true) {
                        long t0 = System.nanoTime();
                        try {
                            Bitmap bmp = fast ? grabFast(fw, fh) : grab(fw, fh);
                            if (bmp != null) {
                                int ms = (int) ((t0 - start) / 1000000);
                                Object[] item = new Object[]{bmp, seqGen.getAndIncrement(), ms};
                                while (!queue.offer(item)) {
                                    Object[] old = queue.poll();
                                    if (old != null) release((Bitmap) old[0]);
                                }
                            }
                            long sleep = (slotNs - (System.nanoTime() - t0)) / 1000000;
                            if (sleep > 0) Thread.sleep(sleep);
                        } catch (Throwable e) {
                            log("captura: " + e + " / " + e.getCause());
                            try {
                                Thread.sleep(300);
                            } catch (Throwable x) {
                            }
                        }
                    }
                }
            });
            th.setDaemon(true);
            th.start();
            Thread.sleep(50);
        }
        long lastRefresh = System.nanoTime();
        while (true) {
            Thread.sleep(1000);
            if (tiny > 15 && System.nanoTime() - lastRefresh > 3000000000L) {
                lastRefresh = System.nanoTime();
                try {
                    refreshToken();
                    log("ecra renovado");
                } catch (Throwable e) {
                    log("renovar ecra: " + e);
                }
            }
        }
    }
}
