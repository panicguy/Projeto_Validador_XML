"""Consulta assistida no Portal Nacional: o programa preenche a chave, a pessoa
resolve o captcha e o programa envia o formulário e lê o resultado."""
import os
import re
import threading
import time
import unicodedata

from . import status
from .status import Resultado

URL = ("https://www.nfe.fazenda.gov.br/portal/consultaRecaptcha.aspx"
       "?tipoConsulta=resumo&tipoConteudo=7PhJ+gAVw2g=")
CAMPO = "#ctl00_ContentPlaceHolder1_txtChaveAcessoResumo"


CONTINUAR = ('input[id$="btnConsultarHCaptcha"], input[type="submit"][value="Continuar" i], '
             'button:has-text("Continuar")')
LINK_CONSULTA = 'a[href*="consultaRecaptcha.aspx?tipoConsulta=resumo" i]'


class Interrompido(Exception):
    """Cancelamento, janela fechada ou tempo de espera esgotado."""


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c)).upper()


def interpretar(texto: str, chave: str) -> Resultado | None:
    """Lê o texto da página de resultado. None = não reconhecido.
    Só há resultado positivo se a própria chave consultada aparecer na página."""
    plano = _sem_acento(texto).replace("\ufffc", " ").replace("\u200b", "")
    if chave not in re.sub(r"[\s.\-/]", "", plano):
        return None

    situacao = re.search(r"SITUACAO(?:\s+(?:ATUAL|DA NF-?E))?\s*:?\s*"
                         r"(AUTORIZAD[AO]|CANCELAD[AO]|DENEGAD[AO]|INUTILIZAD[AO])\b", plano)
    # Na consulta resumida a situação é indicada pela tabela de eventos.
    # A estatística "NF-e Autorizadas" do cabeçalho não identifica uma nota.
    secao = re.search(r"\bEVENTOS\s+(?:E\s+SERVICOS|DA\s+NF-?E)\b", plano)
    eventos = plano[secao.end():] if secao else ""
    cancelada = re.search(r"^\s*CANCELAMENTO(?:\s+(?:DE NF-?E\s+)?HOMOLOGAD[OA]|\s+POR SUBSTITUICAO)?"
                          r"(?=\s*(?:\(|\t|$|\d))", eventos or plano, re.M)
    protocolo = re.search(r"\bAUTORIZACAO\s+DE\s+USO(?:\s+DA\s+NF-?E)?"
                          r"(?:\s*\([^)]{1,60}\))?\s*:?\s*(\d{15})(?!\d)", eventos or plano)
    if situacao:
        palavra = situacao.group(1)
        st = {"AUT": status.VALIDA, "CAN": status.CANCELADA, "DEN": status.DENEGADA,
              "INU": status.INVALIDA}[palavra[:3]]
    elif "USO DENEGADO" in plano:
        st, palavra = status.DENEGADA, "USO DENEGADO"
    elif cancelada and secao:
        st, palavra = status.CANCELADA, "CANCELADA"
    elif protocolo and secao:
        st, palavra = status.VALIDA, "AUTORIZADA"
    else:
        return None
    if cancelada:
        st, palavra = status.CANCELADA, "CANCELADA"

    emissao = re.search(r"DATA(?:/HORA)? (?:DE|DA) EMISSAO\s*:?\s*(\d{2}/\d{2}/\d{4})", plano)
    valor = re.search(r"VALOR TOTAL(?: DA NOTA(?: FISCAL)?(?: ELETRONICA)?)?\s*:?\s*(?:R\$)?\s*([\d.]+,\d{2,4})(?!\d)", plano)
    motivo = "Consulta no Portal Nacional da NF-e"
    if st == status.VALIDA and protocolo:
        motivo = "Autorização de Uso com protocolo no portal"
    return Resultado(
        st, situacao=palavra, motivo=motivo,
        protocolo=protocolo.group(1) if protocolo else "",
        data_emissao=emissao.group(1) if emissao else "",
        valor=float(valor.group(1).replace(".", "").replace(",", ".")) if valor else None)


