import os
import time

import pytest

from validador import config, status
from validador.status import Resultado
from tests.test_validador import chave


def test_script_apos_resultados_do_portal(monkeypatch, tmp_path):
    monkeypatch.setenv("VALIDADOR_BASE", str(tmp_path))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from validador import ui
    app = ui.QApplication.instance() or ui.QApplication([])
    janela = ui.Janela()
    aba = janela.scripts
    try:
        app.processEvents()
        lista = [chave(1), chave(2)]
        janela.abrir_lote(janela.banco.importar("local.xlsx", "teste", lista))
        arquivo = tmp_path / "resumo.py"
        arquivo.write_text("print(len(notas), notas[0]['status'])", encoding="utf8")
        aba.adicionar(arquivo)
        assert aba.saida.toPlainText() == "" and not aba.automatico.isChecked()
        assert (config.pasta_dados() / "scripts" / arquivo.name).exists()
        assert not aba.previa.toPlainText().startswith("#")

        def aguardar():
            prazo = time.monotonic() + 35
            while aba.ativa:
                app.processEvents()
                time.sleep(0.02)
                assert time.monotonic() < prazo, "O processo Python não encerrou"

        aba.executar.click()
        aguardar()
        assert "2 " + status.PENDENTE in aba.saida.toPlainText()
        aba.automatico.setChecked(True)
        for c, st in zip(lista, (status.VALIDA, status.CANCELADA)):
            janela.banco.gravar(c, Resultado(st), "Portal simulado")
            janela.ao_evento("resultado", c)
        aguardar()
        texto = aba.saida.toPlainText()
        assert texto.index("1 " + status.VALIDA) < texto.index("1 " + status.CANCELADA)
        assert janela.banco.nota(lista[0])["status"] == status.VALIDA
        aba.lista.setCurrentIndex(0)
        assert not aba.automatico.isChecked()
    finally:
        janela.sair()
        janela.banco.fechar()
