import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

PADRAO = {"res": 1280, "jpeg": 75, "fps": 15, "ganho_pc": 300, "rec_min": 0, "rec_pasta": "", "inteiro": False,
          "ver_telemovel": False, "senha_movel": ""}
DIAS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
ACOES = (("apagar", "Apagar o ecrã"), ("acender", "Acender o ecrã"), ("repouso", "Repouso (desliga o Wi-Fi)"))
NOME_ACAO = dict(ACOES)
RESOLUCOES = {"1280 x 720": (1280, 720), "960 x 540": (960, 540)}


def juntar(tv):
    d = dict(PADRAO)
    d.update(tv.get("definicoes") or {})
    return d


def tamanho(cfg):
    return (1280, 720) if int(cfg["res"]) >= 1280 else (960, 540)


def ler_agenda(texto):
    fixas, temp = [], []
    for linha in texto.splitlines():
        p = linha.split()
        if len(p) != 3:
            continue
        if p[0] == "U" and p[1].isdigit():
            temp.append((int(p[1]), p[2]))
        elif re.fullmatch(r"\d\d:\d\d", p[0]) and re.fullmatch(r"[1-7]+", p[1]):
            fixas.append((p[0], p[1], p[2]))
    return fixas, temp


def escrever_agenda(fixas, temp):
    linhas = [f"{h} {d} {a}" for h, d, a in fixas] + [f"U {t} {a}" for t, a in temp]
    return "\n".join(linhas) + ("\n" if linhas else "")


def texto_dias(d):
    if d == "1234567":
        return "todos os dias"
    if d == "12345":
        return "dias de semana"
    if d == "67":
        return "fim de semana"
    return " ".join(DIAS[int(x) - 1] for x in sorted(d))


def estilo(root, cores):
    BG, PANEL, BTN, FG, DIM, ACC = cores
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure("TNotebook", background=PANEL, borderwidth=0, lightcolor=PANEL, darkcolor=PANEL, bordercolor=PANEL)
    s.configure("TNotebook.Tab", background=BTN, foreground=DIM, padding=(16, 8), borderwidth=0, lightcolor=BTN,
                darkcolor=BTN, bordercolor=PANEL)
    s.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", FG)])
    s.configure("TFrame", background=PANEL)
    s.configure("TCombobox", fieldbackground=BTN, background=BTN, foreground=FG, arrowcolor=FG, bordercolor=BTN,
                lightcolor=BTN, darkcolor=BTN, selectbackground=BTN, selectforeground=FG)
    s.map("TCombobox", fieldbackground=[("readonly", BTN)], foreground=[("readonly", FG)])
    s.configure("TSpinbox", fieldbackground=BTN, background=BTN, foreground=FG, arrowcolor=FG, bordercolor=BTN,
                lightcolor=BTN, darkcolor=BTN)
    root.option_add("*TCombobox*Listbox.background", BTN)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACC)


def janela(root, cores, titulo, tam, minimo):
    BG, PANEL, BTN, FG, DIM, ACC = cores
    w = tk.Toplevel(root)
    w.title(titulo)
    w.configure(bg=PANEL)
    w.geometry(tam)
    w.minsize(*minimo)
    w.transient(root)
    return w


