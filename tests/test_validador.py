import datetime
import threading
import time
from decimal import Decimal

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from openpyxl import Workbook, load_workbook

from validador import capmonster, chaves, config, planilha, portal, sefaz_ws, status
from validador.banco import Banco
from validador.motor import Motor
from validador.status import Resultado


def chave(n=1, uf="35", cnpj="11222333000181"):
    base = f"{uf}2611{cnpj}55001{n:09d}1{n:08d}"
    return base + str(chaves.digito_verificador(base))


def test_digito_verificador():
    c = chave()
    assert chaves.validar(c) is None
    errada = c[:-1] + str((int(c[-1]) + 1) % 10)
    assert "verificador" in chaves.validar(errada)
    assert chaves.validar(c[:-1])
    assert chaves.validar(chave(cnpj="12ABC34501DE35")) is None  # CNPJ alfanumérico
    assert chaves.normalizar(" NFe" + c) == c
    assert chaves.dados_da_chave(chave(123))["numero"] == "123"


@pytest.mark.parametrize("resposta, esperado", [
    ({"errorId": 0, "balance": "1.2345"}, Decimal("1.2345")),
    ({"errorId": 0, "balance": 0}, Decimal("0")),
    ({"errorId": 1, "errorCode": "ERROR_KEY_DOES_NOT_EXIST"}, "rejeitada"),
    ({"errorId": 0, "balance": "NaN"}, "inválida"),
])
def test_capmonster_saldo(monkeypatch, resposta, esperado):
    def post(url, **kwargs):
        assert url == "https://api.capmonster.cloud/getBalance"
        assert kwargs["json"] == {"clientKey": "chave-de-teste"}
        assert kwargs["allow_redirects"] is False

        class Resposta:
            status_code = 200

            def json(self):
                return resposta

        return Resposta()

    monkeypatch.setattr(capmonster.requests, "post", post)
    if isinstance(esperado, Decimal):
        assert capmonster.consultar_saldo("chave-de-teste") == esperado
    else:
        with pytest.raises(capmonster.ErroCapMonster, match=esperado):
            capmonster.consultar_saldo("chave-de-teste")


def test_importar_exportar(tmp_path):
    origem = tmp_path / "e.xlsx"
    wb = Workbook()
    wb.active.title = "Planilha1"
    for v in ["CHAVE ACESSO", chave(1), chave(1), "123", int(chave(2)), None, chave(3)]:
        wb.active.append([v])
    wb.save(origem)
    antes = origem.read_bytes()
    lista = planilha.ler_chaves(origem)
    assert len(lista) == 5
    banco = Banco(tmp_path / "b.db")
    lote = banco.importar(str(origem), "a", lista)
    assert banco.importar(str(origem), "a", lista) == lote
    assert banco.a_consultar(lote, None) == [chave(1), chave(3)]
    banco.gravar(chave(1), Resultado(status.VALIDA, motivo="=1+1", valor=10.5), "t")
    saida = planilha.exportar(banco.linhas(lote), tmp_path / "r.xlsx", origem)
    ws = load_workbook(saida).active
    assert ws["A2"].value == chave(1) and ws["A2"].data_type == "s"
    assert ws["D2"].data_type == "s" and ws["I2"].value == 10.5
    assert ws["A2"].fill.fgColor.rgb.endswith("C6EFCE")
    assert "repetida" in ws["D3"].value
    assert ws["B4"].value == status.CHAVE_INVALIDA
    assert [c.value for c in ws[1]][-1] == "TENTATIVAS"
    assert origem.read_bytes() == antes
    with pytest.raises(ValueError):
        planilha.exportar([], origem, origem)


def test_falha_nao_apaga_resultado(tmp_path):
    banco = Banco(tmp_path / "b.db")
    banco.importar("x", "a", [chave()])
    banco.gravar(chave(), Resultado(status.VALIDA, protocolo="135"), "t")
    banco.gravar(chave(), Resultado(status.ERRO, motivo="rede"), "t")
    n = banco.nota(chave())
    assert (n["status"], n["protocolo"], n["tentativas"]) == (status.VALIDA, "135", 2)


