package casa.depuracao;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.provider.Settings;

public class Iniciar extends BroadcastReceiver {
    public void onReceive(Context context, Intent intent) {
        SharedPreferences prefs = context.getSharedPreferences("config", Context.MODE_PRIVATE);
        if (!prefs.getBoolean("ligado", true)) {
            return;
        }
        try {
            Settings.Global.putInt(context.getContentResolver(), "adb_wifi_enabled", 1);
        } catch (Exception e) {
        }
    }
}
