import time

import pytest

from validador import scripts, status


def test_script_de_relatorio(tmp_path):
    caminho = tmp_path / "relatório.py"
    caminho.write_text("print(sum(n.get('valor') or 0 for n in notas))", encoding="utf-8-sig")
    codigo = scripts.ler(caminho)
    linhas = [{"status": status.VALIDA, "valor": 42.5, "segredo": "ignorar"},
              {"status": status.PENDENTE}]
    notas = scripts.copiar_notas(linhas)
    assert "segredo" not in notas[0]
    assert scripts.analisar(codigo, notas) == "42.5"
    assert "Notas recebidas: 2" in scripts.analisar(scripts.EXEMPLO, notas)
    scripts.analisar('notas[0]["status"] = "novo"', notas)
    assert linhas[0]["status"] == status.VALIDA


@pytest.mark.parametrize("codigo", [
    "import os", "from selenium import webdriver", "open('x')", "eval('1')",
    "print(notas.__class__)", "while True: pass", "print(2 ** 1000000)",
])
def test_recusa_recursos_externos(codigo):
    with pytest.raises(ValueError, match="Linha"):
        scripts.compilar(codigo)


def test_erro_de_sintaxe_e_saida_limitada():
    with pytest.raises(SyntaxError):
        scripts.compilar("for n in notas")
    with pytest.raises(ValueError, match="Saída"):
        scripts.analisar('print("a" * 67000)', [])


def test_processo_de_script():
    execucao = scripts.Execucao("print(notas[0]['status'])", [{"status": status.PENDENTE}])
    try:
        while (resultado := execucao.consultar()) is None:
            time.sleep(0.05)
        assert resultado == (True, status.PENDENTE)
    finally:
        execucao.fechar()