def resposta_ws(c, codigo, extra=""):
    ns = sefaz_ws.NS
    return (f'<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"><e:Body>'
            f'<retConsSitNFe xmlns="{ns}"><cStat>{codigo}</cStat><xMotivo>m</xMotivo>'
            f'<chNFe>{c}</chNFe><protNFe><infProt><nProt>135260000000001</nProt></infProt></protNFe>'
            f'{extra}</retConsSitNFe></e:Body></e:Envelope>').encode()


@pytest.mark.parametrize("codigo,esperado", [
    ("100", status.VALIDA), ("101", status.CANCELADA), ("110", status.DENEGADA),
    ("217", status.NAO_LOCALIZADA), ("236", status.CHAVE_INVALIDA), ("108", status.ERRO),
    ("656", status.ERRO), ("999", status.ERRO)])
def test_codigos_ws(codigo, esperado):
    r = sefaz_ws.interpretar(resposta_ws(chave(), codigo), chave())
    assert r.status == esperado
    assert r.parar_lote == (codigo == "656")


def test_ws_evento_cancelamento_e_chave_trocada():
    ev = ("<procEventoNFe><retEvento><infEvento><cStat>135</cStat><tpEvento>110111</tpEvento>"
          "</infEvento></retEvento></procEventoNFe>")
    assert sefaz_ws.interpretar(resposta_ws(chave(), "100", ev), chave()).status == status.CANCELADA
    assert sefaz_ws.interpretar(resposta_ws(chave(2), "100"), chave()).status == status.ERRO
    assert sefaz_ws.interpretar(b"<html>", chave()).status == status.ERRO
    assert chave().encode() in sefaz_ws.montar_pedido(chave(), 1)


def test_certificado_pfx(tmp_path):
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "teste")])
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome).public_key(k.public_key())
            .serial_number(1).not_valid_before(agora - datetime.timedelta(1))
            .not_valid_after(agora + datetime.timedelta(1)).sign(k, hashes.SHA256()))
    pfx = tmp_path / "c.pfx"
    pfx.write_bytes(pkcs12.serialize_key_and_certificates(
        b"t", k, cert, None, serialization.BestAvailableEncryption(b"segredo")))
    assert sefaz_ws.carregar_contexto(str(pfx), "segredo")
    with pytest.raises(ValueError):
        sefaz_ws.carregar_contexto(str(pfx), "errada")


def test_dpapi():
    cifrado = config.proteger("segredo çã")
    assert "segredo" not in cifrado and config.revelar(cifrado) == "segredo çã"


def pagina_resultado(c, situacao="AUTORIZADA", evento=""):
    grupos = " ".join(c[i:i + 4] for i in range(0, 44, 4))
    return (f"Chave de Acesso\n{grupos}\nData de Emissão\n05/11/2026 10:00:00-03:00\n"
            f"Valor Total da Nota Fiscal\n1.234,56\nSituação Atual: {situacao} (Ambiente de produção)\n"
            f"Eventos da NF-e\tProtocolo\n{evento}Autorização de Uso (Cód.: 110100)\t135260000000001\n")


def test_leitura_do_portal():
    c = chave()
    r = portal.interpretar(pagina_resultado(c), c)
    assert (r.status, r.data_emissao, r.valor, r.protocolo) == (
        status.VALIDA, "05/11/2026", 1234.56, "135260000000001")
    ev = "Cancelamento (Cód.: 110111)\t135260000000002\n"
    assert portal.interpretar(pagina_resultado(c, evento=ev), c).status == status.CANCELADA
    assert portal.interpretar(pagina_resultado(c, "DENEGADA"), c).status == status.DENEGADA
    assert portal.interpretar(pagina_resultado(chave(2)), c) is None  # outra chave
    assert portal.interpretar(c + "\nPágina qualquer", c) is None
    assert portal.mensagem_de_erro("NF-e INEXISTENTE na base").status == status.NAO_LOCALIZADA
    assert portal.mensagem_de_erro("Captcha inválido") is None


