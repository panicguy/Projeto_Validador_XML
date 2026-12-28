"""Consulta pela interface de acessibilidade do navegador instalado no Windows."""
import ctypes
from ctypes import wintypes
import os
import re
import time
import sys
from urllib.parse import urlsplit

import comtypes
from comtypes import client

if not getattr(sys, "frozen", False):
    client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as u

from .config import navegador_portal
from .portal import CAMPO, URL, Interrompido, erro_de_leitura, interpretar, mensagem_de_erro, _sem_acento


def _janelas():
    """Identifica janelas de primeiro nível, sem ler as abas abertas."""
    vistas = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def registrar(hwnd, _):
        classe = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(hwnd, classe, len(classe))
        if classe.value == "Chrome_WidgetWin_1":
            vistas.add(hwnd)
        return True

    ctypes.windll.user32.EnumWindows(registrar, 0)
    return vistas


def _padrao(elemento, codigo, interface):
    padrao = elemento.GetCurrentPattern(codigo)
    return padrao.QueryInterface(interface) if padrao else None


def _valor(elemento):
    padrao = _padrao(elemento, u.UIA_ValuePatternId, u.IUIAutomationValuePattern)
    return padrao.CurrentValue if padrao else ""


def _clicar(elemento):
    acao = _padrao(elemento, u.UIA_InvokePatternId, u.IUIAutomationInvokePattern)
    if not acao:
        raise Interrompido("O navegador não disponibilizou o botão de consulta.")
    acao.Invoke()


def _portal_oficial(url):
    endereco = urlsplit(url)
    return (endereco.scheme == "https" and endereco.hostname in
            {"www.nfe.fazenda.gov.br", "nfe.fazenda.gov.br"}
            and endereco.path.lower().startswith("/portal/"))


