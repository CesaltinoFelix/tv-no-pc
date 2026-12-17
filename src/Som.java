import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import java.io.BufferedOutputStream;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;

public class Som {
    static volatile int gain = 12;

    static AudioDeviceInfo tuner() throws Exception {
        Method m = AudioManager.class.getDeclaredMethod("getDevicesStatic", int.class);
        m.setAccessible(true);
        AudioDeviceInfo[] devs = (AudioDeviceInfo[]) m.invoke(null, AudioManager.GET_DEVICES_INPUTS);
        for (AudioDeviceInfo d : devs) if (d.getType() == 17) return d;
        return null;
    }

    static void log(String m) {
        try {
            FileOutputStream f = new FileOutputStream("/data/local/tmp/som.log", true);
            f.write((m + "\n").getBytes());
            f.close();
        } catch (Throwable e) {
        }
    }

    static void proc(String cmd) {
        try {
            FileOutputStream f = new FileOutputStream("/proc/msp/sound0");
            f.write((cmd + "\n").getBytes());
            f.close();
        } catch (Throwable e) {
        }
    }

    static void unmute() {
        proc("cast 0 mute 0");
        proc("cast 0 precivolume " + gain);
    }

    public static void main(String[] a) throws Exception {
        gain = a.length > 0 ? Integer.parseInt(a[0]) : 12;
        final int decim = a.length > 1 ? Integer.parseInt(a[1]) : 2;
        AudioDeviceInfo dev = tuner();
        AudioFormat fmt = new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(48000).setChannelMask(AudioFormat.CHANNEL_IN_STEREO).build();
        Constructor<AudioRecord> c = AudioRecord.class.getDeclaredConstructor(AudioAttributes.class, AudioFormat.class, int.class, int.class);
        c.setAccessible(true);
        AudioAttributes.Builder ab = new AudioAttributes.Builder();
        AudioAttributes.Builder.class.getDeclaredMethod("setCapturePreset", int.class).invoke(ab, 0);
        final AudioRecord rec = c.newInstance(ab.build(), fmt, 48000 * 4, 0);
        if (dev != null) rec.setPreferredDevice(dev);
        rec.startRecording();
        log("inicio estado=" + rec.getState() + " gravacao=" + rec.getRecordingState() + " dev=" + (dev == null ? "nenhum" : dev.getType()));

        Thread keep = new Thread(new Runnable() {
            public void run() {
                try {
                    while (true) {
                        unmute();
                        Thread.sleep(1000);
                    }
                } catch (Throwable e) {
                }
            }
        });
        keep.setDaemon(true);
        keep.start();

        OutputStream out = new BufferedOutputStream(new FileOutputStream(FileDescriptor.out), 1 << 14);
        byte[] buf = new byte[3840];
        byte[] outbuf = new byte[buf.length];
        try {
            while (true) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0) {
                    log("read=" + n);
                    break;
                }
                if (decim <= 1) {
                    out.write(buf, 0, n);
                } else {
                    int m = 0;
                    for (int i = 0; i + 7 < n; i += 8) {
                        int l = ((short) ((buf[i] & 0xff) | (buf[i + 1] << 8)) + (short) ((buf[i + 4] & 0xff) | (buf[i + 5] << 8))) / 2;
                        int r = ((short) ((buf[i + 2] & 0xff) | (buf[i + 3] << 8)) + (short) ((buf[i + 6] & 0xff) | (buf[i + 7] << 8))) / 2;
                        outbuf[m++] = (byte) l;
                        outbuf[m++] = (byte) (l >> 8);
                        outbuf[m++] = (byte) r;
                        outbuf[m++] = (byte) (r >> 8);
                    }
                    out.write(outbuf, 0, m);
                }
                out.flush();
            }
        } catch (Throwable e) {
            log("erro: " + e);
        }
        Runtime.getRuntime().halt(0);
    }
}
