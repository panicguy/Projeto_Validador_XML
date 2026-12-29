"""Prazo do painel de imagens em páginas fictícias, sem consultar a SEFAZ."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from validador import chrome_habitual as chrome, portal


def test_dez_segundos_por_abertura(monkeypatch):
    relogio = Mock(return_value=0)
    monkeypatch.setattr(portal, "time", SimpleNamespace(monotonic=relogio))
    prazo = portal.PrazoImagens()
    assert not prazo.venceu(False)
    relogio.return_value = 120
    assert not prazo.venceu(True)
    relogio.return_value = 129.99
    assert not prazo.venceu(True)
    relogio.return_value = 130
    assert prazo.venceu(True)
    relogio.return_value = 150
    assert not prazo.venceu(True)
    assert not prazo.venceu(False)
    assert not prazo.venceu(True)
    relogio.return_value = 158
    assert not prazo.venceu(False)
    assert not prazo.venceu(True)
    relogio.return_value = 168
    assert prazo.venceu(True)


@pytest.mark.parametrize("caso", ["aberta", "resolvida", "coberta", "outra_janela",
                                  "sumiu", "outra_chave", "cancelada", "outro_site"])
def test_chrome_so_clica_no_rotulo_seguro_do_lote(monkeypatch, caso):
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.janela = 42
    leitor.interrompido = lambda: caso == "cancelada"
    leitor.uia = Mock()
    painel = SimpleNamespace(left=300, top=100, right=700, bottom=690)
    leitor._painel_imagens = Mock(side_effect=[painel, painel, None if caso == "sumiu" else painel])
    leitor._confirmado = lambda doc: caso == "resolvida"
    win = Mock()
    win.GetForegroundWindow.return_value = 43 if caso == "outra_janela" else 42
    win.GetAsyncKeyState.return_value = 0
    monkeypatch.setattr(chrome, "ctypes", SimpleNamespace(windll=SimpleNamespace(user32=win), byref=lambda x: x))
    monkeypatch.setattr(chrome, "_valor", lambda doc: "https://example.invalid/" if caso == "outro_site" else portal.URL)
    rotulo = SimpleNamespace(CurrentName="Chave de Acesso da NF-e", CurrentIsOffscreen=False,
                             CurrentBoundingRectangle=SimpleNamespace(left=200, top=200, right=340, bottom=220))
    doc = Mock()
    doc.FindAll.return_value = SimpleNamespace(Length=1, GetElement=lambda _: rotulo)
    leitor.uia.CompareElements.return_value = caso != "coberta"
    chave = "1" * 44
    campo = SimpleNamespace(CurrentValue="2" * 44 if caso == "outra_chave" else chave)
    prazo = portal.PrazoImagens()
    leitor._acompanhar_imagens(doc, campo, chave, prazo)
    win.PostMessageW.assert_not_called()
    prazo.inicio -= 10
    leitor._acompanhar_imagens(doc, campo, chave, prazo)
    if caso == "aberta":
        assert [args.args[1] for args in win.PostMessageW.call_args_list] == [0x201, 0x202]
        assert all(args.args[0] == 42 for args in win.PostMessageW.call_args_list)
    else:
        win.PostMessageW.assert_not_called()


def test_chrome_distingue_caixa_e_imagens():
    leitor = chrome.ChromeHabitual.__new__(chrome.ChromeHabitual)
    leitor.uia = Mock()
    doc = Mock()
    rect = SimpleNamespace(left=0, top=0, right=400, bottom=590)
    item = SimpleNamespace(CurrentName="Widget containing checkbox for hCaptcha security challenge",
                           CurrentIsOffscreen=False, CurrentBoundingRectangle=rect)
    doc.FindAll.return_value = SimpleNamespace(Length=1, GetElement=lambda _: item)
    assert leitor._painel_imagens(doc) is None
    item.CurrentName = "Conteúdo principal do desafio do hCaptcha"
    assert leitor._painel_imagens(doc) is rect
    item.CurrentIsOffscreen = True
    assert leitor._painel_imagens(doc) is None


def test_janela_assistida_fecha_so_painel_local(tmp_path):
    consulta = portal.ConsultorPortal(tmp_path / "perfil", tmp_path / "diag", headless=True)
    consulta._abrir()
    try:
        pagina = consulta._pagina
        pagina.route("**/*", lambda rota: rota.fulfill(content_type="text/html", body="""
            <meta charset=utf-8><span onclick="document.querySelector('#painel').hidden=true">
            Chave de Acesso da NF-e</span><br>
            <input id="ctl00_ContentPlaceHolder1_txtChaveAcessoResumo">
            <textarea name="h-captcha-response"></textarea>
            <iframe title="Widget containing checkbox for hCaptcha security challenge"></iframe>
            <iframe id="painel" title="Main content of the hCaptcha challenge"
                    style="width:400px;height:390px" hidden></iframe>
            <button onclick="document.body.textContent='enviou'">Continuar</button>"""))
        pagina.goto(portal.URL)
        chave = "1" * 44
        consulta._formulario(chave)
        consulta._enviar_se_pronto(chave)
        assert consulta._imagens.inicio is None
        painel = pagina.locator("#painel")
        painel.evaluate("e => e.hidden = false")
        consulta._enviar_se_pronto(chave)
        assert painel.is_visible()
        consulta._imagens.inicio -= 10
        consulta._enviar_se_pronto(chave)
        assert not painel.is_visible()
        assert pagina.input_value(portal.CAMPO) == chave and not consulta._enviado
    finally:
        consulta.fechar()
