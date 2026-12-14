#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Analisador PE - DARK + URLS + SUSPEITOS + EXPLOITS + CMD/POWERSHELL AVANCADO + HTML PRO
pip install pefile capstone
"""
import os
import re
import html
import hashlib
import datetime
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Any

APP_TITLE = "Analisador de Engenharia Reversa - PE [DARK + Exploits + CMD/PS]"
MAX_FILE_SIZE = 250 * 1024 * 1024
MAX_STRINGS = 50000
MAX_DISASM_BYTES = 16384
MAX_DISASM_INSTRUCTIONS = 3000
MAX_URLS = 10000

BG_MAIN = "#0f172a"
BG_FRAME = "#1e293b"
BG_TEXT = "#0b1220"
BG_HEADER = "#020617"
FG_TEXT = "#e2e8f0"
FG_MUTED = "#94a3b8"
ACCENT = "#38bdf8"
ACCENT_DARK = "#0ea5e9"
BTN_BG = "#1e293b"

pefile: Any = None
try:
    import pefile as _pefile
    pefile = _pefile
except ImportError:
    pass

Cs: Any = None
CS_ARCH_X86: Any = None
CS_MODE_32: Any = None
CS_MODE_64: Any = None
try:
    from capstone import Cs as _Cs
    from capstone import CS_ARCH_X86 as _CS_ARCH_X86
    from capstone import CS_MODE_32 as _CS_MODE_32
    from capstone import CS_MODE_64 as _CS_MODE_64
    Cs = _Cs
    CS_ARCH_X86 = _CS_ARCH_X86
    CS_MODE_32 = _CS_MODE_32
    CS_MODE_64 = _CS_MODE_64
except ImportError:
    pass


def human_size(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.2f} {unit}"
        value /= 1024


def extract_strings(data, minimum=5):
    found = []
    for match in re.finditer(rb"[\x20-\x7e]{" + str(minimum).encode() + rb",}", data):
        try:
            found.append((match.start(), match.group().decode("ascii", "replace"), "ASCII"))
        except Exception:
            pass
    pattern = rb"(?:[\x20-\x7e]\x00){" + str(minimum).encode() + rb",}"
    for match in re.finditer(pattern, data):
        try:
            text = match.group().decode("utf-16le", "replace")
            found.append((match.start(), text, "UTF-16LE"))
        except Exception:
            pass
    found.sort(key=lambda x: x[0])
    unique = []
    seen = set()
    for item in found:
        key = (item[0], item[1], item[2])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:MAX_STRINGS]


def extract_urls(data, strings_list=None):
    found = []
    try:
        pat_bytes = re.compile(rb'https?://[A-Za-z0-9\-\._~:/\?#\[\]@!\$&\'\(\)\*\+,;=%]+')
        for m in pat_bytes.finditer(data):
            try:
                url = m.group().decode('ascii', 'ignore').strip().rstrip('.,;:\'"!)]')
                if len(url) >= 10 and '.' in url[8:]:
                    found.append((m.start(), url))
            except Exception:
                continue
    except Exception:
        pass
    if strings_list:
        pat_str = re.compile(r'https?://[A-Za-z0-9\-\._~:/\?#\[\]@!\$&\'\(\)\*\+,;=%]+', re.IGNORECASE)
        for off, text, kind in strings_list:
            try:
                for m in pat_str.finditer(text):
                    url = m.group(0).strip().rstrip('.,;:\'"!)]')
                    if len(url) >= 10 and '.' in url:
                        found.append((off + m.start(), url))
            except Exception:
                continue
    best = {}
    for off, url in found:
        url = url.strip()
        if url not in best or off < best[url]:
            best[url] = off
    unique = sorted([(off, url) for url, off in best.items()])
    return unique[:MAX_URLS]


SUSPICIOUS_IMPORTS = {
    "WriteProcessMemory": ("ALTA", "Injeção de código em outro processo"),
    "CreateRemoteThread": ("ALTA", "Thread em processo remoto (injeção clássica)"),
    "CreateRemoteThreadEx": ("ALTA", "Thread remota (variante)"),
    "VirtualAllocEx": ("ALTA", "Aloca memória em outro processo"),
    "NtUnmapViewOfSection": ("ALTA", "Process Hollowing"),
    "SetWindowsHookEx": ("ALTA", "Hook global - captura de teclado/janelas"),
    "GetAsyncKeyState": ("ALTA", "Possível keylogger ativo"),
    "URLDownloadToFile": ("ALTA", "Download de arquivo pela rede (Dropper)"),
    "URLDownloadToCacheFile": ("ALTA", "Download para cache (Dropper)"),
    "CreateService": ("ALTA", "Criação de serviço do Windows (Persistência)"),
    "CreateProcess": ("MEDIA", "Criação de novo processo (usado p/ chamar cmd/powershell)"),
    "WinExec": ("MEDIA", "Execução direta de comando"),
    "ShellExecute": ("MEDIA", "Execução de arquivos ou comandos shell"),
    "ShellExecuteEx": ("MEDIA", "Execução de arquivos shell (variante Ex)"),
    "system": ("MEDIA", "Chamada system() para executar comando do SO"),
    "StartService": ("MEDIA", "Inicialização de serviço"),
    "GetKeyboardState": ("MEDIA", "Possível captura de estado de teclas"),
    "InternetOpen": ("MEDIA", "Comunicação e abertura de sessão HTTP"),
    "InternetConnect": ("MEDIA", "Conexão com servidor remoto"),
    "HttpSendRequest": ("MEDIA", "Envio de requisição/dados HTTP"),
    "RegSetValue": ("MEDIA", "Modificação de chaves do registro"),
    "IsDebuggerPresent": ("MEDIA", "Checagem de depurador (Anti-Debug)"),
    "CheckRemoteDebuggerPresent": ("MEDIA", "Checagem remota de depurador"),
    "VirtualProtect": ("MEDIA", "Alteração de proteção de memória (Desempacotamento/ROP)"),
    "CryptEncrypt": ("MEDIA", "Rotina de criptografia (Possível Ransomware)"),
    "CryptDecrypt": ("MEDIA", "Rotina de descriptografia"),
    "AdjustTokenPrivileges": ("MEDIA", "Elevação de privilégios de processo"),
    "CreateToolhelp32Snapshot": ("MEDIA", "Listagem e enumeração de processos"),
    "Process32First": ("MEDIA", "Iteração em lista de processos"),
    "RegCreateKey": ("BAIXA", "Criação de chave de registro"),
    "OpenProcess": ("BAIXA", "Abertura de handle para outro processo"),
    "TerminateProcess": ("BAIXA", "Finalização forçada de processos"),
    "LoadLibrary": ("BAIXA", "Carregamento dinâmico de bibliotecas DLL"),
    "GetProcAddress": ("BAIXA", "Resolução dinâmica de APIs (Ofuscação)"),
    "VirtualAlloc": ("BAIXA", "Alocação de memória executável local"),
    "WSAStartup": ("BAIXA", "Inicialização da pilha de rede Winsock"),
    "connect": ("BAIXA", "Abertura de conexão socket de rede"),
    "socket": ("BAIXA", "Criação de socket de rede"),
}

SUSPICIOUS_URL_WORDS = {
    "pastebin": ("ALTA", "Pastebin - Hospedagem comum de payloads"),
    "discord.com/api/webhooks": ("ALTA", "Webhook Discord - Canal de exfiltração"),
    "telegram": ("MEDIA", "Telegram API - C2 frequente"),
    "bit.ly": ("MEDIA", "Encurtador de link - Ocultação de destino"),
    "tinyurl": ("MEDIA", "Encurtador de link"),
    "ngrok": ("ALTA", "Ngrok - Túnel reverso exposto"),
    "onion": ("ALTA", "Domínio na rede anônima Tor"),
    "raw.githubusercontent": ("MEDIA", "Download de scripts em raw do GitHub"),
    "transfer.sh": ("MEDIA", "Hospedagem temporária anônima"),
    "anonfiles": ("MEDIA", "Hospedagem anônima"),
    "checkip": ("BAIXA", "Serviço de checagem de IP público"),
    "ip-api": ("BAIXA", "Consulta de geolocalização de IP"),
}

SUSPICIOUS_STR_PATTERNS = [
    ("powershell -enc", "ALTA", "PowerShell com comando codificado em Base64"),
    ("powershell", "ALTA", "Invocação de PowerShell embutido"),
    ("frombase64string", "ALTA", "Decodificação de Base64 em memória"),
    ("schtasks", "ALTA", "Criação de tarefas agendadas (Persistência)"),
    ("mimikatz", "ALTA", "Artefato relacionado a roubo de credenciais"),
    ("cmd.exe /c", "MEDIA", "Execução silenciosa via prompt CMD"),
    ("cmd /c", "MEDIA", "Invocação de interpretador de comando"),
    ("wscript", "MEDIA", "Execução de scripts VBScript/JScript"),
    ("cscript", "MEDIA", "Execução de scripts em console"),
    ("\\run\\", "MEDIA", "Referência à chave Run de inicialização"),
    ("currentversion\\run", "ALTA", "Persistência direta no registro de inicialização"),
    ("isdebuggerpresent", "MEDIA", "String indicativa de rotina anti-debug"),
    ("virtualbox", "MEDIA", "Detecção de máquina virtual VirtualBox"),
    ("vmware", "MEDIA", "Detecção de máquina virtual VMware"),
    ("sandbox", "MEDIA", "Tentativa de evasão de sandbox"),
    ("wireshark", "BAIXA", "Detecção de analisador de pacotes Wireshark"),
    ("ransom", "ALTA", "Menção explícita a termos de Ransomware"),
    ("decrypt your", "ALTA", "Mensagem de resgate típica de Ransomware"),
    ("bitcoin", "MEDIA", "Endereço ou menção a carteira Bitcoin"),
    ("keylog", "ALTA", "Artefato de rotina de Keylogger"),
    ("password", "BAIXA", "Manipulação explícita de campos de senha"),
    ("credential", "MEDIA", "Alvo de credenciais do sistema"),
    ("svchost", "BAIXA", "Tentativa de se passar por processo de sistema"),
]

# NOVO: Padrões avançados CMD / PowerShell
CMD_PS_ADVANCED = [
    ("-executionpolicy bypass", "ALTA", "PowerShell ignorando política de execução"),
    ("-ep bypass", "ALTA", "PowerShell ignorando política (versão curta)"),
    ("-windowstyle hidden", "ALTA", "PowerShell com janela invisível"),
    ("-w hidden", "ALTA", "PowerShell com janela invisível (curta)"),
    ("-windowstyle minimized", "MEDIA", "PowerShell minimizado para ocultar"),
    ("-noprofile", "MEDIA", "PowerShell sem carregar perfil (-nop)"),
    ("-noninteractive", "MEDIA", "PowerShell não-interativo (-noni)"),
    ("-encodedcommand", "ALTA", "PowerShell com comando codificado (-enc)"),
    ("downloadstring", "ALTA", "WebClient.DownloadString (Downloader PowerShell)"),
    ("downloadfile", "ALTA", "WebClient.DownloadFile (Download de payload)"),
    ("invoke-expression", "ALTA", "Invoke-Expression explícito"),
    ("iex(", "ALTA", "Invoke-Expression abreviado IEX( (execução em memória)"),
    ("start-bitstransfer", "MEDIA", "Transferência via BITS (técnica Living-off-the-Land)"),
    ("powershell.exe -c", "ALTA", "Chamada direta powershell.exe -c"),
    ("powershell.exe /c", "ALTA", "Chamada direta powershell.exe /c"),
    ("cmd.exe /c start", "MEDIA", "CMD disparando processo em segundo plano"),
    ("cmd /c start", "MEDIA", "CMD disparando processo em segundo plano"),
    ("cmd.exe /q", "MEDIA", "CMD em modo silencioso /q"),
    ("cmd.exe /k", "MEDIA", "CMD mantido aberto após comando /k"),
    ("cmd.exe /r", "MEDIA", "CMD com execução e encerramento /r"),
    ("%comspec%", "MEDIA", "Uso de variável %COMSPEC% para localizar cmd.exe (evasão)"),
    ("echo off >", "MEDIA", "Criação de .bat inline via echo"),
]

COMMON_SECTIONS = [".text", ".data", ".rdata", ".idata", ".edata", ".pdata", ".rsrc", ".reloc", ".tls", ".debug", ".bss", ".crt"]


def calc_level(score):
    if score >= 30:
        return "CRITICO"
    elif score >= 15:
        return "ALTO"
    elif score >= 5:
        return "MEDIO"
    elif score > 0:
        return "BAIXO"
    else:
        return "LIMPO"


def detect_exploits(data, r):
    findings = []
    def add_exp(level, vuln_class, detail):
        if len(findings) < 500:
            findings.append({"level": level, "class": vuln_class, "detail": detail})

    strings = r.get("strings", [])
    cve_pattern = re.compile(r'\bCVE-\d{4}-\d{4,7}\b', re.IGNORECASE)
    seen_cves = set()
    for off, val, kind in strings:
        for match in cve_pattern.finditer(val):
            cve = match.group(0).upper()
            if cve not in seen_cves:
                seen_cves.add(cve)
                add_exp("CRITICA", "Referencia de Vulnerabilidade", f"Vulnerabilidade conhecida: {cve} no offset 0x{off:08X}")

    exploit_terms = {
        "meterpreter": ("ALTA", "Framework Exploit", "Payload Meterpreter (Metasploit)"),
        "shellcode": ("MEDIA", "Heuristica de Payload", "Menção literal a shellcode"),
        "msfpayload": ("ALTA", "Framework Exploit", "Gerador MSF/Metasploit"),
        "cobaltstrike": ("ALTA", "C2/Exploit Framework", "Artefato Cobalt Strike"),
        "beacon.dll": ("ALTA", "C2/Payload", "Cobalt Strike Beacon DLL"),
        "bypassuac": ("ALTA", "Bypass de Seguranca", "Rotina para elevação UAC"),
        "heapspray": ("MEDIA", "Tecnica de Exploracao", "Indicativo de Heap Spraying"),
        "ropchain": ("ALTA", "Tecnica Evasao DEP", "Menção a cadeia ROP"),
        "privilege::debug": ("ALTA", "Pos-Exploracao", "Comando Mimikatz SeDebugPrivilege"),
        "sekurlsa": ("ALTA", "Roubo Credenciais", "Módulo Mimikatz LSASS"),
        "reflective_loader": ("ALTA", "Injecao de Codigo", "Loader reflexivo DLL em memória"),
        "eternalblue": ("CRITICA", "Exploit SMB", "Referência ao exploit EternalBlue (MS17-010)"),
    }
    for off, val, kind in strings:
        lv = val.lower()
        for term, (lvl, cat, desc) in exploit_terms.items():
            if term in lv:
                add_exp(lvl, cat, f"Offset 0x{off:08X}: '{val[:90]}' -> {desc}")

    nop_sled = b"\x90" * 64
    nop_matches = 0
    try:
        for match in re.finditer(re.escape(nop_sled), data):
            if nop_matches < 3:
                add_exp("MEDIA", "NOP Sled / Buffer", f"Sequencia NOP sled (>=64 bytes 0x90) no offset 0x{match.start():08X}")
            nop_matches += 1
    except Exception:
        pass

    if b"\xd9\xeb\x9b\xd9\x74\x24" in data or b"\xd9\xee\xd9\x74\x24" in data:
        add_exp("ALTA", "Shellcode FPU Get-PC", "Assinatura FPU Save (shikata_ga_nai / get_pc)")

    if b"w00tw00t" in data or b"T00WT00W" in data:
        add_exp("ALTA", "Egg Hunter Payload", "Tag classica de Egg Hunter w00tw00t")

    disasm = r.get("disassembly", [])
    peb_found = 0
    stack_pivot = 0
    for ins in disasm:
        ins_lower = ins.lower()
        if "fs:[0x30]" in ins_lower or "gs:[0x60]" in ins_lower or "fs:[30h]" in ins_lower or "gs:[60h]" in ins_lower:
            if peb_found < 3:
                add_exp("ALTA", "PIC / Resolucao Dinamica", f"Acesso direto ao PEB: {ins} (shellcode p/ achar kernel32)")
            peb_found += 1
        if "xchg esp" in ins_lower or "xchg rsp" in ins_lower:
            if stack_pivot < 2:
                add_exp("ALTA", "Stack Pivot (ROP)", f"Possivel Stack Pivot ROP: {ins}")
            stack_pivot += 1

    for s in r.get("sections", []):
        flags = s.get("flags", "")
        if "EXECUTE" in flags and "WRITE" in flags:
            add_exp("ALTA", "Secao RWX Auto-Modificavel", f"Secao {s.get('name')} RWX usada p/ shellcode direto.")
    return findings


def detect_suspicious(r):
    findings = []
    def add(level, cat, detail):
        if len(findings) < 1000:
            findings.append({"level": level, "category": cat, "detail": detail})

    imports = r.get("imports", [])
    urls = r.get("urls", [])
    strings = r.get("strings", [])
    sections = r.get("sections", [])

    for s in sections:
        name = s.get("name", "")
        flags = s.get("flags", "")
        ent = s.get("entropy", 0)
        if "EXECUTE" in flags and "WRITE" in flags:
            add("ALTA", "Seção RWX", f"A seção {name} é EXECUTAVEL e GRAVAVEL (RWX) - Packer/Injetor. Entropia: {ent}")
        if ent and ent > 7.2:
            add("MEDIA", "Entropia Elevada", f"Seção {name} entropia {ent:.2f} (compactado/criptografado)")
        if name.lower() not in COMMON_SECTIONS and ent and ent > 6.5:
            add("MEDIA", "Seção Anomala", f"Seção incomum '{name}' entropia {ent:.2f}")

    try:
        ep_str = r.get("entry_point", "")
        if "0x" in ep_str:
            ep = int(ep_str.split("0x")[1], 16)
            for s in sections:
                try:
                    rva = int(s["virtual_address"], 16)
                    vsize = int(s["virtual_size"])
                    if rva <= ep < (rva + max(vsize, 1)):
                        if "EXECUTE" not in s["flags"]:
                            add("MEDIA", "EntryPoint Suspeito", f"EntryPoint 0x{ep:X} na seção '{s['name']}' sem EXECUCAO.")
                        break
                except Exception:
                    continue
    except Exception:
        pass

    matched = {}
    examples = {}
    for imp_full in imports:
        low = imp_full.lower()
        for name, (lvl, reason) in SUSPICIOUS_IMPORTS.items():
            if name.lower() in low:
                matched[name] = matched.get(name, 0) + 1
                if name not in examples:
                    examples[name] = imp_full
    for name, cnt in matched.items():
        lvl, reason = SUSPICIOUS_IMPORTS[name]
        add(lvl, "Import Suspeito", f"{name} ({cnt}x) - {reason} | Ref: {examples[name]}")

    low_all = " ".join(imports).lower()
    def has(x): return x.lower() in low_all
    if has("URLDownloadToFile") and (has("WinExec") or has("ShellExecute") or has("CreateProcess")):
        add("ALTA", "Cadeia Dropper", "Baixa arquivo da web e executa processo (Dropper/Loader).")
    if has("WriteProcessMemory") and has("CreateRemoteThread"):
        add("ALTA", "Cadeia Injecao", "WriteProcessMemory + CreateRemoteThread (injecao).")
    if has("IsDebuggerPresent") and has("CheckRemoteDebuggerPresent"):
        add("MEDIA", "Anti-Debug Duplo", "Multiplas rotinas anti-debug.")
    if has("RegSetValue") and has("RegCreateKey"):
        add("MEDIA", "Persistencia", "Cria/manipula Registro Windows.")

    for off, url in urls[:500]:
        lu = url.lower()
        for word, (lvl, reason) in SUSPICIOUS_URL_WORDS.items():
            if word in lu:
                add(lvl, "URL Suspeita", f"Offset 0x{off:08X}: {url} -> {reason}")
                break
        if re.search(r"https?://\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", lu):
            add("MEDIA", "URL com IP Direto", f"Offset 0x{off:08X}: {url} (IP sem DNS)")
        if len(url) > 150:
            add("BAIXA", "URL Extensa", f"Offset 0x{off:08X}: {url[:120]}... ({len(url)} chars)")

    count_per_pat = {}
    for off, val, kind in strings:
        lv = val.lower()
        if len(lv) < 4:
            continue
        for pat, lvl, reason in SUSPICIOUS_STR_PATTERNS:
            if pat in lv:
                c = count_per_pat.get(pat, 0)
                if c < 3:
                    short = val.strip()[:160]
                    add(lvl, "String de Risco", f"Offset 0x{off:08X} [{kind}]: '{short}' -> {reason}")
                count_per_pat[pat] = c + 1
                break
        if len(findings) >= 850:
            break

    # DETECCAO AVANCADA CMD / POWERSHELL
    try:
        all_str_text = " ".join([v.lower() for _, v, _ in strings])
        # acha exemplo de offset para cada padrão avançado
        for pat, lvl, reason in CMD_PS_ADVANCED:
            if pat in all_str_text:
                ex_off = 0
                ex_txt = pat
                for o2, v2, k2 in strings:
                    if pat in v2.lower():
                        ex_off = o2
                        ex_txt = v2.strip()[:140]
                        break
                add(lvl, "Execucao CMD/PowerShell", f"Padrao '{pat}' -> {reason} | Offset 0x{ex_off:08X}: '{ex_txt}'")

        has_exec_api = any(x in low_all for x in ["winexec", "shellexecute", "createprocess", "system"])
        has_cmd = "cmd.exe" in all_str_text or "cmd /c" in all_str_text or "%comspec%" in all_str_text
        has_ps = "powershell" in all_str_text

        if has_exec_api and has_cmd:
            add("ALTA", "Cadeia Execucao CMD", "Importa API de execucao (WinExec/ShellExecute/CreateProcess/system) E referencia cmd.exe/cmd /c. Forte indicativo de execucao via CMD.")
        if has_exec_api and has_ps:
            add("ALTA", "Cadeia Execucao PowerShell", "Importa API de execucao E referencia powershell.exe. Forte indicativo de execucao via PowerShell.")
        if has_cmd and has_ps:
            add("MEDIA", "Uso Duplo Shell", "Binario referencia TANTO cmd.exe quanto powershell.exe.")
    except Exception:
        pass

    if r.get("timestamp", "").startswith("0 ") or r.get("timestamp") == "0 (nao definido)":
        add("BAIXA", "Timestamp Zerado", "TimeDateStamp zerado no PE.")

    score = sum(10 if f["level"] == "ALTA" else 5 if f["level"] == "MEDIA" else 2 for f in findings)
    level = calc_level(score)
    return findings, score, level


def analyze_file(path):
    size = os.path.getsize(path)
    if size > MAX_FILE_SIZE:
        raise ValueError(f"Arquivo muito grande ({human_size(size)}). Limite: {human_size(MAX_FILE_SIZE)}.")
    with open(path, "rb") as f:
        data = f.read()

    strings_found = extract_strings(data)
    urls_found = extract_urls(data, strings_found)

    result = {
        "path": os.path.abspath(path), "name": os.path.basename(path),
        "size": size, "date": datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "md5": hashlib.md5(data).hexdigest(), "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "file_type": "Desconhecido", "architecture": "Não identificada",
        "timestamp": "Não disponível", "entry_point": "Não disponível",
        "image_base": "Não disponível", "subsystem": "Não disponível",
        "sections": [], "imports": [], "strings": strings_found, "urls": urls_found,
        "warnings": [], "disassembly": [], "suspects": [], "exploits": [],
        "risk_score": 0, "risk_level": "LIMPO",
        "is_pe": data[:2] == b"MZ",
    }

    def finalize_nonpe():
        f, s, l = detect_suspicious(result)
        ex = detect_exploits(data, result)
        ex_score = sum(15 if x["level"] == "CRITICA" else 10 if x["level"] == "ALTA" else 5 for x in ex)
        total = s + ex_score
        result["suspects"], result["exploits"] = f, ex
        result["risk_score"], result["risk_level"] = total, calc_level(total)
        return result

    if not result["is_pe"]:
        result["file_type"] = "Não é PE (MZ ausente)"
        result["warnings"].append("Sem assinatura MZ.")
        return finalize_nonpe()

    if pefile is None:
        result["warnings"].append("pefile não instalada.")
        return finalize_nonpe()

    try:
        pe: Any = pefile.PE(data=data, fast_load=False)
        result["file_type"] = "Executável Windows PE válido"
        machine = pe.FILE_HEADER.Machine
        arch_map = {0x14c: "x86 (32 bits)", 0x8664: "x64 (64 bits)", 0x1c0: "ARM", 0xaa64: "ARM64"}
        result["architecture"] = arch_map.get(machine, f"Desconhecida (0x{machine:04X})")
        result["timestamp"] = datetime.datetime.fromtimestamp(pe.FILE_HEADER.TimeDateStamp).strftime("%d/%m/%Y %H:%M:%S") if pe.FILE_HEADER.TimeDateStamp else "0 (não definido)"
        result["entry_point"] = f"RVA 0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X}"
        result["image_base"] = f"0x{pe.OPTIONAL_HEADER.ImageBase:X}"
        subsystem_map = {1: "Native", 2: "Windows GUI", 3: "Windows Console", 9: "Windows CE GUI", 10: "EFI Application"}
        result["subsystem"] = subsystem_map.get(pe.OPTIONAL_HEADER.Subsystem, str(pe.OPTIONAL_HEADER.Subsystem))

        for section in pe.sections:
            name = section.Name.rstrip(b"\x00").decode("ascii", "replace")
            chars = section.Characteristics
            flags = []
            if chars & 0x20000000: flags.append("EXECUTE")
            if chars & 0x40000000: flags.append("READ")
            if chars & 0x80000000: flags.append("WRITE")
            ent = round(section.get_entropy(), 3)
            result["sections"].append({"name": name or "(sem nome)", "virtual_address": f"0x{section.VirtualAddress:X}",
                "virtual_size": section.Misc_VirtualSize, "raw_size": section.SizeOfRawData, "entropy": ent, "flags": ", ".join(flags) or "Nenhuma"})
        try:
            for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
                dll = entry.dll.decode("ascii", "replace") if entry.dll else "(DLL Desconhecida)"
                for imp in entry.imports:
                    func = imp.name.decode("ascii", "replace") if imp.name else f"Ordinal {imp.ordinal}"
                    result["imports"].append(f"{dll} -> {func}")
        except AttributeError:
            result["warnings"].append("Falha ao processar imports.")

        if Cs is not None and machine in (0x014C, 0x8664):
            try:
                mode = CS_MODE_64 if machine == 0x8664 else CS_MODE_32
                md = Cs(CS_ARCH_X86, mode)
                md.detail = False
                for section in pe.sections:
                    if section.Characteristics & 0x20000000:
                        raw = section.get_data()[:MAX_DISASM_BYTES]
                        address = pe.OPTIONAL_HEADER.ImageBase + section.VirtualAddress
                        for ins in md.disasm(raw, address):
                            result["disassembly"].append(f"0x{ins.address:X}: {ins.mnemonic} {ins.op_str}".rstrip())
                            if len(result["disassembly"]) >= MAX_DISASM_INSTRUCTIONS:
                                break
                        break
            except Exception as exc:
                result["warnings"].append(f"Falha disasm: {exc}")
        elif Cs is None:
            result["warnings"].append("Capstone não instalada.")
        pe.close()
    except Exception as exc:
        result["file_type"] = "MZ encontrada, mas falhou PE"
        result["warnings"].append(f"Erro PE: {exc}")

    f, s, l = detect_suspicious(result)
    ex = detect_exploits(data, result)
    ex_score = sum(15 if x["level"] == "CRITICA" else 10 if x["level"] == "ALTA" else 5 for x in ex)
    total = s + ex_score
    final_level = calc_level(total)
    result["suspects"], result["exploits"] = f, ex
    result["risk_score"], result["risk_level"] = total, final_level

    if ex:
        result["warnings"].append(f"{len(ex)} indicador(es) de EXPLOIT/Shellcode.")
    if final_level in ("ALTO", "CRITICO"):
        result["warnings"].append(f"RISCO {final_level} Score {total} - Ver abas EXPLOITS e SUSPEITOS.")
    elif f or ex:
        result["warnings"].append(f"{len(f)+len(ex)} achados (Risco {final_level}).")
    return result


def build_report(r):
    lines = ["="*78, "RELATORIO ANALISE ESTATICA PE", "="*78,
        f"Arquivo: {r['name']}", f"Caminho: {r['path']}",
        f"Tamanho: {human_size(r['size'])} ({r['size']} bytes)", f"Data: {r['date']}",
        f"Tipo: {r['file_type']}", f"Arquitetura: {r['architecture']}",
        f"Timestamp: {r['timestamp']}", f"Entry Point: {r['entry_point']}",
        f"Image Base: {r['image_base']}", f"Subsystem: {r['subsystem']}",
        "", f"RISCO: {r.get('risk_level','?')} Score {r.get('risk_score',0)}",
        "", "HASHES", f"MD5: {r['md5']}", f"SHA1: {r['sha1']}", f"SHA256: {r['sha256']}",
        "", f"EXPLOITS/SHELLCODE ({len(r.get('exploits',[]))})"]
    if r.get("exploits"):
        for x in r["exploits"]:
            lines.append(f"[{x['level']}] [{x['class']}] {x['detail']}")
    else:
        lines.append("Nenhum exploit.")
    lines += ["", f"SUSPEITOS ({len(r.get('suspects',[]))})"]
    if r.get("suspects"):
        for x in r["suspects"]:
            lines.append(f"[{x['level']}] [{x['category']}] {x['detail']}")
    else:
        lines.append("Nenhum suspeito.")
    lines += ["", "SECOES PE"]
    if r["sections"]:
        for s in r["sections"]:
            lines.append(f"{s['name']}: RVA={s['virtual_address']} VS={s['virtual_size']} Raw={s['raw_size']} Ent={s['entropy']} Flags={s['flags']}")
    else:
        lines.append("Nenhuma secao.")
    lines += ["", f"IMPORTS ({len(r['imports'])})"]
    lines += r["imports"] if r["imports"] else ["Nenhum import."]
    lines += ["", f"URLS ({len(r.get('urls',[]))})"]
    lines += [f"0x{off:08X} {u}" for off, u in r.get("urls",[])] or ["Nenhuma URL."]
    lines += ["", f"STRINGS ({len(r['strings'])})"]
    lines += [f"0x{off:08X} [{k}] {v}" for off, v, k in r["strings"]]
    lines += ["", "DISASM"]
    lines += r["disassembly"] if r["disassembly"] else ["Indisponivel."]
    lines += ["", "AVISOS"]
    lines += [f"- {w}" for w in r["warnings"]] or ["Nenhum."]
    lines += ["", "="*78]
    return "\n".join(lines)


def build_html_report(r):
    level = r.get("risk_level", "LIMPO")
    score = r.get("risk_score", 0)
    suspects = r.get("suspects", [])
    exploits = r.get("exploits", [])
    risk_colors = {
        "CRITICO": {"bg": "rgba(239,68,68,0.15)", "border": "#ef4444", "text": "#fca5a5"},
        "ALTO": {"bg": "rgba(249,115,22,0.15)", "border": "#f97316", "text": "#fdba74"},
        "MEDIO": {"bg": "rgba(234,179,8,0.15)", "border": "#eab308", "text": "#fde047"},
        "BAIXO": {"bg": "rgba(34,197,94,0.15)", "border": "#22c55e", "text": "#86efac"},
        "LIMPO": {"bg": "rgba(34,197,94,0.15)", "border": "#22c55e", "text": "#86efac"},
    }
    r_style = risk_colors.get(level, risk_colors["LIMPO"])

    sections_rows = []
    for s in r.get("sections", []):
        ent_val = s.get("entropy", 0)
        ent_color = "#ef4444" if ent_val > 7.2 else ("#f59e0b" if ent_val > 6.8 else "#10b981")
        is_rwx = "EXECUTE" in s.get("flags", "") and "WRITE" in s.get("flags", "")
        flags_html = f"<span class='badge badge-danger'>RWX</span> {html.escape(s['flags'])}" if is_rwx else html.escape(s["flags"])
        sections_rows.append(f"<tr><td class='font-mono text-cyan'>{html.escape(s['name'])}</td><td class='font-mono'>{html.escape(s['virtual_address'])}</td><td>{s['virtual_size']}</td><td>{s['raw_size']}</td><td style='color:{ent_color};font-weight:bold'>{ent_val:.2f}</td><td>{flags_html}</td></tr>")
    sections_html = "".join(sections_rows) or "<tr><td colspan='6'>Nenhuma</td></tr>"

    exploits_rows = []
    for exp in exploits:
        lvl = exp["level"]
        badge = "badge-danger" if lvl in ("ALTA","CRITICA") else "badge-warning"
        exploits_rows.append(f"<tr><td><span class='badge {badge}'>{lvl}</span></td><td><span class='badge badge-info'>{html.escape(exp['class'])}</span></td><td class='font-mono'>{html.escape(exp['detail'])}</td></tr>")
    exploits_html = "".join(exploits_rows) or "<tr><td colspan='3'>Nenhum exploit.</td></tr>"

    suspects_rows = []
    for f in suspects:
        lvl = f["level"]
        badge = "badge-danger" if lvl=="ALTA" else ("badge-warning" if lvl=="MEDIA" else "badge-caution")
        suspects_rows.append(f"<tr><td><span class='badge {badge}'>{lvl}</span></td><td><span class='badge badge-info'>{html.escape(f['category'])}</span></td><td class='font-mono'>{html.escape(f['detail'])}</td></tr>")
    suspects_html = "".join(suspects_rows) or "<tr><td colspan='3'>Nenhum.</td></tr>"

    urls_rows = []
    for off, u in r.get("urls", []):
        is_https = u.lower().startswith("https://")
        pb = "<span class='badge badge-success'>HTTPS</span>" if is_https else "<span class='badge badge-warning'>HTTP</span>"
        urls_rows.append(f"<tr><td class='font-mono'>0x{off:08X}</td><td>{pb}</td><td class='font-mono break-all'>{html.escape(u)}</td></tr>")
    urls_html = "".join(urls_rows) or "<tr><td colspan='3'>Nenhuma URL.</td></tr>"

    warnings_list = "".join(f"<li>{html.escape(w)}</li>" for w in r.get("warnings", [])) or "<li>Nenhum.</li>"
    strings_sample = r.get("strings", [])[:2000]
    strings_text = "\n".join(f"0x{off:08X} [{k}] {v}" for off, v, k in strings_sample)
    disasm_text = "\n".join(r.get("disassembly", [])) or "Nenhum."
    imports_text = "\n".join(r.get("imports", [])) or "Nenhum."

    return f"""<!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8"><title>Relatorio {html.escape(r['name'])}</title>