class Falso:
    fonte = "teste"

    def __init__(self, respostas, atraso=0):
        self.respostas, self.atraso, self.chamadas = respostas, atraso, []

    def consultar(self, c):
        time.sleep(self.atraso)
        self.chamadas.append(c)
        fila = self.respostas.get(c)
        return fila.pop(0) if fila else Resultado(status.VALIDA)

    def fechar(self):
        pass


def montar(tmp_path, falso, n=3, **kw):
    banco = Banco(tmp_path / "b.db")
    lista = [chave(i) for i in range(1, n + 1)]
    lote = banco.importar("x", "a", lista)
    fim = threading.Event()
    m = Motor(banco, lambda cancelado: falso, lista + lista[:1], intervalo=0, recuo=0,
              evento=lambda t, d: t == "fim" and fim.set(), **kw)
    return banco, lote, m, fim


def test_motor_repete_falha_sem_duplicar(tmp_path):
    falso = Falso({chave(1): [Resultado(status.ERRO), Resultado(status.VALIDA)]})
    banco, lote, m, fim = montar(tmp_path, falso)
    m.iniciar()
    assert fim.wait(10)
    assert falso.chamadas.count(chave(1)) == 2 and falso.chamadas.count(chave(2)) == 1
    assert banco.a_consultar(lote, status.REPROCESSAVEIS) == []
    assert m.feitas == 3


def test_motor_bloqueio_para_e_continua_depois(tmp_path):
    falso = Falso({chave(2): [Resultado(status.ERRO, motivo="656", parar_lote=True)]})
    banco, lote, m, fim = montar(tmp_path, falso)
    m.iniciar()
    assert fim.wait(10)
    assert chave(3) not in falso.chamadas and "interrompidas" in m.motivo_parada
    assert banco.a_consultar(lote, status.REPROCESSAVEIS) == [chave(2), chave(3)]


def test_motor_pausa_e_cancela(tmp_path):
    falso = Falso({}, atraso=0.05)
    banco, lote, m, fim = montar(tmp_path, falso, n=50)
    m.iniciar()
    time.sleep(0.15)
    m.pausar()
    time.sleep(0.15)
    parado = len(falso.chamadas)
    time.sleep(0.2)
    assert len(falso.chamadas) == parado
    m.retomar()
    time.sleep(0.15)
    assert len(falso.chamadas) > parado
    m.cancelar()
    assert fim.wait(10) and len(falso.chamadas) < 50


def test_navegador_com_portal_simulado(tmp_path):
    """Exercita o fluxo do Playwright numa página local (o 'captcha' se preenche sozinho)."""
    c = chave()
    corpo = pagina_resultado(c).replace("\n", "<br>")
    (tmp_path / "res.html").write_text(f"<meta charset=utf-8>{corpo}", encoding="utf-8")
    (tmp_path / "form.html").write_text(
        "<meta charset=utf-8><p>Observações: NF-e inexistente é informada aqui</p>"
        '<form action="res.html"><input id="ctl00_ContentPlaceHolder1_txtChaveAcessoResumo">'
        '<textarea name="h-captcha-response"></textarea>'
        '<input type="submit" id="ctl00_ContentPlaceHolder1_btnConsultarHCaptcha"></form>'
        "<script>setTimeout(()=>document.querySelector('textarea').value='x',800)</script>",
        encoding="utf-8")
    consultor = portal.ConsultorPortal(tmp_path / "perfil", tmp_path / "diag", 1,
                                       url=(tmp_path / "form.html").as_uri(), headless=True)
    try:
        assert consultor.consultar(c).status == status.VALIDA
    finally:
        consultor.fechar()
