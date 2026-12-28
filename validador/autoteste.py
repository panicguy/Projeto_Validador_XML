"""Verificação sem consultas: usada para conferir o executável.
Lê a planilha, valida as chaves e abre o navegador numa página em branco."""
import json
import ssl
import tempfile

from . import chaves, config, planilha


def executar() -> int:
    rel = {}
    try:
        origem = config.pasta_base() / "Pasta1.xlsx"
        if origem.exists():
            lista = planilha.ler_chaves(origem)
            rel["chaves"] = len(lista)
            rel["validas_localmente"] = sum(chaves.validar(c) is None for c in lista)
        from .chrome_habitual import ChromeHabitual
        from .portal import interpretar
        from . import status
        navegador = ChromeHabitual(1, lambda: False, lambda *_: None)
        try:
            rel["habitual"] = navegador.navegador
        finally:
            navegador.fechar()
        chave = "0" * 44
        resposta = f"Chave de acesso {chave}\nEventos e Serviços\nAutorização de Uso\n135260000000001"
        resultado = interpretar(resposta, chave)
        if not resultado or resultado.status != status.VALIDA:
            raise ValueError("Falha de leitura do resumo simulado")
        rel["resumo"] = resultado.situacao
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            canal = config.navegador_portal().removesuffix(".exe")
            ctx = pw.chromium.launch_persistent_context(tmp, channel=canal, headless=True, chromium_sandbox=True)
            rel["navegador"] = ctx.pages[0].evaluate("navigator.userAgent")
            ctx.close()
        from . import sefaz_ws, ui  # noqa: F401 - confirma que foram empacotados
        import truststore
        truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        rel["ok"] = True
    except Exception as e:  # noqa: BLE001
        rel["ok"] = False
        rel["erro"] = repr(e)
    (config.pasta_dados() / "autoteste.json").write_text(json.dumps(rel, indent=2), encoding="utf-8")
    return 0 if rel["ok"] else 1