<style>
body{{background:#0b1120;color:#f8fafc;font-family:Segoe UI,Arial,sans-serif;padding:24px}}
.container{{max-width:1300px;margin:auto}}
.header{{background:linear-gradient(135deg,#020617,#1e1b4b);border:1px solid #334155;border-radius:12px;padding:28px;margin-bottom:24px}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:20px;margin-bottom:24px}}
.card-title{{color:#38bdf8;font-weight:700;margin-bottom:14px;border-bottom:1px solid rgba(255,255,255,.08);padding-bottom:8px}}
.risk-banner{{background:{r_style['bg']};border:2px solid {r_style['border']};border-radius:10px;padding:20px;margin-bottom:24px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th{{background:#0f172a;color:#38bdf8;padding:10px}}td{{padding:10px;border-bottom:1px solid rgba(255,255,255,.05)}}
.badge{{padding:3px 8px;border-radius:4px;font-size:11px;font-weight:700}}
.badge-danger{{background:rgba(239,68,68,.2);color:#fca5a5;border:1px solid #ef4444}}
.badge-warning{{background:rgba(249,115,22,.2);color:#fdba74;border:1px solid #f97316}}
.badge-caution{{background:rgba(234,179,8,.2);color:#fde047;border:1px solid #eab308}}
.badge-success{{background:rgba(34,197,94,.2);color:#86efac;border:1px solid #22c55e}}
.badge-info{{background:rgba(56,189,248,.2);color:#bae6fd;border:1px solid #38bdf8}}
.code-box{{background:#0f172a;border:1px solid #334155;border-radius:6px;padding:12px;font-family:monospace;font-size:12px;max-height:380px;overflow:auto;white-space:pre}}
.font-mono{{font-family:monospace}}.text-cyan{{color:#38bdf8}}.break-all{{word-break:break-all}}
</style></head><body><div class="container">
<div class="header"><h1>Relatorio PE + Exploits + CMD/PS</h1><p>{html.escape(r['name'])} - {html.escape(r['date'])}</p></div>
<div class="risk-banner"><b style="color:{r_style['text']};font-size:22px">RISCO: {level} Score {score}</b><br>Suspeitos {len(suspects)} | Exploits {len(exploits)} | {html.escape(r['file_type'])} {html.escape(r['architecture'])}</div>
<div class="card"><div class="card-title">Exploits ({len(exploits)})</div><table><tr><th>Nivel</th><th>Classe</th><th>Detalhe</th></tr>{exploits_html}</table></div>
<div class="card"><div class="card-title">Suspeitos ({len(suspects)}) - inclui CMD/PowerShell</div><table><tr><th>Nivel</th><th>Cat</th><th>Detalhe</th></tr>{suspects_html}</table></div>
<div class="card"><div class="card-title">Secoes</div><table><tr><th>Nome</th><th>RVA</th><th>VS</th><th>Raw</th><th>Ent</th><th>Flags</th></tr>{sections_html}</table></div>
<div class="card"><div class="card-title">URLs ({len(r.get('urls',[]))})</div><table>{urls_html}</table></div>
<div class="card"><div class="card-title">Imports</div><div class="code-box">{html.escape(imports_text)}</div></div>
<div class="card"><div class="card-title">Assembly</div><div class="code-box">{html.escape(disasm_text)}</div></div>
<div class="card"><div class="card-title">Strings</div><div class="code-box">{html.escape(strings_text)}</div></div>
<div class="card"><div class="card-title">Hashes e Avisos</div><p>MD5 {r['md5']}<br>SHA1 {r['sha1']}<br>SHA256 {r['sha256']}</p><ul>{warnings_list}</ul></div>
</div></body></html>"""


class AnalyzerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1280x860")
        self.minsize(950,650)
        self.configure(bg=BG_MAIN)
        self.current_path=None
        self.result=None
        self.font_size=10
        self.url_filter="all"
        self.suspect_filter="all"
        self.exploit_filter="all"
        self.show_limits={"imports":2000,"strings":5000,"disassembly":1500,"urls":1000,"suspects":500,"exploits":500}
        self._build_ui()

    def _build_ui(self):
        style=ttk.Style(self)
        try: style.theme_use("clam")
        except: pass
        style.configure(".",background=BG_MAIN,foreground=FG_TEXT,fieldbackground=BG_FRAME)
        style.configure("TFrame",background=BG_MAIN)
        style.configure("Dark.TFrame",background=BG_MAIN)
        style.configure("TLabel",background=BG_MAIN,foreground=FG_TEXT,font=("Segoe UI",9))
        style.configure("Header.TLabel",font=("Segoe UI",17,"bold"),foreground="#ffffff",background=BG_HEADER)
        style.configure("Sub.TLabel",font=("Segoe UI",9),foreground="#94a3b8",background=BG_HEADER)
        style.configure("TButton",font=("Segoe UI",10,"bold"),padding=7,background=BTN_BG,foreground="white",borderwidth=0)
        style.map("TButton",background=[("active","#334155"),("disabled","#1e293b")],foreground=[("disabled","#64748b")])
        style.configure("Accent.TButton",background=ACCENT_DARK,foreground="white")
        style.map("Accent.TButton",background=[("active",ACCENT)])
        style.configure("Small.TButton",font=("Segoe UI",9,"bold"),padding=3)
        style.configure("TNotebook",background=BG_MAIN,borderwidth=0)
        style.configure("TNotebook.Tab",background="#1e293b",foreground="#cbd5e1",padding=[10,8],font=("Segoe UI",9,"bold"))
        style.map("TNotebook.Tab",background=[("selected",BG_TEXT),("active","#334155")],foreground=[("selected",ACCENT)])
        style.configure("Treeview",background=BG_TEXT,foreground=FG_TEXT,fieldbackground=BG_TEXT,borderwidth=0,font=("Consolas",10),rowheight=26)
        style.configure("Treeview.Heading",background="#1e293b",foreground="white",font=("Segoe UI",9,"bold"))
        style.map("Treeview",background=[("selected",ACCENT_DARK)],foreground=[("selected","white")])
        style.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor="#1e293b",borderwidth=0,thickness=6)

        header=tk.Frame(self,bg=BG_HEADER,padx=18,pady=12)
        header.pack(fill="x")
        ttk.Label(header,text="ANALISADOR DE ENGENHARIA REVERSA PE",style="Header.TLabel").pack(anchor="w")
        ttk.Label(header,text="DARK + Exploits + CMD/PowerShell Avancado + Suspeitos + HTML Pro",style="Sub.TLabel").pack(anchor="w")

        toolbar=tk.Frame(self,bg=BG_MAIN,padx=12,pady=8)
        toolbar.pack(fill="x")
        self.btn_open=ttk.Button(toolbar,text="Selecionar EXE / DLL",command=self.select_file)
        self.btn_open.pack(side="left")
        self.btn_analyze=ttk.Button(toolbar,text="Iniciar análise",command=self.start_analysis,state="disabled",style="Accent.TButton")
        self.btn_analyze.pack(side="left",padx=8)
        self.btn_txt=ttk.Button(toolbar,text="Salvar TXT",command=lambda:self.save_report("txt"),state="disabled")
        self.btn_txt.pack(side="left")
        self.btn_html=ttk.Button(toolbar,text="Salvar HTML (Pro)",command=lambda:self.save_report("html"),state="disabled")
        self.btn_html.pack(side="left",padx=8)

        zoombar=tk.Frame(self,bg="#111c33",padx=12,pady=5)
        zoombar.pack(fill="x",padx=12,pady=(0,4))
        tk.Label(zoombar,text="ZOOM:",bg="#111c33",fg=FG_MUTED,font=("Segoe UI",9,"bold")).pack(side="left")
        ttk.Button(zoombar,text=" A- ",command=lambda:self.change_zoom(-1),style="Small.TButton").pack(side="left",padx=(8,4))
        self.zoom_label=tk.Label(zoombar,text="10pt",bg="#111c33",fg=ACCENT,font=("Consolas",10,"bold"),width=6)
        self.zoom_label.pack(side="left")
        ttk.Button(zoombar,text=" A+ ",command=lambda:self.change_zoom(+1),style="Small.TButton").pack(side="left",padx=(4,12))

        self.file_label=tk.Label(self,text="Nenhum arquivo selecionado",bg=BG_MAIN,fg=FG_MUTED,anchor="w",padx=14,font=("Segoe UI",9))
        self.file_label.pack(fill="x")
        self.progress=ttk.Progressbar(self,mode="indeterminate",style="Horizontal.TProgressbar")
        self.progress.pack(fill="x",padx=14,pady=(4,6))

        self.notebook=ttk.Notebook(self)
        self.notebook.pack(fill="both",expand=True,padx=12,pady=(0,8))

        self.tab_summary=ttk.Frame(self.notebook,padding=10,style="Dark.TFrame")
        self.tab_exploits=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_suspects=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_sections=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_imports=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_urls=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_strings=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_disasm=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")
        self.tab_warnings=ttk.Frame(self.notebook,padding=8,style="Dark.TFrame")

        for tab,title in [(self.tab_summary,"Resumo"),(self.tab_exploits,"EXPLOITS"),(self.tab_suspects,"SUSPEITOS [!]"),(self.tab_sections,"Seções"),(self.tab_imports,"Imports"),(self.tab_urls,"URLs"),(self.tab_strings,"Strings"),(self.tab_disasm,"Assembly"),(self.tab_warnings,"Avisos")]:
            self.notebook.add(tab,text=title)

        self.summary_text=self._text_area(self.tab_summary)

        self.exploit_banner=tk.Label(self.tab_exploits,text="Nenhum exploit analisado",font=("Segoe UI",11,"bold"),bg="#1e293b",fg="white",padx=10,pady=8)
        self.exploit_banner.pack(fill="x",pady=(0,6))
        self.exploits_info=self._make_limit_bar(self.tab_exploits,"exploits",200)
        self._make_exploit_filter_bar(self.tab_exploits)
        self.exploits_text=self._text_area(self.tab_exploits)

        self.risk_banner=tk.Label(self.tab_suspects,text="Nenhuma análise",font=("Segoe UI",11,"bold"),bg="#1e293b",fg="white",padx=10,pady=8)
        self.risk_banner.pack(fill="x",pady=(0,6))
        self.suspects_info=self._make_limit_bar(self.tab_suspects,"suspects",200)
        self._make_suspect_filter_bar(self.tab_suspects)
        self.suspects_text=self._text_area(self.tab_suspects)
        self._configure_tags()

        self.sections_tree=self._tree(self.tab_sections,("name","rva","vsize","raw","entropy","flags"),("Seção","RVA","Virtual","Raw","Entropia","Flags"))
        self.imports_info=self._make_limit_bar(self.tab_imports,"imports",500)
        self.imports_text=self._text_area(self.tab_imports)
        self.urls_info=self._make_limit_bar(self.tab_urls,"urls",500)
        self._make_url_filter_bar(self.tab_urls)
        self.urls_text=self._text_area(self.tab_urls)
        self.strings_info=self._make_limit_bar(self.tab_strings,"strings",1000)
        self.strings_text=self._text_area(self.tab_strings)
        self.disasm_info=self._make_limit_bar(self.tab_disasm,"disassembly",500)
        self.disasm_text=self._text_area(self.tab_disasm)
        self.warnings_text=self._text_area(self.tab_warnings)

        self.all_texts=[self.summary_text,self.exploits_text,self.suspects_text,self.imports_text,self.urls_text,self.strings_text,self.disasm_text,self.warnings_text]

    def _configure_tags(self):
        fs=self.font_size
        for w in (self.suspects_text,self.exploits_text):
            w.tag_configure("CRITICA",foreground="#ff4d4d",font=("Consolas",fs,"bold"))
            w.tag_configure("ALTA",foreground="#ff6b6b",font=("Consolas",fs,"bold"))
            w.tag_configure("MEDIA",foreground="#fb923c",font=("Consolas",fs,"bold"))
            w.tag_configure("BAIXA",foreground="#facc15",font=("Consolas",fs,"bold"))
            w.tag_configure("CAT",foreground="#38bdf8",font=("Consolas",fs,"bold"))

    def _make_limit_bar(self,parent,key,step):
        bar=tk.Frame(parent,bg=BG_MAIN)
        bar.pack(fill="x",pady=(0,5))
        tk.Label(bar,text="Exibição:",bg=BG_MAIN,fg=FG_MUTED,font=("Segoe UI",9,"bold")).pack(side="left")
        ttk.Button(bar,text=" - Menos ",style="Small.TButton",command=lambda:self.adjust_limit(key,-step)).pack(side="left",padx=6)
        ttk.Button(bar,text=" + Mais ",style="Small.TButton",command=lambda:self.adjust_limit(key,step)).pack(side="left")
        ttk.Button(bar,text=" Tudo ",style="Small.TButton",command=lambda:self.show_all(key)).pack(side="left",padx=6)
        info=tk.Label(bar,text="",bg=BG_MAIN,fg=ACCENT,font=("Consolas",9))
        info.pack(side="left",padx=10)
        return info

    def _make_exploit_filter_bar(self,parent):
        bar=tk.Frame(parent,bg="#111c33")
        bar.pack(fill="x",pady=(0,5))
        tk.Label(bar,text="Filtro:",bg="#111c33",fg=FG_MUTED,font=("Segoe UI",9,"bold")).pack(side="left",padx=(6,2))
        ttk.Button(bar,text="Todos",style="Small.TButton",command=lambda:self.set_exploit_filter("all")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só CRITICA",style="Small.TButton",command=lambda:self.set_exploit_filter("CRITICA")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só ALTA",style="Small.TButton",command=lambda:self.set_exploit_filter("ALTA")).pack(side="left",padx=2)
        ttk.Button(bar,text="Copiar",style="Small.TButton",command=self.copy_exploits).pack(side="left",padx=(10,2))
        self.exploit_filter_label=tk.Label(bar,text="",bg="#111c33",fg="#facc15",font=("Consolas",9))
        self.exploit_filter_label.pack(side="left",padx=10)

    def _make_url_filter_bar(self,parent):
        bar=tk.Frame(parent,bg="#111c33")
        bar.pack(fill="x",pady=(0,5))
        tk.Label(bar,text="Filtro:",bg="#111c33",fg=FG_MUTED,font=("Segoe UI",9,"bold")).pack(side="left",padx=(6,2))
        ttk.Button(bar,text="Todas",style="Small.TButton",command=lambda:self.set_url_filter("all")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só HTTP",style="Small.TButton",command=lambda:self.set_url_filter("http")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só HTTPS",style="Small.TButton",command=lambda:self.set_url_filter("https")).pack(side="left",padx=2)
        self.url_filter_label=tk.Label(bar,text="",bg="#111c33",fg="#facc15",font=("Consolas",9))
        self.url_filter_label.pack(side="left",padx=10)

    def _make_suspect_filter_bar(self,parent):
        bar=tk.Frame(parent,bg="#111c33")
        bar.pack(fill="x",pady=(0,5))
        tk.Label(bar,text="Nível:",bg="#111c33",fg=FG_MUTED,font=("Segoe UI",9,"bold")).pack(side="left",padx=(6,2))
        ttk.Button(bar,text="Todos",style="Small.TButton",command=lambda:self.set_suspect_filter("all")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só ALTA",style="Small.TButton",command=lambda:self.set_suspect_filter("ALTA")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só MÉDIA",style="Small.TButton",command=lambda:self.set_suspect_filter("MEDIA")).pack(side="left",padx=2)
        ttk.Button(bar,text="Só BAIXA",style="Small.TButton",command=lambda:self.set_suspect_filter("BAIXA")).pack(side="left",padx=2)
        ttk.Button(bar,text="Copiar",style="Small.TButton",command=self.copy_suspects).pack(side="left",padx=(10,2))
        self.suspect_filter_label=tk.Label(bar,text="",bg="#111c33",fg="#facc15",font=("Consolas",9))
        self.suspect_filter_label.pack(side="left",padx=10)

    def _text_area(self,parent):
        frame=tk.Frame(parent,bg=BG_MAIN)
        frame.pack(fill="both",expand=True)
        widget=tk.Text(frame,wrap="none",font=("Consolas",self.font_size),bg=BG_TEXT,fg=FG_TEXT,insertbackground="white",selectbackground=ACCENT_DARK,selectforeground="white",relief="flat",borderwidth=8)
        y=ttk.Scrollbar(frame,orient="vertical",command=widget.yview)
        x=ttk.Scrollbar(frame,orient="horizontal",command=widget.xview)
        widget.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        widget.grid(row=0,column=0,sticky="nsew")
        y.grid(row=0,column=1,sticky="ns")
        x.grid(row=1,column=0,sticky="ew")
        frame.rowconfigure(0,weight=1)
        frame.columnconfigure(0,weight=1)
        widget.configure(state="disabled")
        return widget

    def _tree(self,parent,columns,headings):
        frame=tk.Frame(parent,bg=BG_MAIN)
        frame.pack(fill="both",expand=True)
        tree=ttk.Treeview(frame,columns=columns,show="headings")
        for col,heading in zip(columns,headings):
            tree.heading(col,text=heading)
            tree.column(col,width=135,anchor="w")
        y=ttk.Scrollbar(frame,orient="vertical",command=tree.yview)
        x=ttk.Scrollbar(frame,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tree.grid(row=0,column=0,sticky="nsew")
        y.grid(row=0,column=1,sticky="ns")
        x.grid(row=1,column=0,sticky="ew")
        frame.rowconfigure(0,weight=1)
        frame.columnconfigure(0,weight=1)
        return tree

    def change_zoom(self,delta):
        self.font_size=max(7,min(22,self.font_size+delta))
        for w in self.all_texts:
            w.configure(font=("Consolas",self.font_size))
        ttk.Style(self).configure("Treeview",font=("Consolas",self.font_size))
        self.zoom_label.config(text=f"{self.font_size}pt")
        self._configure_tags()
        self._refresh_suspicious_view()
        self._refresh_exploit_view()

    def adjust_limit(self,key,delta):
        if not self.result: return
        self.show_limits[key]=max(100,self.show_limits[key]+delta)
        self._refresh_limited_views()

    def show_all(self,key):
        if not self.result: return
        self.show_limits[key]=max(len(self.result.get(key,[])),100)
        self._refresh_limited_views()

    def set_url_filter(self,f):
        self.url_filter=f
        self._refresh_limited_views()
    def set_suspect_filter(self,f):
        self.suspect_filter=f
        self._refresh_suspicious_view()
    def set_exploit_filter(self,f):
        self.exploit_filter=f
        self._refresh_exploit_view()

    def copy_suspects(self):
        if not self.result or not self.result.get("suspects"): return
        alls=self.result["suspects"]
        filt=alls if self.suspect_filter=="all" else [x for x in alls if x["level"]==self.suspect_filter]
        self.clipboard_clear()
        self.clipboard_append("\n".join(f"[{x['level']}] [{x['category']}] {x['detail']}" for x in filt))
        messagebox.showinfo("Copiado",f"{len(filt)} achados copiados!")

    def copy_exploits(self):
        if not self.result or not self.result.get("exploits"): return
        alls=self.result["exploits"]
        filt=alls if self.exploit_filter=="all" else [x for x in alls if x["level"]==self.exploit_filter]
        self.clipboard_clear()
        self.clipboard_append("\n".join(f"[{x['level']}] [{x['class']}] {x['detail']}" for x in filt))
        messagebox.showinfo("Copiado",f"{len(filt)} exploits copiados!")

    def _refresh_limited_views(self):
        r=self.result
        if not r: return
        li,ls,ld,lu=self.show_limits["imports"],self.show_limits["strings"],self.show_limits["disassembly"],self.show_limits.get("urls",1000)
        self._set_text(self.imports_text,"\n".join(r["imports"][:li]) or "Nenhum import.")
        self._set_text(self.strings_text,"\n".join(f"0x{off:08X} [{k}] {v}" for off,v,k in r["strings"][:ls]) or "Nenhuma string.")
        self._set_text(self.disasm_text,"\n".join(r["disassembly"][:ld]) or "Indisponivel.")
        self.imports_info.config(text=f"{len(r['imports'][:li])}/{len(r['imports'])}")
        self.strings_info.config(text=f"{len(r['strings'][:ls])}/{len(r['strings'])}")
        self.disasm_info.config(text=f"{len(r['disassembly'][:ld])}/{len(r['disassembly'])}")
        all_urls=r.get("urls",[])
        if self.url_filter=="http": filtered=[(o,u) for o,u in all_urls if u.lower().startswith("http://")]
        elif self.url_filter=="https": filtered=[(o,u) for o,u in all_urls if u.lower().startswith("https://")]
        else: filtered=all_urls
        self._set_text(self.urls_text,"\n".join(f"0x{off:08X} {u}" for off,u in filtered[:lu]) or "Nenhuma URL.")
        self.urls_info.config(text=f"{len(filtered[:lu])}/{len(filtered)} total {len(all_urls)}")
        self._refresh_suspicious_view()
        self._refresh_exploit_view()

    def _refresh_suspicious_view(self):
        if not hasattr(self,"suspects_text"): return
        r=self.result
        if not r: return
        alls=r.get("suspects",[])
        level=r.get("risk_level","LIMPO")
        score=r.get("risk_score",0)
        cA=sum(1 for x in alls if x["level"]=="ALTA")
        cM=sum(1 for x in alls if x["level"]=="MEDIA")
        cB=sum(1 for x in alls if x["level"]=="BAIXA")
        colors={"LIMPO":"#14532d","BAIXO":"#14532d","MEDIO":"#713f12","ALTO":"#7c2d12","CRITICO":"#7f1d1d"}
        self.risk_banner.config(bg=colors.get(level,"#1e293b"),text=f"RISCO: {level} | Score {score} | ALTA:{cA} MEDIA:{cM} BAIXA:{cB} Total:{len(alls)}")
        filt=alls if self.suspect_filter=="all" else [x for x in alls if x["level"]==self.suspect_filter]
        show=filt[:self.show_limits.get("suspects",500)]
        w=self.suspects_text
        w.configure(state="normal");w.delete("1.0","end")
        if not alls: w.insert("1.0","NENHUM SUSPEITO.")
        elif not show: w.insert("1.0",f"Nenhum no filtro {self.suspect_filter}.")
        else:
            for f in show:
                w.insert("end",f"[{f['level']}] ",f["level"])
                w.insert("end",f"[{f['category']}] ","CAT")
                w.insert("end",f"{f['detail']}\n")
        w.configure(state="disabled")
        self.suspects_info.config(text=f"{len(show)}/{len(filt)} total {len(alls)}")

    def _refresh_exploit_view(self):
        if not hasattr(self,"exploits_text"): return
        r=self.result
        if not r: return
        alls=r.get("exploits",[])
        cC=sum(1 for x in alls if x["level"]=="CRITICA")
        cH=sum(1 for x in alls if x["level"]=="ALTA")
        cM=sum(1 for x in alls if x["level"]=="MEDIA")
        bg="#7f1d1d" if (cC>0 or cH>0) else ("#713f12" if cM>0 else "#14532d")
        self.exploit_banner.config(bg=bg,text=f"EXPLOITS: {len(alls)} | CRITICA:{cC} ALTA:{cH} MEDIA:{cM}")
        filt=alls if self.exploit_filter=="all" else [x for x in alls if x["level"]==self.exploit_filter]
        show=filt[:self.show_limits.get("exploits",500)]
        w=self.exploits_text
        w.configure(state="normal");w.delete("1.0","end")
        if not alls: w.insert("1.0","NENHUM EXPLOIT DETECTADO.")
        elif not show: w.insert("1.0",f"Nenhum {self.exploit_filter}.")
        else:
            for f in show:
                w.insert("end",f"[{f['level']}] ",f["level"])
                w.insert("end",f"[{f['class']}] ","CAT")
                w.insert("end",f"{f['detail']}\n")
        w.configure(state="disabled")
        self.exploits_info.config(text=f"{len(show)}/{len(filt)} total {len(alls)}")

    def select_file(self):
        path=filedialog.askopenfilename(title="Selecione EXE/DLL",filetypes=[("Executaveis","*.exe *.dll *.sys"),("Todos","*.*")])
        if path:
            self.current_path=path
            self.file_label.config(text=path)
            self.btn_analyze.config(state="normal")

    def start_analysis(self):
        if not self.current_path: return
        self.btn_analyze.config(state="disabled");self.btn_open.config(state="disabled")
        self.progress.start(12)
        threading.Thread(target=self._worker,args=(self.current_path,),daemon=True).start()

    def _worker(self,path):
        try:
            result=analyze_file(path)
            self.after(0,lambda:self._show_result(result))
        except Exception as exc:
            msg=str(exc)
            self.after(0,lambda message=msg:self._analysis_error(message))

    def _analysis_error(self,error):
        self.progress.stop()
        self.btn_analyze.config(state="normal");self.btn_open.config(state="normal")
        messagebox.showerror("Erro",error)

    def _set_text(self,widget,value):
        widget.configure(state="normal");widget.delete("1.0","end");widget.insert("1.0",value);widget.configure(state="disabled")

    def _show_result(self,r):
        self.result=r
        self.progress.stop()
        self.btn_analyze.config(state="normal");self.btn_open.config(state="normal")
        self.btn_txt.config(state="normal");self.btn_html.config(state="normal")
        self.file_label.config(text=f"{r['name']} | RISCO {r.get('risk_level')} Score {r.get('risk_score')} | Exploits {len(r.get('exploits',[]))}")
        self.show_limits={"imports":2000,"strings":5000,"disassembly":1500,"urls":1000,"suspects":500,"exploits":500}
        summary=[f"ARQUIVO: {r['name']}",f"Caminho: {r['path']}",f"Tamanho: {human_size(r['size'])}",f"Tipo: {r['file_type']}",f"Arq: {r['architecture']}",f"Timestamp: {r['timestamp']}",f"Entry: {r['entry_point']}",f"Base: {r['image_base']}",f"Subs: {r['subsystem']}", "",f"RISCO {r.get('risk_level')} SCORE {r.get('risk_score')} SUSP {len(r.get('suspects',[]))} EXPLOIT {len(r.get('exploits',[]))}", "",f"MD5 {r['md5']}",f"SHA1 {r['sha1']}",f"SHA256 {r['sha256']}"]
        self._set_text(self.summary_text,"\n".join(summary))
        for i in self.sections_tree.get_children(): self.sections_tree.delete(i)
        for s in r["sections"]:
            self.sections_tree.insert("", "end", values=(s["name"],s["virtual_address"],s["virtual_size"],s["raw_size"],s["entropy"],s["flags"]))
        self._refresh_limited_views()
        self._set_text(self.warnings_text,"\n".join("- "+w for w in r["warnings"]) or "Nenhum.")
        if r.get("exploits"):
            self.notebook.select(self.tab_exploits)
            messagebox.showwarning("Exploit!",f"{len(r['exploits'])} indicadores de exploit!")
        elif r.get("risk_level") in ("ALTO","CRITICO"):
            self.notebook.select(self.tab_suspects)
        else:
            self.notebook.select(self.tab_summary)

    def save_report(self,kind):
        if not self.result: return
        ext=".txt" if kind=="txt" else ".html"
        path=filedialog.asksaveasfilename(defaultextension=ext,initialfile=os.path.splitext(self.result["name"])[0]+"_analise"+ext)
        if not path: return
        try:
            txt=build_report(self.result) if kind=="txt" else build_html_report(self.result)
            with open(path,"w",encoding="utf-8") as f: f.write(txt)
            messagebox.showinfo("Salvo",path)
        except Exception as exc:
            messagebox.showerror("Erro",str(exc))

if __name__=="__main__":
    app=AnalyzerApp()
    app.mainloop()
