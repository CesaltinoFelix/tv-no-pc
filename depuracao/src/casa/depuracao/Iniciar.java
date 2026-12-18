package casa.depuracao;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.provider.Settings;

public class Iniciar extends BroadcastReceiver {
    public void onReceive(Context context, Intent intent) {
        try {
            Settings.Global.putInt(context.getContentResolver(), "adb_wifi_enabled", 1);
        } catch (Exception e) {
        }
    }
}