def definicoes(root, ctx):
    tv = ctx["tv"]
    cfg = juntar(tv)
    cores = ctx["cores"]
    BG, PANEL, BTN, FG, DIM, ACC = cores
    mkbtn, mklabel, mkscale = ctx["mkbtn"], ctx["mklabel"], ctx["mkscale"]
    estilo(root, cores)
    win = janela(root, cores, "Definições", "680x560", (600, 480))
    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=14, pady=(14, 6))

    def aba(nome):
        f = tk.Frame(nb, bg=PANEL)
        nb.add(f, text=nome)
        return tk.Frame(f, bg=PANEL)

    def inserir(f):
        f.pack(fill="both", expand=True, padx=18, pady=16)

    def linha(pai, texto, dica=None):
        r = tk.Frame(pai, bg=PANEL)
        r.pack(fill="x", pady=7)
        mklabel(r, texto).pack(side="left")
        c = tk.Frame(r, bg=PANEL)
        c.pack(side="right")
        if dica:
            d = mklabel(pai, dica, dim=True)
            d.configure(wraplength=560, justify="left")
            d.pack(anchor="w", pady=(0, 4))
        return c

    def escala(pai, var, lo, hi, sufixo):
        val = mklabel(pai, "")
        val.configure(width=7, anchor="e")

        def mudou(v):
            var.set(int(float(v)))
            val.configure(text=f"{var.get()}{sufixo}")

        s = mkscale(pai, lo, hi, 190)
        s.configure(command=mudou)
        s.set(var.get())
        val.configure(text=f"{var.get()}{sufixo}")
        s.pack(side="left")
        val.pack(side="left", padx=(8, 0))
        return s

    img = aba("Imagem")
    v_res = tk.StringVar(value="1280 x 720" if int(cfg["res"]) >= 1280 else "960 x 540")
    c = linha(img, "Tamanho da imagem", "Maior é mais nítido e pede mais ao Wi-Fi da TV.")
    ttk.Combobox(c, textvariable=v_res, values=list(RESOLUCOES), state="readonly", width=12).pack()
    v_jpeg = tk.IntVar(value=int(cfg["jpeg"]))
    c = linha(img, "Qualidade", "A qualidade desce sozinha se o Wi-Fi não aguentar.")
    escala(c, v_jpeg, 50, 92, "")
    v_fps = tk.IntVar(value=int(cfg["fps"]))
    c = linha(img, "Imagens por segundo, no máximo", "A TV não passa de umas 10 a 15 imagens por segundo.")
    escala(c, v_fps, 5, 30, "")
    inserir(img)

    som = aba("Som")
    v_ganho = tk.IntVar(value=int(cfg["ganho_pc"]))
    c = linha(som, "Volume no PC ao abrir", "É o mesmo controlo do \"Som no PC\" da janela principal.")
    escala(c, v_ganho, 0, 400, "%")
    inserir(som)

    gr = aba("Gravação")
    v_min = tk.IntVar(value=int(cfg["rec_min"]))
    c = linha(gr, "Duração máxima (minutos)", "0 quer dizer sem limite. A gravação pára sozinha quando chega ao fim.")
    ttk.Spinbox(c, from_=0, to=600, textvariable=v_min, width=7).pack()
    v_pasta = tk.StringVar(value=cfg["rec_pasta"])
    c = linha(gr, "Pasta das gravações", "Se estiver vazio, usa a pasta \"gravacoes\" ao lado do programa.")
    e = tk.Entry(c, textvariable=v_pasta, width=30, bg=BTN, fg=FG, insertbackground=FG, relief="flat",
                 highlightthickness=0)
    e.pack(side="left", ipady=5, padx=(0, 6))

    def escolher():
        p = filedialog.askdirectory(parent=win)
        if p:
            v_pasta.set(p)

    mkbtn(c, "Escolher", escolher).pack(side="left")
    inserir(gr)

    ge = aba("Geral")
    v_inteiro = tk.BooleanVar(value=bool(cfg["inteiro"]))
    tk.Checkbutton(ge, text="Abrir sempre em ecrã inteiro", variable=v_inteiro, bg=PANEL, fg=FG, selectcolor=BTN,
                   activebackground=PANEL, activeforeground=FG, font=("Segoe UI", 10), bd=0,
                   highlightthickness=0).pack(anchor="w", pady=7)
    inserir(ge)

    tk.Frame(ge, bg=PANEL, height=18).pack()
    v_ver = tk.BooleanVar(value=bool(cfg["ver_telemovel"]))
    tk.Checkbutton(ge, text="Ver e mexer na TV a partir do telemóvel (na mesma Wi-Fi de casa)", variable=v_ver, bg=PANEL,
                   fg=FG, selectcolor=BTN, activebackground=PANEL, activeforeground=FG, font=("Segoe UI", 10), bd=0,
                   highlightthickness=0).pack(anchor="w", pady=7)
    d2 = mklabel(ge, "Precisa de uma senha, para quem mais estiver na mesma rede não conseguir abrir.", dim=True)
    d2.configure(wraplength=590, justify="left")
    d2.pack(anchor="w")
    f_senha = tk.Frame(ge, bg=PANEL)
    f_senha.pack(fill="x", pady=(8, 0))
    mklabel(f_senha, "Senha").pack(side="left")
    v_senha = tk.Entry(f_senha, bg=BTN, fg=FG, insertbackground=FG, relief="flat", show="•", width=20)
    v_senha.insert(0, cfg["senha_movel"])
    v_senha.pack(side="left", padx=(10, 0))

    ag = aba("Agenda da TV")
    d = mklabel(ag, "Acções a horas certas. Correm na própria TV, mesmo com esta janela fechada. "
                    "Durante o repouso a TV não corre nada, por isso \"Acender\" só funciona se o ecrã estiver apenas apagado.",
                dim=True)
    d.configure(wraplength=590, justify="left")
    d.pack(anchor="w", pady=(0, 8))
    lista = tk.Listbox(ag, bg=BTN, fg=FG, selectbackground=ACC, selectforeground=BG, relief="flat", bd=0,
                       highlightthickness=0, height=6, font=("Segoe UI", 10), activestyle="none")
    lista.pack(fill="x")
    est = {"fixas": [], "temp": [], "mapa": []}

    def pintar():
        lista.delete(0, "end")
        est["mapa"] = []
        for i, (h, dd, a) in enumerate(est["fixas"]):
            lista.insert("end", f"{h}   {texto_dias(dd)}   {NOME_ACAO.get(a, a)}")
            est["mapa"].append(("f", i))
        agora = time.time()
        for i, (t, a) in enumerate(est["temp"]):
            falta = max(0, int(t - agora))
            lista.insert("end", f"daqui a {falta // 60 + (1 if falta % 60 else 0)} min   {NOME_ACAO.get(a, a)}")
            est["mapa"].append(("t", i))

    def carregar():
        def work():
            try:
                txt = ctx["agenda_ler"]()
            except Exception:
                txt = ""
            est["fixas"], est["temp"] = ler_agenda(txt)
            win.after(0, pintar)
        threading.Thread(target=work, daemon=True).start()

    def gravar():
        txt = escrever_agenda(est["fixas"], est["temp"])
        threading.Thread(target=lambda: ctx["agenda_gravar"](txt), daemon=True).start()
        pintar()

    def remover():
        sel = lista.curselection()
        if not sel:
            return
        tipo, i = est["mapa"][sel[0]]
        del est["fixas" if tipo == "f" else "temp"][i]
        gravar()

    mkbtn(ag, "Tirar da lista", remover).pack(anchor="e", pady=(6, 10))

    novo = tk.Frame(ag, bg=PANEL)
    novo.pack(fill="x")
    mklabel(novo, "Às").pack(side="left")
    v_h = tk.StringVar(value="23")
    v_m = tk.StringVar(value="00")
    ttk.Spinbox(novo, from_=0, to=23, textvariable=v_h, width=3, format="%02.0f", wrap=True).pack(side="left", padx=(6, 2))
    mklabel(novo, ":").pack(side="left")
    ttk.Spinbox(novo, from_=0, to=59, textvariable=v_m, width=3, format="%02.0f", wrap=True).pack(side="left", padx=(2, 10))
    v_acao = tk.StringVar(value=ACOES[0][1])
    ttk.Combobox(novo, textvariable=v_acao, values=[n for _, n in ACOES], state="readonly", width=24).pack(side="left")
    dias = tk.Frame(ag, bg=PANEL)
    dias.pack(fill="x", pady=(8, 0))
    v_dias = [tk.BooleanVar(value=True) for _ in DIAS]
    for i, nome in enumerate(DIAS):
        tk.Checkbutton(dias, text=nome, variable=v_dias[i], bg=PANEL, fg=FG, selectcolor=BTN, activebackground=PANEL,
                       activeforeground=FG, font=("Segoe UI", 10), bd=0, highlightthickness=0).pack(side="left", padx=(0, 6))

    def codigo_acao(nome):
        for k, n in ACOES:
            if n == nome:
                return k
        return "apagar"

    def juntar_fixa():
        try:
            h = int(float(v_h.get()))
            m = int(float(v_m.get()))
        except ValueError:
            return
        ds = "".join(str(i + 1) for i, v in enumerate(v_dias) if v.get())
        if not ds or not (0 <= h < 24 and 0 <= m < 60):
            messagebox.showinfo("Agenda", "Escolhe pelo menos um dia e uma hora válida.", parent=win)
            return
        est["fixas"].append((f"{h:02d}:{m:02d}", ds, codigo_acao(v_acao.get())))
        gravar()

    mkbtn(dias, "Juntar", juntar_fixa).pack(side="right")

    tem = tk.Frame(ag, bg=PANEL)
    tem.pack(fill="x", pady=(14, 0))
    mklabel(tem, "Daqui a").pack(side="left")
    v_min_t = tk.StringVar(value="30")
    ttk.Spinbox(tem, from_=1, to=720, textvariable=v_min_t, width=5).pack(side="left", padx=(6, 6))
    mklabel(tem, "minutos").pack(side="left", padx=(0, 10))
    v_acao_t = tk.StringVar(value=ACOES[0][1])
    ttk.Combobox(tem, textvariable=v_acao_t, values=[n for _, n in ACOES], state="readonly", width=24).pack(side="left")

    def juntar_temp():
        try:
            m = int(float(v_min_t.get()))
        except ValueError:
            return
        if m < 1:
            return
        est["temp"].append((int(time.time()) + m * 60, codigo_acao(v_acao_t.get())))
        gravar()

    mkbtn(tem, "Agendar", juntar_temp).pack(side="right")
    inserir(ag)
    carregar()

    rodape = tk.Frame(win, bg=PANEL)
    rodape.pack(fill="x", padx=14, pady=(0, 14))

    def guardar():
        try:
            minutos = max(0, int(float(v_min.get())))
        except ValueError:
            minutos = 0
        novo_cfg = {"res": RESOLUCOES.get(v_res.get(), (1280, 720))[0], "jpeg": int(v_jpeg.get()), "fps": int(v_fps.get()),
                    "ganho_pc": int(v_ganho.get()), "rec_min": minutos, "rec_pasta": v_pasta.get().strip(),
                    "inteiro": bool(v_inteiro.get()), "ver_telemovel": bool(v_ver.get()),
                    "senha_movel": v_senha.get().strip()}
        ctx["guardar"](novo_cfg)
        win.destroy()

    mkbtn(rodape, "Guardar", guardar).pack(side="right")
    mkbtn(rodape, "Fechar", win.destroy).pack(side="right", padx=(0, 6))


