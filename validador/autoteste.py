"""Verificação sem consultas: usada para conferir o executável.
Lê a planilha, valida as chaves e abre o navegador numa página em branco."""
import json
import ssl
import tempfile
from pathlib import Path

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
        cancelada = interpretar("NOTA FISCAL ELETRÔNICA CANCELADA\nDados Gerais\n" + resposta, chave)
        if not cancelada or cancelada.status != status.CANCELADA:
            raise ValueError("Cancelamento não reconhecido na consulta resumida.")
        rel["cancelamento_resumo"] = cancelada.situacao
        detalhes = (resposta + "\nSituação Atual: CANCELADA (Ambiente de autorização: produção)"
                    "\nCancelamento pelo emitente (Órgão Autor: SP)\n135260000000002")
        fiscal = interpretar(detalhes, chave)
        if not fiscal or fiscal.status != status.CANCELADA or interpretar(detalhes, "1" * 44):
            raise ValueError("Falha ao conferir cancelamento e chave depois do aviso.")
        rel["cancelamento_detalhado"] = fiscal.situacao
        from .scripts import Execucao
        import time
        teste = Execucao("print(len(notas))", [{"status": status.VALIDA}])
        try:
            while (retorno := teste.consultar()) is None:
                time.sleep(0.05)
            if retorno != (True, "1"):
                raise RuntimeError("Falha no processamento local de scripts: " + retorno[1])
            rel["scripts_python"] = True
        finally:
            teste.fechar()
        from .programas import argumentos_python, python_portatil
        import sys
        if getattr(sys, "frozen", False):
            from PySide6.QtCore import QProcess
            with tempfile.TemporaryDirectory() as tmp:
                pasta = Path(tmp)
                exemplo = pasta / "programa teste.py"
                (pasta / "calculo.py").write_text("def dobro(x): return x * 2", encoding="utf8")
                exemplo.write_text("import calculo, sys; print(calculo.dobro(int(sys.argv[1])))", encoding="utf8")
                python = python_portatil()
                filho = QProcess()
                filho.setWorkingDirectory(tmp)
                filho.start(str(python), argumentos_python(python, exemplo, "21"))
                if not filho.waitForFinished(30000) or filho.exitCode() or bytes(filho.readAllStandardOutput()).strip() != b"42":
                    raise RuntimeError("Falha no interpretador incorporado: " + filho.errorString()
                                       + bytes(filho.readAllStandardError()).decode("utf-8", "replace")[:300])
                rel["python_portatil"] = True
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
