"""Caminhos, preferências e proteção de credenciais (DPAPI do Windows)."""
import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path


def navegador_portal() -> str:
    """Prefere Chrome. Windows novo com apenas o Edge usa o navegador do sistema."""
    import winreg
    for nome in ("chrome.exe", "msedge.exe"):
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                registro = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{nome}"
                with winreg.OpenKey(raiz, registro) as entrada:
                    caminho = Path(winreg.QueryValueEx(entrada, "")[0].strip('"'))
                    if caminho.is_file() and caminho.name.lower() == nome:
                        return nome
            except OSError:
                continue
    return "chrome.exe"


def pasta_base() -> Path:
    if os.environ.get("VALIDADOR_BASE"):
        return Path(os.environ["VALIDADOR_BASE"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def pasta_dados() -> Path:
    p = pasta_base() / "dados"
    p.mkdir(parents=True, exist_ok=True)
    return p


PADRAO = {
    "modo": "portal",            # portal | manual | assistido | webservice
    "certificado": "",
    "senha_certificado": "",     # cifrada com DPAPI
    "nonecap_api_key": "",        # cifrada com DPAPI
    "ambiente": 1,               # 1 produção, 2 homologação
    "intervalo": 3.0,            # segundos entre consultas
    "simultaneas": 1,            # só Web Service
    "tentativas": 3,
    "espera_captcha": 10,        # minutos
    "bandeja": True,
    "notificacoes": True,
    "planilha": "",
}
MAX_SIMULTANEAS = 3
MIN_INTERVALO = 2.0


def carregar() -> dict:
    cfg = dict(PADRAO)
    arq = pasta_dados() / "config.json"
    if arq.exists():
        try:
            cfg.update(json.loads(arq.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    cfg["simultaneas"] = max(1, min(int(cfg["simultaneas"]), MAX_SIMULTANEAS))
    cfg["intervalo"] = max(MIN_INTERVALO, float(cfg["intervalo"]))
    return cfg


def salvar(cfg: dict) -> None:
    arq = pasta_dados() / "config.json"
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, arq)


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(dados: bytes, cifrar: bool) -> bytes:
    buf = ctypes.create_string_buffer(dados, len(dados))
    entrada = _Blob(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    saida = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if cifrar else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(saida)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(saida.pbData, saida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(saida.pbData)


def proteger(texto: str) -> str:
    return base64.b64encode(_dpapi(texto.encode("utf-8"), True)).decode() if texto else ""


def revelar(cifrado: str) -> str:
    return _dpapi(base64.b64decode(cifrado), False).decode("utf-8") if cifrado else ""