def mensagem_de_erro(linhas_novas: str) -> Resultado | None:
    """Avisos que o portal mostra depois do envio, no próprio formulário."""
    plano = " ".join(_sem_acento(linhas_novas).split())
    if re.search(r"CHAVE (?:DE ACESSO )?(?:INFORMADA )?INVALIDA|"
                 r"DIGITO VERIFICADOR (?:DA CHAVE (?:DE ACESSO )?)?(?:INVALIDO|INCORRETO|NAO CONFERE)|"
                 r"CHAVE DE ACESSO COM DIGITO VERIFICADOR INVALIDO", plano):
        return Resultado(status.CHAVE_INVALIDA, situacao="CHAVE INVÁLIDA", motivo=linhas_novas[:300])
    if re.search(r"NF-?E INEXISTENTE|NAO CONSTA NA BASE|NF-?E NAO (?:FOI )?(?:LOCALIZADA|ENCONTRADA)|"
                 r"NAO (?:FOI )?(?:LOCALIZADA|ENCONTRADA) (?:A )?NF-?E|"
                 r"NAO EXISTE NF-?E PARA A CHAVE", plano):
        return Resultado(status.NAO_LOCALIZADA, situacao="NÃO LOCALIZADA", motivo=linhas_novas[:300])
    return None


def erro_de_leitura(texto: str, chave: str) -> Resultado:
    if chave in re.sub(r"[\s.\-/]", "", texto) and "DADOS DA NFE" in _sem_acento(texto):
        motivo = "NF-e localizada, mas não foi possível confirmar a situação pelos eventos do portal."
    else:
        motivo = "O portal não mostrou uma resposta reconhecível para a chave consultada."
    return Resultado(status.ERRO, situacao="NÃO CONFIRMADA", motivo=motivo)


def abrir_chrome():
    """O Windows localiza o Chrome registrado e abre a URL na sessão normal."""
    os.startfile("chrome.exe", arguments=URL)


class ConsultaManual:
    fonte = "Portal (texto colado)"

    def __init__(self, interrompido, solicitar):
        self.interrompido = interrompido
        self.solicitar = solicitar
        self.primeira = True
        self.pronto = threading.Event()
        self.resultado = None

    def consultar(self, chave):
        self.chave = chave
        self.resultado = None
        self.pronto.clear()
        self.solicitar(self)
        while not self.pronto.wait(0.2):
            if self.interrompido():
                raise Interrompido("Consulta cancelada.")
        if self.interrompido():
            raise Interrompido("Consulta cancelada.")
        self.primeira = False
        return self.resultado

    def receber(self, texto):
        resultado = interpretar(texto, self.chave)
        if resultado is None:
            return False
        self.resultado = resultado
        self.pronto.set()
        return True

    def fechar(self):
        # A aba pertence ao usuário.
        pass


