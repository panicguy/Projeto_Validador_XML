import sys
import time
from pathlib import Path

import pytest


@pytest.fixture
def programas(tmp_path, monkeypatch):
    monkeypatch.setenv("VALIDADOR_BASE", str(tmp_path))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from validador.programas import Programas
    app = QApplication.instance() or QApplication([])
    tela = Programas()
    tela.python.setText(sys.executable)
    yield tela
    tela.cancelar()
    tela.close()
    app.processEvents()


def aguardar(condicao):
    from PySide6.QtWidgets import QApplication
    limite = time.monotonic() + 10
    while not condicao():
        QApplication.processEvents()
        time.sleep(0.015)
        assert time.monotonic() < limite


def test_python_completo(programas, tmp_path):
    pasta = tmp_path / "minha pasta á"
    pasta.mkdir()
    (pasta / "vizinho.py").write_text("def somar(a,b): return a+b", encoding="utf8")
    arquivo = pasta / "programa real.py"
    arquivo.write_text(
        "from pathlib import Path\nimport sys, vizinho\n"
        "if __name__ == '__main__':\n"
        "    print('Nome?', flush=True)\n"
        "    print(input(), sys.argv[1], vizinho.somar(20,22))\n"
        "    Path('saida.txt').write_text('ok')\n", encoding="utf8")
    programas.adicionar(arquivo)
    assert not programas.rodando() and not (pasta / "saida.txt").exists()
    programas.parametros.setText('"com espaço"')
    programas.executar.click()
    aguardar(lambda: "Nome?" in programas.saida.toPlainText())
    programas.entrada.setText("João")
    programas.envio.click()
    aguardar(lambda: not programas.rodando())
    assert "João com espaço 42" in programas.saida.toPlainText()
    assert (pasta / "saida.txt").read_text() == "ok"
    assert "código 0" in programas.info.text()
    programas.excluir()
    assert arquivo.is_file()


def test_erro_programa_e_cancelamento(programas, tmp_path):
    arquivo = tmp_path / "demorado.py"
    arquivo.write_text("raise ValueError('erro visível')", encoding="utf8")
    programas.adicionar(arquivo)
    programas.rodar()
    aguardar(lambda: not programas.rodando())
    assert "ValueError: erro visível" in programas.saida.toPlainText()
    arquivo.write_text("import time; print('início'); time.sleep(90)", encoding="utf8")
    programas.rodar()
    aguardar(lambda: "início" in programas.saida.toPlainText())
    programas.parar.click()
    assert not programas.rodando()
    assert "interrompido" in programas.info.text()


def test_arquivo_grande_nao_trunca(programas, tmp_path):
    arq = tmp_path / "grande.py"
    arq.write_text("#" + "a" * 101000 + "\nprint(42)", encoding="utf8")
    programas.adicionar(arq)
    programas.rodar()
    aguardar(lambda: not programas.rodando())
    assert "42" in programas.saida.toPlainText()
