"""Consulta assistida no Portal Nacional: o programa preenche a chave, a pessoa
resolve o captcha, o programa lê o resultado. Nenhum captcha é resolvido aqui."""
import re
import time
import unicodedata

from . import status
from .status import Resultado

URL = ("https://www.nfe.fazenda.gov.br/portal/consultaRecaptcha.aspx"
       "?tipoConsulta=resumo&tipoConteudo=7PhJ+gAVw2g=")
CAMPO = "#ctl00_ContentPlaceHolder1_txtChaveAcessoResumo"
BOTAO = "#ctl00_ContentPlaceHolder1_btnConsultarHCaptcha"


class Interrompido(Exception):
    """Cancelamento, janela fechada ou tempo de espera esgotado."""


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c)).upper()


def interpretar(texto: str, chave: str) -> Resultado | None:
    """Lê o texto da página de resultado. None = não reconhecido.
    Só há resultado positivo se a própria chave consultada aparecer na página."""
    if chave not in re.sub(r"[\s.\-/]", "", texto):
        return None
    plano = _sem_acento(texto)

    situacao = re.search(r"SITUACAO(?:\s+ATUAL)?\s*:?\s*(AUTORIZAD[AO]|CANCELAD[AO]|DENEGAD[AO]|INUTILIZAD[AO])", plano)
    cancelada = re.search(r"^\s*CANCELAMENTO(?:\s+(?:DE NF-?E\s+)?HOMOLOGAD[OA]|\s+POR SUBSTITUICAO)?"
                          r"(?=\s*(?:\(|\t|$|\d))", plano, re.M)
    protocolo = re.search(r"AUTORIZACAO DE USO[\s\S]{0,80}?(?<!\d)(\d{15})(?!\d)", plano)
    if situacao:
        palavra = situacao.group(1)
        st = {"AUT": status.VALIDA, "CAN": status.CANCELADA, "DEN": status.DENEGADA,
              "INU": status.INVALIDA}[palavra[:3]]
    elif "USO DENEGADO" in plano:
        st, palavra = status.DENEGADA, "USO DENEGADO"
    else:
        return None
    if cancelada:
        st, palavra = status.CANCELADA, "CANCELADA"

    emissao = re.search(r"DATA (?:DE|DA) EMISSAO\s*:?\s*(\d{2}/\d{2}/\d{4})", plano)
    valor = re.search(r"VALOR TOTAL DA NOTA(?: FISCAL)?(?: ELETRONICA)?\s*:?\s*(?:R\$)?\s*([\d.]+,\d{2})", plano)
    return Resultado(
        st, situacao=palavra, motivo="Consulta no Portal Nacional da NF-e",
        protocolo=protocolo.group(1) if protocolo else "",
        data_emissao=emissao.group(1) if emissao else "",
        valor=float(valor.group(1).replace(".", "").replace(",", ".")) if valor else None)


def mensagem_de_erro(linhas_novas: str) -> Resultado | None:
    """Avisos que o portal mostra depois do envio, no próprio formulário."""
    plano = _sem_acento(linhas_novas)
    if re.search(r"NF-?E INEXISTENTE|NAO CONSTA NA BASE|NF-?E NAO (?:FOI )?(?:LOCALIZADA|ENCONTRADA)", plano):
        return Resultado(status.NAO_LOCALIZADA, situacao="NÃO LOCALIZADA", motivo=linhas_novas[:300])
    if re.search(r"CHAVE DE ACESSO INVALIDA|DIGITO VERIFICADOR", plano):
        return Resultado(status.CHAVE_INVALIDA, motivo=linhas_novas[:300])
    return None


