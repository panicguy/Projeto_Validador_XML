"""Consulta pela interface de acessibilidade do navegador instalado no Windows."""
import ctypes
from ctypes import wintypes
import os
import re
import time
import sys
import threading

import comtypes
from comtypes import client

if not getattr(sys, "frozen", False):
    client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as u

from .config import navegador_portal
from .portal import (AVISO_CANCELADA, CAMPO, URL, Interrompido, _portal_oficial, _sem_acento,
                     PrazoImagens, aviso_cancelamento, erro_de_leitura, interpretar, mensagem_de_erro)


_ORIGEM_ALERTA = re.compile(r"(?:https://)?(?:www\.)?nfe\.fazenda\.gov\.br"
                             r"(?:\s+(?:diz|says))?\s*:?", re.I)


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

    def _raizes_alerta(self):
        """O Chrome pode expor o diálogo em outra raiz pertencente à janela do lote."""
        user32 = ctypes.windll.user32
        popup = user32.GetWindow(self.janela, 6)  # GW_ENABLEDPOPUP
        if (popup and popup != self.janela and user32.IsWindowVisible(popup)
                and user32.GetWindow(popup, 4) == self.janela):  # GW_OWNER
            yield self.uia.ElementFromHandle(popup)
        yield self.uia.ElementFromHandle(self.janela)

    def _aviso_cancelada(self, doc):
        """Confirma só o diálogo fiscal nativo da janela deste lote."""
        if not self.janela or self.interrompido() or (doc and not _portal_oficial(_valor(doc))):
            return ""
        for raiz in self._raizes_alerta():
            # Árvore observada no Chrome: painel > janela "www.nfe.fazenda.gov.br diz"
            # > painéis irmãos para texto e botão. Conteúdo da aba oculto.
            try:
                caixas = self._caixas_fiscais(raiz)
                for caixa in caixas:
                    botao = self._primeiro(caixa, u.UIA_NamePropertyId, "OK")
                    if botao and self._confirmar_aviso(botao, raiz):
                        return AVISO_CANCELADA
            except comtypes.COMError:
                # O provedor pode expor a caixa antes da lista de janelas.
                pass
            # Outras versões expõem um painel em lugar da janela nativa.
            botao = self._primeiro(raiz, u.UIA_NamePropertyId, "OK")
            if botao and self._confirmar_aviso(botao, raiz):
                return AVISO_CANCELADA
        return ""

    def _caixas_fiscais(self, raiz):
        condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_WindowControlTypeId)
        janelas = raiz.FindAll(u.TreeScope_Descendants, condicao)
        for i in range(-1, janelas.Length):
            item = raiz if i == -1 else janelas.GetElement(i)
            if _ORIGEM_ALERTA.fullmatch((item.CurrentName or "").strip()):
                yield item

    def _confirmar_aviso(self, botao, raiz):
        if botao.CurrentControlType != u.UIA_ButtonControlTypeId or not botao.CurrentIsEnabled:
            return False
        if not self._dialogo_cancelada(botao, raiz) or self.interrompido():
            return False
        # A ação padrão do próprio OK também funciona no Chrome com o provedor
        # legado. Não enviamos Enter para a janela que tiver o foco.
        try:
            _clicar(botao)
        except (Interrompido, comtypes.COMError):
            if self.interrompido():
                return False
            acao = _padrao(botao, u.UIA_LegacyIAccessiblePatternId, u.IUIAutomationLegacyIAccessiblePattern)
            if not acao:
                return False
            acao.DoDefaultAction()
        return True

    def _dialogo_cancelada(self, botao, raiz):
        # Só aceitar a interface do navegador. Um OK dentro do HTML é ignorado.
        pai = self.uia.ControlViewWalker.GetParentElement(botao)
        while pai:
            tipo = pai.CurrentControlType
            if tipo == u.UIA_DocumentControlTypeId:
                return False
            titulo = (pai.CurrentName or "").strip()
            origem = _ORIGEM_ALERTA.fullmatch(titulo)
            ultimo = self.uia.CompareElements(pai, raiz)
            if origem or (not ultimo and tipo == u.UIA_WindowControlTypeId):
                condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_TextControlTypeId)
                textos = pai.FindAll(u.TreeScope_Descendants, condicao)
                nomes = [titulo] + [(textos.GetElement(i).CurrentName or "").strip() for i in range(textos.Length)]
                if not any(_ORIGEM_ALERTA.fullmatch(t) for t in nomes):
                    return False
                return any(aviso_cancelamento(t) for t in nomes)
            if ultimo:
                return False
            pai = self.uia.ControlViewWalker.GetParentElement(pai)
        return False

    def _monitorar_envio(self, janela, terminou, confirmou):
        # A chamada COM de envio pode ficar presa até o fechamento da caixa.
        # O monitor NÃO recebe a interface COM da thread principal, só o HWND
        # já identificado como janela da consulta do lote no domínio da NF-e.
        if terminou.wait(0.6):
            return

        def parou():
            return terminou.is_set() or self.interrompido()

        try:
            leitor = ChromeHabitual(1, parou, self.evento)
        except (OSError, comtypes.COMError):
            return  # O leitor principal continua tratando o aviso.
        try:
            leitor.janela = janela
            limite = time.monotonic() + 60
            while not parou() and time.monotonic() < limite:
                try:
                    if leitor._aviso_cancelada(None):
                        confirmou.set()
                        return
                except comtypes.COMError:
                    pass  # O Chrome pode recriar os elementos na navegação.
                terminou.wait(0.35)
        finally:
            leitor.fechar()

    def _enviar_com_vigia(self, continuar):
        """O vigia só dura enquanto o botão de envio ainda não retornou."""
        terminou, confirmou = threading.Event(), threading.Event()
        vigia = threading.Thread(target=self._monitorar_envio, args=(self.janela, terminou, confirmou),
                                 daemon=True, name="AvisoFiscal")
        vigia.start()
        try:
            _clicar(continuar)
        finally:
            terminou.set()
            vigia.join(timeout=1.5)
        return AVISO_CANCELADA if confirmou.is_set() else ""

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

    def _painel_imagens(self, doc):
        # O Chrome pode expor a moldura como grupo ou o documento interno
        # diretamente. A caixa "Sou humano" não é o painel de imagens.
        tipos = [self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, tipo)
                 for tipo in (u.UIA_GroupControlTypeId, u.UIA_DocumentControlTypeId,
                              u.UIA_PaneControlTypeId, u.UIA_CustomControlTypeId)]
        filtro = self.uia.CreateOrCondition(self.uia.CreateOrCondition(*tipos[:2]),
                                            self.uia.CreateOrCondition(*tipos[2:]))
        itens = doc.FindAll(u.TreeScope_Descendants, filtro)
        for i in range(itens.Length):
            item = itens.GetElement(i)
            nome = _sem_acento(item.CurrentName or "")
            if "HCAPTCHA" not in nome or re.search(r"CHECKBOX|CAIXA DE SELE", nome):
                continue
            if not re.search(r"DESAFIO|CHALLENGE|^HCAPTCHA$", nome) or item.CurrentIsOffscreen:
                continue
            r = item.CurrentBoundingRectangle
            if r.right - r.left > 200 and r.bottom - r.top > 200:
                return r
        return None

    def _acompanhar_imagens(self, doc, campo, chave, prazo):
        if not prazo.venceu(self._painel_imagens(doc) is not None):
            return
        win = ctypes.windll.user32
        if win.GetForegroundWindow() != self.janela or self.interrompido():
            return
        # Procurar o rótulo à esquerda na página do lote. O teste de hit
        # impede atingir o iframe, outro controle ou uma janela sobreposta.
        condicao = self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_TextControlTypeId)
        textos = doc.FindAll(u.TreeScope_Descendants, condicao)
        for i in range(textos.Length):
            rotulo = textos.GetElement(i)
            if not re.fullmatch(r"CHAVE DE ACESSO DA NF-?E\s*:?", _sem_acento(rotulo.CurrentName or "").strip()):
                continue
            r = rotulo.CurrentBoundingRectangle
            x, y = r.left + 5, (r.top + r.bottom) // 2
            if rotulo.CurrentIsOffscreen or r.right <= x or r.bottom <= r.top:
                continue
            if (not _portal_oficial(_valor(doc)) or re.sub(r"\D", "", campo.CurrentValue) != chave
                    or self._confirmado(doc)):
                return
            painel = self._painel_imagens(doc)
            if painel is None or (painel.left <= x < painel.right and painel.top <= y < painel.bottom):
                return
            alvo = self.uia.ElementFromPoint(u.tagPOINT(x, y))
            if not alvo or not self.uia.CompareElements(alvo, rotulo):
                return
            ponto = wintypes.POINT(x, y)
            if not win.ScreenToClient(self.janela, ctypes.byref(ponto)):
                return
            if (win.GetForegroundWindow() != self.janela or self.interrompido()
                    or win.GetAsyncKeyState(1) & 0x8000):
                return
            # Clique dirigido à janela do lote, sem mover o ponteiro do usuário.
            posicao = (ponto.y << 16) | (ponto.x & 0xffff)
            if win.PostMessageW(self.janela, 0x0201, 1, posicao):  # WM_LBUTTONDOWN
                win.PostMessageW(self.janela, 0x0202, 0, posicao)  # WM_LBUTTONUP
            return

    def _texto(self, doc):
        leitura = _padrao(doc, u.UIA_TextPatternId, u.IUIAutomationTextPattern)
        return leitura.DocumentRange.GetText(-1) if leitura else ""

    def _resumo_acessivel(self, doc):
        """Recupera os rótulos e a chave quando a leitura contínua fica vazia."""
        tipos = self.uia.CreateOrCondition(
            self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_TextControlTypeId),
            self.uia.CreatePropertyCondition(u.UIA_ControlTypePropertyId, u.UIA_EditControlTypeId))
        itens = doc.FindAll(u.TreeScope_Descendants, tipos)
        linhas = []
        for i in range(itens.Length):
            item = itens.GetElement(i)
            if item.CurrentControlType == u.UIA_EditControlTypeId:
                if not item.CurrentIsPassword:
                    linhas.append(_valor(item))
            else:
                linhas.append(item.CurrentName or "")
        return "\n".join(linhas)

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
        aviso = ""
        base = set()
        desde = None
        while time.monotonic() < limite:
            if self.interrompido():
                raise Interrompido("Cancelado")
            time.sleep(0.35)
            try:
                # O diálogo nativo é irmão do painel do navegador. Procurá-lo
                # antes de ler a URL também atende um envio feito pela própria pessoa.
                if voltar or enviada:
                    try:
                        mensagem = self._aviso_cancelada(None)
                    except comtypes.COMError:
                        mensagem = ""
                    if mensagem:
                        if enviada:
                            aviso = mensagem
                        # Um diálogo tardio na volta não pertence à nova chave.
                        desde = None
                        continue
                doc = self._documento()
                if not doc:
                    if preenchida and not enviada and self._aviso_cancelada(None):
                        aviso = AVISO_CANCELADA
                        enviada = True
                        limite = time.monotonic() + 60
                        self.evento("enviando", chave)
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
                        imagens = PrazoImagens()
                        limite = time.monotonic() + self.espera
                        self.evento("captcha", chave)
                        continue
                    if re.sub(r"\D", "", valor.CurrentValue) != chave:
                        raise Interrompido("O campo foi alterado. A consulta não foi enviada.")
                    if not self._confirmado(doc):
                        self._acompanhar_imagens(doc, valor, chave, imagens)
                        continue
                    continuar = self._botao(doc, "CONTINUAR")
                    if (continuar and not self.interrompido() and _portal_oficial(_valor(doc))
                            and re.sub(r"\D", "", valor.CurrentValue) == chave):
                        enviada = True
                        limite = time.monotonic() + 60
                        self.evento("enviando", chave)
                        aviso = self._enviar_com_vigia(continuar)
                    continue

                try:
                    texto = self._texto(doc)
                except comtypes.COMError:
                    if not enviada or campo:
                        raise
                    texto = ""
                if not enviada:
                    if not recuperou and "Página Principal" in texto:
                        link = self._botao(doc, "CONSULTAR NF-E")
                        if link:
                            recuperou = True
                            _clicar(link)
                    continue
                resultado = interpretar(texto, chave, aviso)
                if not resultado and not campo and (not texto.strip() or aviso or "CANCELADA" in texto.upper()):
                    # O Chrome expõe a faixa e a chave separadamente mesmo quando
                    # o texto contínuo omite o conteúdo dos controles.
                    resumo = self._resumo_acessivel(doc)
                    if resumo:
                        resultado = interpretar(resumo, chave, aviso)
                        texto = resumo
                novas = "\n".join(l for l in texto.splitlines() if l.strip() and l not in base)
                resultado = resultado or mensagem_de_erro(novas)
                if resultado:
                    return resultado
                if campo and re.search(r"FALHA NA VALIDACAO DO CAPTCHA|CAPTCHA INVALIDO", _sem_acento(novas)):
                    raise Interrompido("O portal recusou o captcha. A chave permanece pendente.")
                if (not aviso and not campo and not recuperou and "Página Principal" in texto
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
        if aviso:
            raise Interrompido("A SEFAZ mostrou o aviso de cancelamento, mas a chave do resumo não foi "
                               "confirmada. A nota permanece pendente. Retome com Iniciar.")
        if enviada:
            raise Interrompido("O portal não confirmou a consulta a tempo. A chave permanece pendente.")
        if preenchida:
            raise Interrompido("O navegador não indicou a confirmação do captcha dentro do prazo.")
        raise Interrompido("O formulário de consulta não apareceu na nova janela do navegador.")

    def fechar(self):
        self.uia = None
        comtypes.CoUninitialize()
