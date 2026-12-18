package casa.depuracao;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

public class Abrir extends Activity {
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView t = new TextView(this);
        t.setText("A Depuração sem fios liga-se sozinha a cada arranque do telemóvel.");
        t.setPadding(40, 80, 40, 40);
        setContentView(t);
    }
}
