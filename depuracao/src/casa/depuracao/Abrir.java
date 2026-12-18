package casa.depuracao;

import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.TextView;

public class Abrir extends Activity {
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        final SharedPreferences prefs = getSharedPreferences("config", MODE_PRIVATE);

        LinearLayout raiz = new LinearLayout(this);
        raiz.setOrientation(LinearLayout.VERTICAL);
        raiz.setPadding(60, 100, 60, 60);

        TextView titulo = new TextView(this);
        titulo.setText("Depuração automática");
        titulo.setTextSize(22);
        raiz.addView(titulo);

        TextView texto = new TextView(this);
        texto.setText("Liga sozinha a Depuração sem fios sempre que o telemóvel reiniciar.");
        texto.setPadding(0, 20, 0, 40);
        raiz.addView(texto);

        CheckBox caixa = new CheckBox(this);
        caixa.setText("Ligar sozinha a cada arranque");
        caixa.setChecked(prefs.getBoolean("ligado", true));
        caixa.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton botao, boolean marcado) {
                prefs.edit().putBoolean("ligado", marcado).apply();
            }
        });
        raiz.addView(caixa);

        setContentView(raiz);
    }
}
