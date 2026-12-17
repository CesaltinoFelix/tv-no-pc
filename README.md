# TV no PC

Ver e controlar no PC o que a TV está a mostrar, incluindo a entrada HDMI (por exemplo um descodificador), com som.

Feito e testado com uma TV Android 14 genérica com chip Hisilicon Hi3751. Outras TVs com Android e depuração por rede também mostram a imagem, mas o som do HDMI depende deste chip.

## O que faz

- Mostra o ecrã da TV no PC, também no HDMI, onde o scrcpy fica preto. Cerca de 10 imagens por segundo em 1280x720 por Wi-Fi.
- Toca no PC o som que entra pelo HDMI da TV.
- Botões e teclado para volume, setas, OK, início, voltar, menu, entrada, canal e repouso. Clicar no vídeo toca nesse ponto da TV.
- Ecrã inteiro (F11 ou F). "Apagar ecrã" apaga só a luz da TV e mantém-na acordada.
- Procura a TV pelo endereço físico (MAC) se o IP mudar. Suporta várias TVs, uma janela por TV.

## Como usar

1. Na TV, liga a depuração USB e a depuração por rede (ADB na porta 5555).
2. No PC, instala o Python 3 com `pip install pillow numpy` e o `adb` (as ferramentas de plataforma do Android, ou o scrcpy).
3. Corre `abrir-tv.bat`. Na primeira vez abre a lista e procura as TVs na rede. Aceita o pedido de depuração no ecrã da TV.

`lista-de-tvs.bat` abre a lista de TVs. As TVs ficam guardadas em `tvs.json` (ver `tvs.example.json`).

## Compilar a parte que corre na TV

`compilar.ps1` gera `cap.jar` e `libfast.so`. Precisa do JDK, do Android SDK (build-tools e plataforma) e, para o `libfast.so`, do NDK. A janela envia os dois ficheiros para a TV sozinha quando mudam.

## Como funciona

- `src/Cap.java` corre na TV com `app_process`, tira o ecrã com `ScreenCapture.captureDisplay`, comprime em JPEG e envia por `adb exec-out`. Recebe os comandos por uma porta local da TV (7777, via `adb forward`).
- `src/fast.c` lê a imagem da memória gráfica diretamente (5 ms em vez de 94 ms).
- `src/Som.java` abre a entrada de áudio do sintonizador, desmuta o "cast" da Hisilicon e envia o som.
- `tvview.py` é a janela (tkinter).

O limite de cerca de 10 imagens por segundo vem da própria TV: cada captura do ecrã demora cerca de 105 ms no sistema dela, qualquer que seja o tamanho. Para mais imagens por segundo, só com uma placa de captura HDMI.