def emparelhar(root, ctx):
    cores = ctx["cores"]
    BG, PANEL, BTN, FG, DIM, ACC = cores
    mkbtn, mklabel = ctx["mkbtn"], ctx["mklabel"]
    win = janela(root, cores, "Emparelhar telemóvel", "620x520", (560, 460))
    box = tk.Frame(win, bg=PANEL)
    box.pack(fill="both", expand=True, padx=18, pady=16)
    t = mklabel(box, "No telemóvel abre Opções de programador, Depuração sem fios e toca em \"Emparelhar com código\". "
                     "Deixa esse ecrã aberto: o telemóvel aparece aqui em baixo sozinho.", dim=True)
    t.configure(wraplength=560, justify="left")
    t.pack(anchor="w")
    mklabel(box, "Telemóveis à espera de emparelhar", size=11).pack(anchor="w", pady=(14, 6))
    lista = tk.Listbox(box, bg=BTN, fg=FG, selectbackground=ACC, selectforeground=BG, relief="flat", bd=0,
                       highlightthickness=0, height=4, font=("Segoe UI", 10), activestyle="none", exportselection=False)
    lista.pack(fill="x")
    mklabel(box, "Já emparelhados e ligados à rede", size=11).pack(anchor="w", pady=(14, 6))
    ja = tk.Listbox(box, bg=BTN, fg=DIM, relief="flat", bd=0, highlightthickness=0, height=3, font=("Segoe UI", 10),
                    activestyle="none", selectbackground=BTN, exportselection=False)
    ja.pack(fill="x")
    est = {"pares": [], "fim": False}

    def atualizar():
        if est["fim"]:
            return

        def work():
            try:
                itens = ctx["mdns"]()
            except Exception:
                itens = []
            if not est["fim"]:
                win.after(0, lambda: pintar(itens))
        threading.Thread(target=work, daemon=True).start()
        win.after(2500, atualizar)

    def pintar(itens):
        if est["fim"]:
            return
        sel = lista.curselection()
        escolhido = est["pares"][sel[0]] if sel and sel[0] < len(est["pares"]) else None
        est["pares"] = [(n, ip, p) for n, k, ip, p in itens if k.endswith("pairing._tcp")]
        lista.delete(0, "end")
        for n, ip, p in est["pares"]:
            lista.insert("end", f"{n}    {ip}:{p}")
        if escolhido in est["pares"]:
            lista.selection_set(est["pares"].index(escolhido))
        elif len(est["pares"]) == 1:
            lista.selection_set(0)
        ja.delete(0, "end")
        for n, k, ip, p in itens:
            if k.endswith("connect._tcp"):
                ja.insert("end", f"{n}    {ip}:{p}")

    linha = tk.Frame(box, bg=PANEL)
    linha.pack(fill="x", pady=(16, 0))
    mklabel(linha, "Código de 6 dígitos").pack(side="left")
    v_cod = tk.StringVar()
    tk.Entry(linha, textvariable=v_cod, width=10, bg=BTN, fg=FG, insertbackground=FG, relief="flat",
             highlightthickness=0, font=("Segoe UI", 12)).pack(side="left", padx=(10, 0), ipady=5)
    manual = tk.Frame(box, bg=PANEL)
    manual.pack(fill="x", pady=(12, 0))
    mklabel(manual, "Ou o endereço à mão", dim=True).pack(side="left")
    v_end = tk.StringVar()
    tk.Entry(manual, textvariable=v_end, width=22, bg=BTN, fg=FG, insertbackground=FG, relief="flat",
             highlightthickness=0).pack(side="left", padx=(10, 0), ipady=4)
    estado = mklabel(box, "", dim=True)
    estado.pack(anchor="w", pady=(10, 0))

    def fazer():
        cod = v_cod.get().strip()
        sel = lista.curselection()
        addr = v_end.get().strip()
        if not addr and sel:
            n, ip, p = est["pares"][sel[0]]
            addr = f"{ip}:{p}"
        if not addr:
            estado.configure(text="Escolhe um telemóvel da lista ou escreve o endereço.")
            return
        if not re.fullmatch(r"\d{6}", cod):
            estado.configure(text="O código tem 6 dígitos.")
            return
        estado.configure(text="a emparelhar...")

        def work():
            msg = ctx["parear"](addr, cod)
            ok = "Successfully" in msg
            win.after(0, lambda: terminou(ok, msg))
        threading.Thread(target=work, daemon=True).start()

    def terminou(ok, msg):
        if ok:
            estado.configure(text="Emparelhado. Já podes fechar e procurar na rede.")
            ctx["depois"]()
        else:
            estado.configure(text=msg.strip() or "Não respondeu. Confirma o código no ecrã do telemóvel.")

    def fechar():
        est["fim"] = True
        win.destroy()

    rodape = tk.Frame(win, bg=PANEL)
    rodape.pack(fill="x", padx=18, pady=(0, 16))
    mkbtn(rodape, "Emparelhar", fazer).pack(side="right")
    mkbtn(rodape, "Fechar", fechar).pack(side="right", padx=(0, 6))
    win.protocol("WM_DELETE_WINDOW", fechar)
    atualizar()