class ConsultorPortal:
    fonte = "Portal (assistida)"

    def __init__(self, perfil, diagnosticos, espera_min=10, interrompido=lambda: False,
                 aguardando=lambda chave: None, url=URL, headless=False):
        # headless e url existem apenas para os testes com página local.
        self.perfil, self.diagnosticos = perfil, diagnosticos
        self.espera = espera_min * 60
        self.interrompido, self.aguardando = interrompido, aguardando
        self.url, self.headless = url, headless
        self._pw = self._ctx = self._pagina = None

    def _abrir(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        erro = None
        for canal in ("msedge", "chrome"):  # navegador já instalado no Windows
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(self.perfil), channel=canal, headless=self.headless,
                    viewport=None, args=["--window-size=1100,850"])
                break
            except Exception as e:  # noqa: BLE001
                erro = e
        if self._ctx is None:
            self.fechar()
            raise Interrompido(f"Não foi possível abrir o Edge ou o Chrome: {str(erro)[:200]}")
        self._pagina = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()

    def consultar(self, chave: str) -> Resultado:
        if self._ctx is None:
            self._abrir()
        pagina = self._pagina
        try:
            pagina.goto(self.url, wait_until="domcontentloaded", timeout=60000)
            pagina.fill(CAMPO, chave, timeout=20000)
            base = set(pagina.inner_text("body").splitlines())
            pagina.bring_to_front()
            self.aguardando(chave)
            return self._esperar(chave, base)
        except Interrompido:
            raise
        except Exception as e:  # noqa: BLE001
            if pagina.is_closed():
                raise Interrompido("A janela do navegador foi fechada")
            return Resultado(status.ERRO, motivo=f"Falha no portal: {str(e).splitlines()[0][:250]}")

    def _esperar(self, chave, base) -> Resultado:
        pagina = self._pagina
        limite = time.monotonic() + self.espera
        enviado = False
        desde = None
        while time.monotonic() < limite:
            if self.interrompido():
                raise Interrompido("Cancelado")
            pagina.wait_for_timeout(500)
            if pagina.is_closed():
                raise Interrompido("A janela do navegador foi fechada")
            try:
                texto = pagina.inner_text("body", timeout=3000)
                no_formulario = pagina.locator(CAMPO).count() > 0
                token = no_formulario and pagina.evaluate(
                    "() => !!document.querySelector('[name=h-captcha-response]')?.value")
                # Depois que a pessoa resolve o captcha, aciona "Continuar".
                if token and not enviado:
                    enviado = True
                    pagina.click(BOTAO, timeout=5000)
                    continue
                if not token:
                    enviado = False
            except Exception:  # noqa: BLE001 - página navegando
                continue
            novas = "\n".join(l for l in texto.splitlines() if l.strip() and l not in base)
            resultado = interpretar(texto, chave) or mensagem_de_erro(novas)
            if resultado:
                return resultado
            if no_formulario:
                desde = None
                try:  # o portal limpa o campo quando recusa o captcha
                    if not pagina.input_value(CAMPO, timeout=1000):
                        pagina.fill(CAMPO, chave, timeout=1000)
                except Exception:  # noqa: BLE001
                    pass
            if not no_formulario:
                # Página de resultado ainda não reconhecida: dá tempo de carregar.
                desde = desde or time.monotonic()
                if time.monotonic() - desde > 5:
                    return self._nao_reconhecido(chave, texto)
        raise Interrompido("Tempo de espera pelo captcha esgotado")

    def _nao_reconhecido(self, chave, texto):
        self.diagnosticos.mkdir(parents=True, exist_ok=True)
        (self.diagnosticos / f"{chave}.html").write_text(self._pagina.content(), encoding="utf-8")
        (self.diagnosticos / f"{chave}.txt").write_text(texto, encoding="utf-8")
        return Resultado(status.ERRO, motivo="Página de resultado não reconhecida "
                                             "(cópia salva em dados\\diagnosticos)")

    def fechar(self):
        for acao in (lambda: self._ctx.close(), lambda: self._pw.stop()):
            try:
                acao()
            except Exception:  # noqa: BLE001
                pass
        self._pw = self._ctx = self._pagina = None
