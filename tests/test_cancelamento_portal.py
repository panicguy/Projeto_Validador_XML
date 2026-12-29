"""Respostas com aviso separado do HTML. Somente dados e páginas fictícias."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from validador import chrome_habitual as chrome, portal, status
from tests.test_validador import chave, pagina_resultado

MENSAGEM = "Nota fiscal eletrônica cancelada pelo emitente."


def dados(c):
    partes = (0, 2, 6, 20, 22, 25, 34, 43, 44)
    grupos = " ".join(c[a:b] for a, b in zip(partes, partes[1:]))
    return ("Dados Gerais\nChave de Acesso\n" + grupos +
            "\nDados da NF-e: " + c + "\nData de Emissão\n07/01/2026 12:00:00-03:00"
            "\nValor Total da Nota Fiscal\n69,000\n")


def resumo_cancelado(ch):
    # Estrutura da consulta resumida: a chave aparece só uma vez e pode ser
    # repartida pela acessibilidade do Chrome entre três elementos de texto.
    grupos = (0, 2, 6, 20, 22, 25, 34, 43, 44)
    formatada = "-".join(ch[a:b] for a, b in zip(grupos, grupos[1:]))
    return ("NF-e Autorizadas\nConsultar NF-e\nNova ConsultaConsulta Completa*Download do documento*\n"
            "NOTA FISCAL ELETRÔNICA CANCELADA\nDados da NFe\nChave de acesso\n"
            + formatada[:8] + "\n" + formatada[8:22] + "\n" + formatada[22:] +
            "\nNúmero\n123\nVersão XML\n4.00\nEventos e Serviços\nEvento\nProtocolo\nData autorização\nData Inclusão AN\n"
            "Autorização de Uso\n135260000000001\n07/01/2026 às 10:00:00-03:00\n"
            "Cancelamento pelo emitente\n135260000000002\n07/01/2026 às 11:00:00-03:00\n")


def test_resumo_real_sem_alerta_confere_chave_e_prevalece_sobre_autorizacao():
    c = chave()
    texto = resumo_cancelado(c)
    for trecho in (texto, texto.split("Eventos e Serviços")[0],
                   texto.replace("NOTA FISCAL ELETRÔNICA CANCELADA", "")):
        r = portal.interpretar(trecho, c)
        assert r and r.status == status.CANCELADA and r.situacao == "CANCELADA"
        assert portal.interpretar(trecho, chave(2)) is None
    assert portal.interpretar(texto, c).motivo == MENSAGEM
    assert portal.interpretar(texto, c).protocolo == "135260000000001"


@pytest.mark.parametrize("aviso", ["Pedido de cancelamento pelo emitente", "Cancelamento pelo emitente rejeitado",
                                  "NF-e não cancelada", "Nota fiscal eletrônica cancelada?"])
def test_rotulo_ambiguo_nao_cancela_nota(aviso):
    texto = resumo_cancelado(chave()).replace("NOTA FISCAL ELETRÔNICA CANCELADA", aviso)
    texto = texto.replace("Cancelamento pelo emitente\n135260000000002", aviso + "\n135260000000002")
    r = portal.interpretar(texto, chave())
    assert not r or r.status != status.CANCELADA


def test_aviso_do_emitente_exige_chave_e_prevalece_sobre_autorizacao():
    c = chave()
    assert portal.interpretar(dados(c), c) is None
    assert portal.interpretar(dados(chave(2)), c, MENSAGEM) is None
    assert portal.interpretar("", c, MENSAGEM) is None
    r = portal.interpretar(dados(c), c, MENSAGEM)
    assert (r.status, r.situacao, r.motivo) == (status.CANCELADA, "CANCELADA", MENSAGEM)
    assert (r.valor, r.data_emissao, r.protocolo) == (69, "07/01/2026", "")
    anterior = pagina_resultado(c)
    assert portal.interpretar(anterior, c, MENSAGEM).status == status.CANCELADA
    assert portal.interpretar(anterior, c).status == status.VALIDA
    assert portal.interpretar(dados(c) + "\n" + MENSAGEM, c).status == status.CANCELADA


@pytest.mark.parametrize("texto", [
    "Nota fiscal eletrônica não cancelada pelo emitente.",
    "Como saber se a nota fiscal eletrônica foi cancelada pelo emitente?",
    "Solicitação de cancelamento rejeitada.", "Captcha inválido",
])
def test_aviso_nao_conclusivo(texto):
    assert not portal.aviso_cancelamento(texto)
    assert portal.interpretar(dados(chave()), chave(), texto) is None


def test_chrome_fecha_somente_ok_do_aviso_fiscal(monkeypatch):
    c = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    c.janela = 99
    c.interrompido = lambda: False
    c.uia = Mock()
    ok = SimpleNamespace(CurrentControlType=chrome.u.UIA_ButtonControlTypeId, CurrentIsEnabled=True)
    c._primeiro = lambda *_: ok
    caixa = Mock(CurrentName="www.nfe.fazenda.gov.br diz", CurrentControlType=chrome.u.UIA_WindowControlTypeId,
                 CurrentAriaRole="alertdialog", CurrentClassName="JavaScriptTabModalDialogView")
    c.uia.ControlViewWalker.GetParentElement.return_value = caixa
    c.uia.CompareElements.return_value = False
    texto = SimpleNamespace(CurrentName=MENSAGEM)
    itens = caixa.FindAll.return_value
    itens.Length = 1
    itens.GetElement.return_value = texto
    cliques = []
    monkeypatch.setattr(chrome, "_clicar", cliques.append)
    monkeypatch.setattr(chrome, "_valor", lambda doc: doc)
    raiz = c.uia.ElementFromHandle(99)
    raiz.FindAll.return_value.Length = 0
    raiz.CurrentName = "Portal da Nota Fiscal Eletrônica - Google Chrome"
    c._raizes_alerta = lambda: [raiz]
    assert not c._aviso_cancelada("https://exemplo.org/portal/")
    texto.CurrentName = "Falha na validação do captcha."
    assert not c._aviso_cancelada(portal.URL)
    texto.CurrentName = MENSAGEM
    caixa.CurrentControlType = chrome.u.UIA_DocumentControlTypeId
    assert not c._aviso_cancelada(portal.URL)
    assert not cliques
    caixa.CurrentControlType = chrome.u.UIA_WindowControlTypeId
    assert c._aviso_cancelada(portal.URL) == MENSAGEM
    assert cliques == [ok]


def test_alerta_em_resumo_e_proxima_consulta_sem_alerta(tmp_path):
    c, outra = chave(), chave(2)
    form = f'<meta charset=utf-8><input id="{portal.CAMPO[1:]}">'
    leitor = portal.ConsultorPortal(tmp_path / "perfil", tmp_path / "diag", 0.2, headless=True)
    try:
        leitor._abrir()
        pagina = leitor._pagina
        pagina.route("**/*", lambda r: r.fulfill(content_type="text/html", body=form))

        def simular(ch):
            pagina.evaluate("""([texto, aviso]) => {
                document.body.innerText = texto;
                if (aviso) alert(aviso);
            }""", [dados(c) if ch == c else pagina_resultado(outra), MENSAGEM if ch == c else ""])

        leitor.aguardando = simular
        assert leitor.consultar(c).status == status.CANCELADA
        assert leitor.consultar(outra).status == status.VALIDA
    finally:
        leitor.fechar()


@pytest.mark.parametrize("ambiente", ["alerta", "faixa", "controles", "troca_documento"])
def test_chrome_lote_com_cancelamento_e_outra_nota(monkeypatch, ambiente):
    """O Chrome pode ocultar o documento enquanto o alerta de resumo está aberto."""
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.primeira = True
    leitor.janela = 99
    leitor.interrompido = lambda: False
    leitor.executavel = "chrome.exe"
    leitor.espera = 20
    leitor.evento = Mock()
    c, outra = chave(), chave(2)
    estado = {"tela": "form", "chave": "", "envios": 0, "avisos": 0}

    def navegar(botao):
        if botao == "CONTINUAR":
            estado["envios"] += 1
            estado["tela"] = "alerta" if estado["chave"] == c and ambiente in {"alerta", "troca_documento"} else "resumo"
        elif botao == "NOVA CONSULTA":
            estado["tela"] = "form"
            estado["chave"] = ""
        else:
            raise AssertionError(botao)

    def alerta(doc):
        if estado["tela"] == "alerta":
            assert not doc
            estado["avisos"] += 1
            estado["tela"] = "resumo"
            return MENSAGEM
        return ""

    class Campo:
        CurrentIsReadOnly = False

        def SetValue(self, valor):
            estado["chave"] = valor

        @property
        def CurrentValue(self):
            return estado["chave"]

    campo = Campo()
    monkeypatch.setattr(chrome.os, "startfile", lambda *a, **kw: None)
    monkeypatch.setattr(chrome, "_janelas", lambda: set())
    monkeypatch.setattr(chrome, "_valor", lambda doc: portal.URL)
    monkeypatch.setattr(chrome, "_padrao", lambda *a: campo)
    monkeypatch.setattr(chrome, "_clicar", navegar)
    monkeypatch.setattr(chrome.time, "sleep", lambda _: None)
    def documento():
        if estado["tela"] == "alerta" and ambiente == "troca_documento":
            raise chrome.comtypes.COMError(-2147220991, "Controle indisponível", (None, None, None, 0, None))
        return None if estado["tela"] == "alerta" else "doc"

    leitor._documento = documento
    leitor._campo = lambda doc: campo if estado["tela"] == "form" else None
    leitor._botao = lambda doc, nome: nome
    leitor._confirmado = lambda doc: True
    leitor._aviso_cancelada = alerta
    def ler(doc):
        if estado["tela"] == "form":
            return ""
        if estado["chave"] != c:
            return pagina_resultado(outra)
        if ambiente == "controles":
            return ""
        return resumo_cancelado(c) if ambiente == "faixa" else dados(c)

    leitor._texto = ler
    leitor._resumo_acessivel = lambda doc: resumo_cancelado(c)
    assert leitor.consultar(c).status == status.CANCELADA
    assert leitor.consultar(outra).status == status.VALIDA
    assert estado["envios"] == 2
    assert estado["avisos"] == int(ambiente in {"alerta", "troca_documento"})

def test_alerta_nativo_real_com_documento_oculto(monkeypatch):
    """Árvore observada: janela do lote > painel > janela da origem > painéis > OK."""
    u = chrome.u
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.janela = 123
    leitor.interrompido = lambda: False
    leitor.uia = Mock()
    leitor.uia.CompareElements.side_effect = lambda a,b: a is b
    class Controles(list):
        Length = property(len)
        GetElement = list.__getitem__

    def item(tipo, nome, filhos=()):
        return SimpleNamespace(CurrentControlType=tipo, CurrentName=nome, CurrentIsEnabled=True,
                               FindAll=lambda *_: Controles(filhos), CurrentClassName="", CurrentAriaRole="")

    origem = "www.nfe.fazenda.gov.br diz"
    ok = item(u.UIA_ButtonControlTypeId, "OK")
    msg = item(u.UIA_TextControlTypeId, MENSAGEM)
    titulo = item(u.UIA_TextControlTypeId, origem)
    caixa = item(u.UIA_WindowControlTypeId, origem, [titulo, msg])
    raiz = item(u.UIA_WindowControlTypeId, "Portal da Nota Fiscal Eletrônica - Google Chrome", [caixa])
    leitor._raizes_alerta = lambda: [raiz]
    # Um botão OK alheio na raiz não pode esconder o OK da caixa fiscal.
    outro = item(u.UIA_ButtonControlTypeId, "OK")
    leitor._primeiro = lambda elemento, *_: ok if elemento is caixa else outro
    def subir(elemento):
        if elemento is outro:
            return raiz
        if elemento is ok:
            return painel
        return caixa
    painel = item(u.UIA_PaneControlTypeId, "")
    leitor.uia.ControlViewWalker.GetParentElement.side_effect = subir
    clicks = []
    monkeypatch.setattr(chrome, "_clicar", clicks.append)
    caixa.CurrentName = titulo.CurrentName = "www.nfe.fazenda.gov.br.exemplo.org diz"
    assert leitor._aviso_cancelada(None) == ""
    caixa.CurrentName = titulo.CurrentName = origem
    msg.CurrentName = "Documento cancelado?"
    assert leitor._aviso_cancelada(None) == ""
    msg.CurrentName = MENSAGEM
    assert leitor._aviso_cancelada(None) == MENSAGEM
    assert clicks == [ok]


def test_dialogo_em_envio_bloqueado_tem_leitor_independente(monkeypatch):
    """Reproduz a espera circular: o envio só termina quando alguém confirma o aviso."""
    import threading
    principal = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    principal.janela = 123
    principal.evento = Mock()
    principal.interrompido = lambda: False
    confirmacao = threading.Event()
    secundario = Mock()
    secundario._aviso_cancelada.side_effect = lambda doc: (confirmacao.set() or MENSAGEM)
    monkeypatch.setattr(chrome, "ChromeHabitual", lambda *args: secundario)
    def simular_envio(_):
        assert confirmacao.wait(4), "O leitor do aviso ficou preso no envio."
    monkeypatch.setattr(chrome, "_clicar", simular_envio)
    assert principal._enviar_com_vigia("CONTINUAR") == MENSAGEM
    assert secundario.janela == principal.janela
    secundario._aviso_cancelada.assert_called_once_with(None)
    secundario.fechar.assert_called_once()


def test_ok_usa_acao_padrao_legada_apenas_depois_de_conferir(monkeypatch):
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.interrompido = lambda: False
    doc = object()
    ok = SimpleNamespace(CurrentControlType=chrome.u.UIA_ButtonControlTypeId, CurrentIsEnabled=True)
    legado = Mock()
    def padrao(ctrl, codigo, interface):
        assert ctrl is ok
        return legado if codigo == chrome.u.UIA_LegacyIAccessiblePatternId else None
    monkeypatch.setattr(chrome, "_padrao", padrao)
    leitor._dialogo_cancelada = lambda *_: False
    assert not leitor._confirmar_aviso(ok, doc)
    legado.DoDefaultAction.assert_not_called()
    leitor._dialogo_cancelada = lambda *_: True
    assert leitor._confirmar_aviso(ok, doc)
    legado.DoDefaultAction.assert_called_once()

def test_layout_comunicado_pelo_chrome_apos_ok():
    # Mantém apenas a disposição dos rótulos observados, sem dados fiscais reais.
    c = chave()
    resposta = ("Nova ConsultaDownload do documento*\nDados Gerais\nChave de Acesso\n"
                + " ".join(c[i:i+4] for i in range(0, 44, 4)) +
                "\nSituação Atual: CANCELADA (Ambiente de autorização: produção)\n"
                "Eventos da NF-e\nEvento\nProtocolo\nData autorização\nData Inclusão AN\n"
                "Autorização de Uso\n135260000000001\n07/01/2026 às 10:00:00-03:00\n"
                "07/01/2026 às 10:00:00\nCancelamento pelo emitente (Órgão Autor: SP)\n"
                "135260000000002\n07/01/2026 às 11:00:00-03:00\n07/01/2026 às 11:00:00")
    r = portal.interpretar(resposta, c, MENSAGEM)
    assert (r.status, r.situacao, r.motivo) == (status.CANCELADA, "CANCELADA", MENSAGEM)
    assert not portal.interpretar(resposta, chave(2), MENSAGEM)
    evento = resposta.replace("Situação Atual: CANCELADA (Ambiente de autorização: produção)", "")
    assert portal.interpretar(evento, c).status == status.CANCELADA


def test_alerta_nao_confirma_origem_falsa_ou_janela_cancelada(monkeypatch):
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.janela = 99
    leitor.interrompido = lambda: False
    leitor.uia = Mock()
    leitor._raizes_alerta = Mock(return_value=[])
    monkeypatch.setattr(chrome, "_valor", lambda doc: doc)
    assert not leitor._aviso_cancelada("https://www.nfe.fazenda.gov.br.falso.invalid/portal/")
    leitor.interrompido = lambda: True
    assert not leitor._aviso_cancelada(None)
    leitor._raizes_alerta.assert_not_called()


def test_clicar_sem_acesso_ao_documento_nao_aguarda_leitura_do_chrome(monkeypatch):
    atual = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    atual.primeira = False
    atual.interrompido = lambda: False
    atual.executavel = "chrome.exe"
    atual.janela = 27
    atual.evento = Mock()
    ordem = []

    def fechar_alerta(doc):
        assert doc is None
        if ordem:
            return ""
        ordem.append("OK")
        return MENSAGEM

    def doc_bloqueado():
        assert ordem == ["OK"]
        raise portal.Interrompido("Teste local finalizado")

    atual._documento = doc_bloqueado
    atual._aviso_cancelada = fechar_alerta
    monkeypatch.setattr(chrome.time, "sleep", lambda _: None)
    with pytest.raises(portal.Interrompido, match="Teste local finalizado"):
        atual.consultar(chave())
    assert ordem == ["OK"]
