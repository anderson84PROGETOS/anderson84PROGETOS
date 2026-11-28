import os
import sys
import ctypes
import re
import subprocess
import threading
import webbrowser
import urllib.parse
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# --- GARANTIR COMPATIBILIDADE COM PYINSTALLER E RECURSOS (SEM AVISO NO VS CODE) ---
def obter_caminho_recurso(caminho_relativo):
    """Retorna o caminho correto do arquivo tanto em .py quanto empacotado em .exe"""
    caminho_base = getattr(sys, '_MEIPASS', os.path.abspath("."))
    return os.path.join(caminho_base, caminho_relativo)

# --- OCULTAR CONSOLE CMD ---
def ocultar_janela_cmd():
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd != 0:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass

# --- ELEVAÇÃO DE ADMINISTRADOR SEM LOOP ---
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False

def request_admin():
    if "--elevated" in sys.argv or getattr(sys, 'frozen', False):
        return
    if not is_admin():
        try:
            executable = sys.executable
            params = f'"{os.path.abspath(sys.argv[0])}" --elevated'
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
            if ret > 32:
                os._exit(0)
        except Exception:
            pass

# --- EXTRAÇÃO SEGURA DE IP (IPv4 / IPv6) ---
def extrair_ip_puro(endereco_completo):
    texto = str(endereco_completo).strip()
    if not texto or texto in ("*:*", "*.*", "0.0.0.0:0", "[::]:0", "*"):
        return None
    
    if texto.startswith("["):
        match = re.search(r"\[([^\]]+)\]", texto)
        if match:
            return match.group(1).split("%")[0]
            
    if ":" in texto:
        partes = texto.rsplit(":", 1)
        if partes[1].isdigit() or partes[1] == "*":
            return partes[0]
        if texto.count(":") > 1:
            return texto.split("%")[0]
            
    return texto.split("%")[0]

class NetstatMonitorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Monitor Avançado de Conexões de Rede (netstat -abno)")
        self.root.geometry("1150x700")
        self.root.state("zoomed") # Windows
        self.root.minsize(850, 480)

        # Aplicar ícone 1.ico na janela e barra de tarefas
        try:
            caminho_ico = obter_caminho_recurso("1.ico")
            if os.path.exists(caminho_ico):
                self.root.iconbitmap(caminho_ico)
        except Exception:
            pass

        self.dark_mode = True
        self.font_size = 10
        self.raw_data = []
        self.sort_column = "PID"
        self.sort_reverse = False

        self.definir_paletas()
        self.criar_estilos()
        self.construir_interface()
        self.aplicar_tema()

        self.executar_atualizacao()

    def definir_paletas(self):
        self.tema_dark = {
            "bg": "#121214",
            "fg": "#e1e1e6",
            "card_bg": "#202024",
            "entry_bg": "#121214",
            "entry_fg": "#ffffff",
            "btn_bg": "#29292e",
            "btn_fg": "#e1e1e6",
            "btn_active": "#323238",
            "accent": "#00875f",
            "tree_bg": "#121214",
            "tree_fg": "#e1e1e6",
            "tree_selected": "#00875f",
            "tree_head_bg": "#202024",
            "tree_head_fg": "#a8a8b3",
            "row_even": "#18181b",
            "row_odd": "#202024"
        }

        self.tema_light = {
            "bg": "#f0f2f5",
            "fg": "#1c1e21",
            "card_bg": "#ffffff",
            "entry_bg": "#f0f2f5",
            "entry_fg": "#1c1e21",
            "btn_bg": "#e4e6eb",
            "btn_fg": "#1c1e21",
            "btn_active": "#d8dadf",
            "accent": "#1877f2",
            "tree_bg": "#ffffff",
            "tree_fg": "#1c1e21",
            "tree_selected": "#1877f2",
            "tree_head_bg": "#e4e6eb",
            "tree_head_fg": "#4b4f56",
            "row_even": "#ffffff",
            "row_odd": "#f7f8fa"
        }

    def criar_estilos(self):
        self.style = ttk.Style()
        self.style.theme_use("clam")

    def aplicar_tema(self):
        t = self.tema_dark if self.dark_mode else self.tema_light
        f_normal = ("Segoe UI", self.font_size)
        f_bold = ("Segoe UI", self.font_size, "bold")
        f_small = ("Segoe UI", max(8, self.font_size - 1))

        self.root.configure(bg=t["bg"])
        self.frame_topo.configure(bg=t["card_bg"])
        self.frame_botoes.configure(bg=t["card_bg"])
        self.frame_tabela.configure(bg=t["bg"])
        self.frame_status.configure(bg=t["card_bg"])

        for lbl in (self.lbl_busca, self.lbl_status, self.lbl_total):
            lbl.configure(bg=t["card_bg"], fg=t["fg"], font=f_normal)

        self.lbl_status.configure(font=f_small)
        self.lbl_total.configure(font=f_bold)

        self.entry_busca.configure(
            bg=t["entry_bg"], fg=t["entry_fg"],
            insertbackground=t["fg"], font=f_normal,
            relief="flat", highlightthickness=1,
            highlightbackground=t["btn_bg"], highlightcolor=t["accent"]
        )

        botoes = [
            (self.btn_refresh, t["accent"], "#ffffff"),
            (self.btn_tema, t["btn_bg"], t["btn_fg"]),
            (self.btn_font_plus, t["btn_bg"], t["btn_fg"]),
            (self.btn_font_minus, t["btn_bg"], t["btn_fg"]),
            (self.btn_export, t["btn_bg"], t["btn_fg"])
        ]

        for btn, bg_c, fg_c in botoes:
            btn.configure(
                bg=bg_c, fg=fg_c, activebackground=t["btn_active"],
                activeforeground=fg_c, font=f_bold, relief="flat",
                bd=0, cursor="hand2", padx=10, pady=4
            )

        self.btn_tema.configure(text="☀️ Modo Claro" if self.dark_mode else "🌙 Modo Escuro")

        self.style.configure(
            "Custom.Treeview",
            background=t["tree_bg"],
            foreground=t["tree_fg"],
            fieldbackground=t["tree_bg"],
            rowheight=int(self.font_size * 2.4),
            font=f_normal,
            borderwidth=0
        )
        self.style.map("Custom.Treeview",
            background=[("selected", t["tree_selected"])],
            foreground=[("selected", "#ffffff")]
        )
        self.style.configure(
            "Custom.Treeview.Heading",
            background=t["tree_head_bg"],
            foreground=t["tree_head_fg"],
            font=f_bold,
            relief="flat",
            padding=5
        )
        self.style.map("Custom.Treeview.Heading",
            background=[("active", t["btn_bg"])],
            foreground=[("active", t["fg"])]
        )

        self.tree.tag_configure("evenrow", background=t["row_even"])
        self.tree.tag_configure("oddrow", background=t["row_odd"])

    def construir_interface(self):
        # Topo
        self.frame_topo = tk.Frame(self.root, padx=12, pady=10)
        self.frame_topo.pack(fill="x", side="top")

        self.lbl_busca = tk.Label(self.frame_topo, text="🔍 Filtrar:")
        self.lbl_busca.pack(side="left", padx=(0, 6))

        self.entry_busca = tk.Entry(self.frame_topo, width=28)
        self.entry_busca.pack(side="left", fill="y", padx=(0, 10))
        self.entry_busca.bind("<KeyRelease>", lambda e: self.filtrar_dados())

        self.frame_botoes = tk.Frame(self.frame_topo)
        self.frame_botoes.pack(side="right")

        self.btn_refresh = tk.Button(self.frame_botoes, text="🔄 Atualizar", command=self.executar_atualizacao)
        self.btn_refresh.pack(side="left", padx=4)

        self.btn_tema = tk.Button(self.frame_botoes, text="Modo", command=self.alternar_tema)
        self.btn_tema.pack(side="left", padx=4)

        self.btn_font_minus = tk.Button(self.frame_botoes, text="A-", width=3, command=lambda: self.alterar_fonte(-1))
        self.btn_font_minus.pack(side="left", padx=2)

        self.btn_font_plus = tk.Button(self.frame_botoes, text="A+", width=3, command=lambda: self.alterar_fonte(1))
        self.btn_font_plus.pack(side="left", padx=2)

        self.btn_export = tk.Button(self.frame_botoes, text="📄 Exportar HTML", command=self.exportar_html)
        self.btn_export.pack(side="left", padx=4)

        # Tabela
        self.frame_tabela = tk.Frame(self.root, padx=10, pady=0)
        self.frame_tabela.pack(fill="both", expand=True, pady=(0, 10))

        self.colunas = ("Protocolo", "Endereço Local", "Endereço Externo", "Estado", "PID", "Processo / Executável")
        self.tree = ttk.Treeview(self.frame_tabela, columns=self.colunas, show="headings", style="Custom.Treeview")

        for col in self.colunas:
            self.tree.heading(col, text=col, command=lambda c=col: self.ordenar_por_coluna(c))

        self.tree.column("Protocolo", width=90, anchor="center")
        self.tree.column("Endereço Local", width=220, anchor="w")
        self.tree.column("Endereço Externo", width=220, anchor="w")
        self.tree.column("Estado", width=130, anchor="center")
        self.tree.column("PID", width=90, anchor="center")
        self.tree.column("Processo / Executável", width=280, anchor="w")

        self.scrollbar_y = ttk.Scrollbar(self.frame_tabela, orient="vertical", command=self.tree.yview)
        self.scrollbar_x = ttk.Scrollbar(self.frame_tabela, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=self.scrollbar_y.set, xscrollcommand=self.scrollbar_x.set)

        self.scrollbar_y.pack(side="right", fill="y")
        self.scrollbar_x.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)

        # Menu de Contexto
        self.menu_contexto = tk.Menu(self.root, tearoff=0)
        self.menu_contexto.add_command(label="📋 Copiar Linha Completa", command=self.copiar_linha)
        self.menu_contexto.add_command(label="📋 Copiar Endereço Externo / IP", command=self.copiar_ip_externo)
        self.menu_contexto.add_command(label="📋 Copiar Endereço Local / IP", command=self.copiar_ip_local)
        self.menu_contexto.add_separator()
        self.menu_contexto.add_command(label="🌐 Abrir IP no Navegador (HTTP/HTTPS)", command=self.abrir_ip_navegador)
        self.menu_contexto.add_command(label="🛡️ Verificar no VirusTotal", command=self.abrir_virustotal)

        self.tree.bind("<Button-3>", self.exibir_menu_contexto)

        # Rodapé
        self.frame_status = tk.Frame(self.root, padx=12, pady=6)
        self.frame_status.pack(fill="x", side="bottom")

        self.lbl_status = tk.Label(self.frame_status, text="Iniciando...")
        self.lbl_status.pack(side="left")

        self.lbl_total = tk.Label(self.frame_status, text="Total: 0 conexões")
        self.lbl_total.pack(side="right")

    def alternar_tema(self):
        self.dark_mode = not self.dark_mode
        self.aplicar_tema()

    def alterar_fonte(self, delta):
        nova_fonte = self.font_size + delta
        if 8 <= nova_fonte <= 18:
            self.font_size = nova_fonte
            self.aplicar_tema()

    def executar_atualizacao(self):
        self.btn_refresh.configure(state="disabled", text="⏳ Coletando...")
        self.lbl_status.configure(text="Executando 'netstat -abno' em segundo plano...")
        thread = threading.Thread(target=self._tarefa_coleta_netstat, daemon=True)
        thread.start()

    def _tarefa_coleta_netstat(self):
        dados_coletados = []
        try:
            startupinfo = None
            creationflags = 0
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0
                creationflags = 0x08000000  # CREATE_NO_WINDOW

            proc = subprocess.Popen(
                ["netstat", "-abno"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=creationflags,
                text=True,
                encoding="cp850",
                errors="replace"
            )
            stdout, _ = proc.communicate()
            dados_coletados = self.parse_netstat_output(stdout)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Erro na Execução", f"Falha ao executar netstat:\n{e}"))

        self.root.after(0, lambda: self._finalizar_atualizacao(dados_coletados))

    def parse_netstat_output(self, output):
        linhas = output.splitlines()
        resultados = []
        item_atual = None

        for linha in linhas:
            linha_strip = linha.strip()
            if not linha_strip:
                continue

            if re.match(r"^(TCP|UDP)\s+", linha_strip, re.IGNORECASE):
                if item_atual:
                    resultados.append(item_atual)
                    item_atual = None

                partes = linha_strip.split()
                proto = partes[0].upper()

                if proto == "TCP" and len(partes) >= 5:
                    item_atual = {
                        "proto": proto,
                        "local": partes[1],
                        "remote": partes[2],
                        "state": partes[3],
                        "pid": partes[4],
                        "proc": "Desconhecido"
                    }
                elif proto == "UDP" and len(partes) >= 4:
                    item_atual = {
                        "proto": proto,
                        "local": partes[1],
                        "remote": partes[2],
                        "state": "N/A",
                        "pid": partes[3],
                        "proc": "Desconhecido"
                    }
            elif item_atual and (linha_strip.startswith("[") and linha_strip.endswith("]")):
                item_atual["proc"] = linha_strip.strip("[]")
                resultados.append(item_atual)
                item_atual = None
            elif item_atual and linha_strip.lower().endswith(".exe"):
                item_atual["proc"] = linha_strip
                resultados.append(item_atual)
                item_atual = None

        if item_atual:
            resultados.append(item_atual)

        return resultados

    def _finalizar_atualizacao(self, dados):
        self.raw_data = dados
        self.filtrar_dados()
        self.btn_refresh.configure(state="normal", text="🔄 Atualizar")
        self.lbl_status.configure(text="Pronto. Conexões atualizadas com sucesso.")

    def filtrar_dados(self):
        termo = self.entry_busca.get().lower().strip()
        for item in self.tree.get_children():
            self.tree.delete(item)

        dados_filtrados = []
        for d in self.raw_data:
            linha_texto = f"{d['proto']} {d['local']} {d['remote']} {d['state']} {d['pid']} {d['proc']}".lower()
            if not termo or termo in linha_texto:
                dados_filtrados.append(d)

        def chave_ordenacao(elem):
            val = elem.get(self.map_col_chave(self.sort_column), "")
            if self.sort_column == "PID":
                try:
                    return int(val)
                except ValueError:
                    return -1
            return str(val).lower()

        dados_filtrados.sort(key=chave_ordenacao, reverse=self.sort_reverse)

        for i, d in enumerate(dados_filtrados):
            tag = "evenrow" if i % 2 == 0 else "oddrow"
            self.tree.insert("", "end", values=(
                d["proto"], d["local"], d["remote"], d["state"], d["pid"], d["proc"]
            ), tags=(tag,))

        self.lbl_total.configure(text=f"Total: {len(dados_filtrados)} conexões")

    def map_col_chave(self, col):
        mapa = {
            "Protocolo": "proto",
            "Endereço Local": "local",
            "Endereço Externo": "remote",
            "Estado": "state",
            "PID": "pid",
            "Processo / Executável": "proc"
        }
        return mapa.get(col, "pid")

    def ordenar_por_coluna(self, col):
        if self.sort_column == col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = col
            self.sort_reverse = False

        for c in self.colunas:
            texto = c
            if c == self.sort_column:
                texto += " ▲" if not self.sort_reverse else " ▼"
            self.tree.heading(c, text=texto)

        self.filtrar_dados()

    def exibir_menu_contexto(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.menu_contexto.post(event.x_root, event.y_root)

    def obter_linha_selecionada(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return self.tree.item(sel[0], "values")

    def copiar_linha(self):
        valores = self.obter_linha_selecionada()
        if valores:
            texto = "\t".join(str(v) for v in valores)
            self.root.clipboard_clear()
            self.root.clipboard_append(texto)

    def copiar_ip_externo(self):
        valores = self.obter_linha_selecionada()
        if valores:
            ip = extrair_ip_puro(valores[2]) or valores[2]
            self.root.clipboard_clear()
            self.root.clipboard_append(ip)

    def copiar_ip_local(self):
        valores = self.obter_linha_selecionada()
        if valores:
            ip = extrair_ip_puro(valores[1]) or valores[1]
            self.root.clipboard_clear()
            self.root.clipboard_append(ip)

    def abrir_ip_navegador(self):
        valores = self.obter_linha_selecionada()
        if not valores:
            return
        ip = extrair_ip_puro(valores[2]) or extrair_ip_puro(valores[1])
        if ip and ip not in ("0.0.0.0", "127.0.0.1", "::", "::1"):
            url = f"http://[{ip}]" if ":" in ip else f"http://{ip}"
            webbrowser.open(url)
        else:
            messagebox.showinfo("Aviso", f"Endereço IP '{ip}' é local ou indefinido para abertura no navegador.")

    def abrir_virustotal(self):
        valores = self.obter_linha_selecionada()
        if not valores:
            return
        
        remoto = valores[2]
        local = valores[1]
        processo = valores[5]
        
        ip_remoto = extrair_ip_puro(remoto)
        ip_local = extrair_ip_puro(local)

        if ip_remoto and ip_remoto not in ("0.0.0.0", "127.0.0.1", "::", "::1"):
            url = f"https://www.virustotal.com/gui/ip-address/{ip_remoto}"
            webbrowser.open(url)
            return

        if ip_local and ip_local not in ("0.0.0.0", "127.0.0.1", "::", "::1"):
            url = f"https://www.virustotal.com/gui/ip-address/{ip_local}"
            webbrowser.open(url)
            return

        if processo and processo not in ("Desconhecido", "System", "Can not obtain ownership information"):
            termo = urllib.parse.quote(processo)
            url = f"https://www.virustotal.com/gui/search/{termo}"
            webbrowser.open(url)
            return

        messagebox.showinfo("VirusTotal", f"Conexão em escuta local ({local}).\nProcesso: {processo}\nNão há IP externo ou executável válido para varredura.")

    def exportar_html(self):
        if not self.raw_data:
            messagebox.showwarning("Exportação", "Não há dados para exportar.")
            return

        caminho = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("Arquivo HTML", "*.html")],
            title="Salvar Relatório de Conexões"
        )

        if not caminho:
            return

        linhas_html = []
        for d in self.raw_data:
            estado = d["state"]
            badge_class = "badge-other"
            if estado == "ESTABLISHED":
                badge_class = "badge-established"
            elif estado == "LISTENING":
                badge_class = "badge-listening"
            elif "WAIT" in estado or "CLOSING" in estado:
                badge_class = "badge-warning"

            linhas_html.append(f"""
            <tr>
                <td><strong>{d['proto']}</strong></td>
                <td>{d['local']}</td>
                <td>{d['remote']}</td>
                <td><span class="badge {badge_class}">{estado}</span></td>
                <td><span class="pid">{d['pid']}</span></td>
                <td class="proc">{d['proc']}</td>
            </tr>
            """)

        corpo_tabela = "\n".join(linhas_html)

        html_final = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Relatório de Conexões de Rede - Netstat</title>
    <style>
        :root {{
            --bg: #0d1117;
            --card-bg: #161b22;
            --border: #30363d;
            --text: #c9d1d9;
            --text-heading: #58a6ff;
            --accent: #238636;
            --row-even: #161b22;
            --row-odd: #0d1117;
            --hover: #1f242c;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }}
        body {{ background-color: var(--bg); color: var(--text); padding: 25px; }}
        .container {{ max-width: 1300px; margin: 0 auto; }}
        header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid var(--border); padding-bottom: 15px; }}
        h1 {{ color: var(--text-heading); font-size: 1.5rem; }}
        .search-box {{ padding: 10px 15px; width: 320px; background: var(--card-bg); border: 1px solid var(--border); border-radius: 6px; color: #fff; font-size: 0.95rem; outline: none; }}
        .search-box:focus {{ border-color: var(--text-heading); }}
        .table-responsive {{ overflow-x: auto; background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.5); }}
        table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 0.9rem; }}
        th {{ background: #21262d; color: #f0f6fc; padding: 12px 16px; font-weight: 600; border-bottom: 1px solid var(--border); }}
        td {{ padding: 10px 16px; border-bottom: 1px solid var(--border); }}
        tr:nth-child(even) {{ background: var(--row-even); }}
        tr:nth-child(odd) {{ background: var(--row-odd); }}
        tr:hover {{ background: var(--hover); }}
        .badge {{ padding: 3px 8px; border-radius: 12px; font-size: 0.75rem; font-weight: bold; text-transform: uppercase; }}
        .badge-established {{ background: #238636; color: #fff; }}
        .badge-listening {{ background: #1f6feb; color: #fff; }}
        .badge-warning {{ background: #d29922; color: #000; }}
        .badge-other {{ background: #6e7681; color: #fff; }}
        .pid {{ font-family: monospace; color: #ff7b72; font-weight: bold; }}
        .proc {{ color: #7ee787; font-weight: 500; }}
        footer {{ margin-top: 15px; text-align: right; font-size: 0.8rem; color: #8b949e; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>📡 Relatório de Conexões de Rede (netstat -abno)</h1>
            <input type="text" id="filtro" class="search-box" placeholder="🔍 Filtrar registros..." onkeyup="filtrarTabela()">
        </header>
        <div class="table-responsive">
            <table id="tabelaConexoes">
                <thead>
                    <tr>
                        <th>Protocolo</th>
                        <th>Endereço Local</th>
                        <th>Endereço Externo</th>
                        <th>Estado</th>
                        <th>PID</th>
                        <th>Processo / Executável</th>
                    </tr>
                </thead>
                <tbody>
                    {corpo_tabela}
                </tbody>
            </table>
        </div>
        <footer>Total de conexões exportadas: {len(self.raw_data)}</footer>
    </div>
    <script>
        function filtrarTabela() {{
            const input = document.getElementById("filtro").value.toLowerCase();
            const linhas = document.querySelectorAll("#tabelaConexoes tbody tr");
            linhas.forEach(linha => {{
                const texto = linha.innerText.toLowerCase();
                linha.style.display = texto.includes(input) ? "" : "none";
            }});
        }}
    </script>
</body>
</html>
"""
        try:
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(html_final)
            messagebox.showinfo("Exportação", "Relatório HTML gerado com sucesso!")
        except Exception as e:
            messagebox.showerror("Erro ao Exportar", f"Não foi possível salvar o arquivo:\n{e}")

def main():
    ocultar_janela_cmd()
    request_admin()

    root = tk.Tk()
    app = NetstatMonitorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