class ConsultorPortal:
    fonte = "Portal (assistida)"

    def __init__(self, perfil, diagnosticos, espera_min=10, interrompido=lambda: False,
                 aguardando=lambda chave: None, url=URL, headless=False, enviando=lambda chave: None):
        # headless e url existem apenas para os testes com página local.
        self.perfil, self.diagnosticos = perfil, diagnosticos
        self.espera = espera_min * 60
        self.interrompido, self.aguardando = interrompido, aguardando
        self.enviando = enviando
        self.url, self.headless = url, headless
        self._pw = self._ctx = self._pagina = None

    def _abrir(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        erro = None
        for canal in ("chrome", "msedge"):
            # O perfil antigo pertence ao Edge. Cada navegador mantém a própria sessão.
            perfil = self.perfil.with_name(self.perfil.name + "-chrome") if canal == "chrome" else self.perfil
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(perfil), channel=canal, headless=self.headless, chromium_sandbox=True,
                    viewport=None, args=["--window-size=1100,850"])
                break
            except Exception as e:  # noqa: BLE001
                erro = e
        if self._ctx is None:
            self.fechar()
            raise Interrompido(f"Não foi possível abrir o Edge ou o Chrome: {str(erro)[:200]}")
        self._pagina = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        self._pagina.on("framenavigated", self._navegou)

    def _navegou(self, frame):
        if frame == self._pagina.main_frame:
            self._enviado = False

    def _formulario(self, chave):
        pagina = self._pagina
        self._enviado = False
        if not pagina.locator(CAMPO).count():
            # O portal pode redirecionar a sessão para a página inicial.
            link = pagina.locator(LINK_CONSULTA).first
            if link.count():
                pagina.goto(link.evaluate("a => a.href"), wait_until="domcontentloaded", timeout=60000)
        pagina.fill(CAMPO, chave, timeout=20000)
        base = set(pagina.inner_text("body").splitlines())
        pagina.bring_to_front()
        self.aguardando(chave)
        return base

    def consultar(self, chave: str) -> Resultado:
        if self._ctx is None:
            self._abrir()
        pagina = self._pagina
        try:
            pagina.goto(self.url, wait_until="domcontentloaded", timeout=60000)
            base = self._formulario(chave)
            return self._esperar(chave, base)
        except Interrompido:
            raise
        except Exception as e:  # noqa: BLE001
            if pagina.is_closed():
                raise Interrompido("A janela do navegador foi fechada")
            return Resultado(status.ERRO, motivo=f"Falha no portal: {str(e).splitlines()[0][:250]}")

    def _esperar(self, chave, base) -> Resultado:
        from playwright.sync_api import Error as FalhaNavegacao
        pagina = self._pagina
        limite = time.monotonic() + self.espera
        desde = None
        recuperou = False
        while time.monotonic() < limite:
            if self.interrompido():
                raise Interrompido("Cancelado")
            pagina.wait_for_timeout(500)
            if pagina.is_closed():
                raise Interrompido("A janela do navegador foi fechada")
            try:
                texto = pagina.inner_text("body", timeout=3000)
                no_formulario = pagina.locator(CAMPO).count() > 0
            except Exception:  # noqa: BLE001 - página navegando
                continue
            novas = "\n".join(l for l in texto.splitlines() if l.strip() and l not in base)
            resultado = interpretar(texto, chave) or mensagem_de_erro(novas)
            if resultado:
                return resultado
            if no_formulario:
                desde = None
                try:
                    self._enviar_se_pronto(chave)
                except FalhaNavegacao:  # a pessoa pode ter enviado durante a navegação
                    if pagina.is_closed():
                        raise Interrompido("A janela do navegador foi fechada")
                    if pagina.locator(CAMPO).count():
                        raise
                continue
            if not recuperou and "Página Principal" in texto and pagina.locator(LINK_CONSULTA).count():
                recuperou = True
                base = self._formulario(chave)
                desde = None
                continue
            # Página de resultado ainda não reconhecida: dá tempo de carregar.
            desde = desde or time.monotonic()
            if time.monotonic() - desde > 5:
                return self._nao_reconhecido(chave, texto)
        raise Interrompido("Tempo de espera pelo captcha esgotado")

    def _enviar_se_pronto(self, chave):
        pagina = self._pagina
        valor = pagina.input_value(CAMPO, timeout=1000)
        if not valor:
            pagina.fill(CAMPO, chave, timeout=1000)
            self._enviado = False
            self.aguardando(chave)
            return
        if self._enviado or re.sub(r"\D", "", valor) != chave:
            return
        # A pessoa resolve o desafio. Verificamos somente se o formulário está pronto.
        confirmado = pagina.locator('[name="h-captcha-response"]').evaluate_all(
            "campos => campos.some(campo => Boolean(campo.value.trim()))")
        if not confirmado or self.interrompido():
            return
        botao = pagina.locator(CONTINUAR).first
        if botao.is_visible() and botao.is_enabled():
            self._enviado = True
            self.enviando(chave)
            botao.click(timeout=5000)

    def _nao_reconhecido(self, chave, texto):
        self.diagnosticos.mkdir(parents=True, exist_ok=True)
        (self.diagnosticos / f"{chave}.html").write_text(self._pagina.content(), encoding="utf-8")
        (self.diagnosticos / f"{chave}.txt").write_text(texto, encoding="utf-8")
        resultado = erro_de_leitura(texto, chave)
        resultado.motivo += " Cópia salva em dados/diagnosticos."
        return resultado

    def fechar(self):
        for acao in (lambda: self._ctx.close(), lambda: self._pw.stop()):
            try:
                acao()
            except Exception:  # noqa: BLE001
                pass
        self._pw = self._ctx = self._pagina = None
