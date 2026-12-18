# TV no PC

Ver e controlar no PC o que a TV está a mostrar, incluindo a entrada HDMI (por exemplo um descodificador), com som.

Feito e testado com uma TV Android 14 genérica com chip Hisilicon Hi3751. Outras TVs com Android e depuração por rede também mostram a imagem, mas o som do HDMI depende deste chip.

## O que faz

- Mostra o ecrã da TV no PC, também no HDMI, onde o scrcpy fica preto. Cerca de 10 imagens por segundo em 1280x720 por Wi-Fi.
- Toca no PC o som que entra pelo HDMI da TV.
- Botões e teclado para volume, setas, OK, início, voltar, menu, entrada, canal e repouso. Clicar no vídeo toca nesse ponto da TV.
- Ecrã inteiro (F11 ou F). "Apagar ecrã" apaga só a luz da TV e mantém-na acordada.
- Grava o ecrã e o som num ficheiro (botão Gravar ou tecla R), em `gravacoes`. Se o `ffmpeg` estiver no PATH ou em `tools\ffmpeg\bin`, converte para MP4 no fim; senão fica em AVI, que o Windows já abre.
- Os controlos reorganizam-se sozinhos quando se redimensiona a janela e podem esconder-se (tecla C). A tecla E abre a lista de entradas da TV.
- Definições (botão Definições): tamanho, qualidade e imagens por segundo, ganho do som no PC, duração máxima e pasta das gravações, abrir em ecrã inteiro, e uma agenda que corre na própria TV (apagar o ecrã, acender, pôr em repouso a horas marcadas ou daqui a N minutos). Ficam guardadas por TV em `tvs.json`.
- Ver e mexer na TV a partir do telemóvel, pela mesma Wi-Fi de casa (sem instalar nada no telemóvel): liga-se em Definições → Geral com uma senha. O botão Código QR mostra um código para abrir direito, sem escrever IP nem senha; tem imagem, som e ecrã inteiro (com o telemóvel deitado).
- Não precisa de instalar Python, `adb` nem `scrcpy`: tudo o resto desta lista corre a partir de um só `.exe`.
- Procura a TV pelo endereço físico (MAC) se o IP mudar. Suporta várias TVs, uma janela por TV.
- Procura também telemóveis e tablets (cabo USB, depuração sem fios com emparelhamento, ou `adb tcpip 5555`). O botão Emparelhar telemóvel lista os telemóveis da rede que estão à espera do código, sem ser preciso saber o IP (também há o campo do endereço à mão). Esses abrem no `scrcpy`, que já faz o melhor trabalho em telemóveis.

## Como usar

**Quem só quer usar, sem instalar nada:** descarrega o `TV no PC.exe` (na secção "Releases" do GitHub, ou compilado com `empacotar.ps1`). Já traz o `adb` e o `scrcpy` lá dentro. Corre-o, aceita o pedido de depuração que aparece no ecrã da TV, e pronto.

**A trabalhar a partir do código (para alterar o programa):**

1. Na TV, liga a depuração USB e a depuração por rede (ADB na porta 5555).
2. No PC, instala o Python 3 com `pip install pillow numpy qrcode`. O `adb` e o `scrcpy` já vêm na pasta `ferramentas`, não é preciso instalar mais nada.
3. Corre `abrir-tv.bat`. Na primeira vez abre a lista e procura as TVs na rede. Aceita o pedido de depuração no ecrã da TV.

`lista-de-tvs.bat` abre a lista de TVs. As TVs ficam guardadas em `tvs.json`, ao lado do programa (ver `tvs.example.json`); no `.exe` empacotado ficam em `%APPDATA%\TV no PC`, para não se perderem quando o `.exe` for substituído por uma versão nova.

## Ecrã inicial para a TV

Na pasta `launcher` há uma app de ecrã inicial para TV: fotos em apresentação, relógio e atalhos (TV e HDMI, YouTube, Spotify e outros) que aparecem ao carregar numa tecla do comando.

1. `launcher\construir.ps1 -Instalar` compila e instala a app.
2. `python launcher\fotos.py "pasta das fotos" --serial 192.168.0.10:5555` prepara as fotos em 1280x720 e envia-as para a TV.
3. `adb shell cmd package set-home-activity casa.inicio.tv/.MainActivity` define-a como início. Para voltar ao original basta usar o atalho "Início original" ou repor o início de fábrica com o mesmo comando e o nome da app antiga.

## Compilar a parte que corre na TV

`compilar.ps1` gera `cap.jar` e `libfast.so`. Precisa do JDK, do Android SDK (build-tools e plataforma) e, para o `libfast.so`, do NDK. A janela envia os dois ficheiros para a TV sozinha quando mudam.

## Ligar sozinho a Depuração sem fios do telemóvel

A pasta `depuracao` tem uma app mínima: ao reiniciar o telemóvel, liga a Depuração sem fios sozinha (essa opção desliga-se sempre que o Android reinicia). `depuracao\construir.ps1 -Instalar -Serial <endereço>` compila, instala e autoriza a app numa só vez. Só precisa de ser feito uma vez por telemóvel; sobrevive a reinícios normais, só se perde numa reposição de fábrica.

## Empacotar num único .exe

`empacotar.ps1` usa o PyInstaller para gerar `dist\TV no PC.exe`: um só ficheiro, com o Python, o `adb` e o `scrcpy` lá dentro. Quem o recebe não precisa de instalar nada.

## Como funciona

- `src/Cap.java` corre na TV com `app_process`, tira o ecrã com `ScreenCapture.captureDisplay`, comprime em JPEG e envia por `adb exec-out`. Recebe os comandos por uma porta local da TV (7777, via `adb forward`).
- `src/fast.c` lê a imagem da memória gráfica diretamente (5 ms em vez de 94 ms).
- `src/Som.java` abre a entrada de áudio do sintonizador, desmuta o "cast" da Hisilicon e envia o som.
- `tvview.py` é a janela (tkinter) e `definicoes.py` as definições e o emparelhamento. `gravar.py` escreve as gravações.
- `agenda.sh` corre na TV, lê `/data/local/tmp/agenda.conf` a cada 15 segundos e faz as acções agendadas. No repouso a TV desliga o Wi-Fi e não corre nada, por isso a agenda não a volta a acordar.

O limite de cerca de 10 imagens por segundo vem da própria TV: cada captura do ecrã demora cerca de 105 ms no sistema dela, qualquer que seja o tamanho. Para mais imagens por segundo, só com uma placa de captura HDMI.