class ChromeHabitual:
    def __init__(self, espera_min, interrompido, evento):
        self.executavel = navegador_portal()
        self.navegador = "Microsoft Edge" if self.executavel == "msedge.exe" else "Google Chrome"
        self.fonte = f"Portal ({self.navegador})"
        self.espera = espera_min * 60
        self.interrompido = interrompido
        self.evento = evento
        self.janela = None
        self.anteriores = set()
        self.primeira = True
        comtypes.CoInitialize()
        try:
            self.uia = client.CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
        except Exception:
            comtypes.CoUninitialize()
            raise

    def _primeiro(self, raiz, propriedade, valor):
        condicao = self.uia.CreatePropertyCondition(propriedade, valor)
        return raiz.FindFirst(u.TreeScope_Descendants, condicao)

    def _documento(self):
        # Só acompanha a janela aberta pelo próprio lote, no domínio da NF-e.
        candidatas = [self.janela] if self.janela else _janelas() - self.anteriores
        for hwnd in candidatas:
            if not ctypes.windll.user32.IsWindow(hwnd):
                if self.janela:
                    raise Interrompido("Janela do navegador fechada. Retome com Iniciar.")
                continue
            titulo = ctypes.create_unicode_buffer(512)
            ctypes.windll.user32.GetWindowTextW(hwnd, titulo, len(titulo))
            if self.navegador not in titulo.value:
                continue
            raiz = self.uia.ElementFromHandle(hwnd)
            doc = self._primeiro(raiz, u.UIA_ControlTypePropertyId, u.UIA_DocumentControlTypeId)
            if doc and _portal_oficial(_valor(doc)):
                self.janela = hwnd
                return doc
        return None

    def _campo(self, doc):
        campo = self._primeiro(doc, u.UIA_AutomationIdPropertyId, CAMPO[1:])
        if campo:
            return campo
        # Algumas versões do portal mudam o prefixo ASP.NET do campo.
        condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_EditControlTypeId)
        itens = doc.FindAll(u.TreeScope_Descendants, condicao)
        for i in range(itens.Length):
            item = itens.GetElement(i)
            if item.CurrentAutomationId.lower().endswith("txtchaveacessoresumo"):
                return item
        return None

    def _botao(self, doc, nome):
        for tipo in (u.UIA_ButtonControlTypeId, u.UIA_HyperlinkControlTypeId):
            condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, tipo)
            itens = doc.FindAll(u.TreeScope_Descendants, condicao)
            for i in range(itens.Length):
                item = itens.GetElement(i)
                if _sem_acento(item.CurrentName).strip() == nome and item.CurrentIsEnabled:
                    return item
        return None

    def _confirmado(self, doc):
        # Somente leitura do estado acessível da caixa. A pessoa faz o desafio.
        condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_CheckBoxControlTypeId)
        caixas = doc.FindAll(u.TreeScope_Descendants, condicao)
        for i in range(caixas.Length):
            caixa = caixas.GetElement(i)
            if not re.search(r"SOU (?:UM )?HUMANO|NAO SOU (?:UM )?ROBO|I AM HUMAN|I'M NOT A ROBOT|HCAPTCHA",
                             _sem_acento(caixa.CurrentName)):
                continue
            estado = _padrao(caixa, u.UIA_TogglePatternId, u.IUIAutomationTogglePattern)
            if estado:
                return estado.CurrentToggleState == u.ToggleState_On
            return "checked=true" in caixa.CurrentAriaProperties.split(";")
        return False

    def _texto(self, doc):
        leitura = _padrao(doc, u.UIA_TextPatternId, u.IUIAutomationTextPattern)
        return leitura.DocumentRange.GetText(-1) if leitura else ""

    def consultar(self, chave):
        voltar = not self.primeira
        if self.interrompido():
            raise Interrompido("Cancelado")
        if self.primeira:
            self.anteriores = _janelas()
            # Solicita a árvore de acessibilidade do conteúdo desde a abertura.
            os.startfile(self.executavel, arguments="--new-window --force-renderer-accessibility " + URL)
            self.primeira = False
        limite = time.monotonic() + 45
        preenchida = enviada = recuperou = False
        base = set()
        desde = None
        while time.monotonic() < limite:
            if self.interrompido():
                raise Interrompido("Cancelado")
            time.sleep(0.35)
            try:
                doc = self._documento()
                if not doc:
                    continue
                campo = self._campo(doc)
                if voltar:
                    if not campo:
                        nova = self._botao(doc, "NOVA CONSULTA")
                        if not nova:
                            nova = self._botao(doc, "CONSULTAR NF-E")
                        if not nova or self.interrompido():
                            continue
                        _clicar(nova)
                        voltar = False
                        continue
                    voltar = False
                if campo and not enviada:
                    valor = _padrao(campo, u.UIA_ValuePatternId, u.IUIAutomationValuePattern)
                    if not valor or valor.CurrentIsReadOnly:
                        continue
                    if not preenchida or not valor.CurrentValue:
                        valor.SetValue(chave)
                        for _ in range(10):
                            time.sleep(0.1)
                            if valor.CurrentValue or self.interrompido():
                                break
                        if re.sub(r"\D", "", valor.CurrentValue) != chave:
                            raise Interrompido("O navegador não confirmou os 44 dígitos da chave.")
                        base = set(self._texto(doc).splitlines())
                        preenchida = True
                        limite = time.monotonic() + self.espera
                        self.evento("captcha", chave)
                        continue
                    if re.sub(r"\D", "", valor.CurrentValue) != chave:
                        raise Interrompido("O campo foi alterado. A consulta não foi enviada.")
                    if not self._confirmado(doc):
                        continue
                    continuar = self._botao(doc, "CONTINUAR")
                    if (continuar and not self.interrompido() and _portal_oficial(_valor(doc))
                            and re.sub(r"\D", "", valor.CurrentValue) == chave):
                        enviada = True
                        limite = time.monotonic() + 60
                        self.evento("enviando", chave)
                        _clicar(continuar)
                    continue

                texto = self._texto(doc)
                if not enviada:
                    if not recuperou and "Página Principal" in texto:
                        link = self._botao(doc, "CONSULTAR NF-E")
                        if link:
                            recuperou = True
                            _clicar(link)
                    continue
                novas = "\n".join(l for l in texto.splitlines() if l.strip() and l not in base)
                resultado = interpretar(texto, chave) or mensagem_de_erro(novas)
                if resultado:
                    return resultado
                if campo and re.search(r"FALHA NA VALIDACAO DO CAPTCHA|CAPTCHA INVALIDO", _sem_acento(novas)):
                    raise Interrompido("O portal recusou o captcha. A chave permanece pendente.")
                if (not campo and not recuperou and "Página Principal" in texto
                        and "Serviços mais Acessados" in texto):
                    link = self._botao(doc, "CONSULTAR NF-E")
                    if link:
                        recuperou = True
                        enviada = preenchida = False
                        limite = time.monotonic() + 45
                        _clicar(link)
                        continue
                if not campo and texto.strip():
                    desde = desde or time.monotonic()
                    if time.monotonic() - desde > 8:
                        return erro_de_leitura(texto, chave)
            except comtypes.COMError:
                # Durante a navegação os controles do documento anterior são descartados.
                continue
        if voltar:
            raise Interrompido("O resultado foi salvo, mas o botão Nova Consulta não apareceu.")
        if enviada:
            raise Interrompido("O portal não confirmou a consulta a tempo. A chave permanece pendente.")
        if preenchida:
            raise Interrompido("O navegador não indicou a confirmação do captcha dentro do prazo.")
        raise Interrompido("O formulário de consulta não apareceu na nova janela do navegador.")

    def fechar(self):
        self.uia = None
        comtypes.CoUninitialize()
