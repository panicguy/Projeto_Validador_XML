import datetime
import threading
import time
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from openpyxl import Workbook, load_workbook

from validador import nonecap, chaves, config, hekt_demo, planilha, portal, sefaz_ws, status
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


@pytest.mark.parametrize("saldo", [0, 1, 4827])
def test_nonecap_saldo(monkeypatch, saldo):
    def get(url, **kwargs):
        assert url == "https://api.nonecap.com/v1/me"
        assert kwargs["headers"]["Authorization"] == "Bearer chave-ficticia"
        assert kwargs["allow_redirects"] is False and kwargs["timeout"] == (5, 15)
        return SimpleNamespace(status_code=200, json=lambda: {"object": "account", "credits_balance": saldo})

    monkeypatch.setattr(nonecap.requests, "get", get)
    assert nonecap.consultar_saldo(" chave-ficticia ") == saldo


@pytest.mark.parametrize("saldo", [None, -1, True, "123", 1.2])
def test_nonecap_recusa_saldo_invalido(monkeypatch, saldo):
    resposta = SimpleNamespace(status_code=200, json=lambda: {"object": "account", "credits_balance": saldo})
    monkeypatch.setattr(nonecap.requests, "get", lambda *a, **kw: resposta)
    with pytest.raises(nonecap.ErroNoneCap, match="inválida"):
        nonecap.consultar_saldo("chave-ficticia")


@pytest.mark.parametrize("codigo", [302, 401, 403, 429, 503])
def test_nonecap_falhas_nao_exibem_segredo(monkeypatch, codigo):
    def responder(*a, **kw):
        return SimpleNamespace(status_code=codigo, text="chave-ficticia")

    monkeypatch.setattr(nonecap.requests, "get", responder)
    with pytest.raises(nonecap.ErroNoneCap) as erro:
        nonecap.consultar_saldo("chave-ficticia")
    assert "chave-ficticia" not in str(erro.value)


def test_nonecap_falhas_de_rede_e_json(monkeypatch):
    def falha(*a, **kw):
        raise nonecap.requests.Timeout("chave-ficticia")

    monkeypatch.setattr(nonecap.requests, "get", falha)
    with pytest.raises(nonecap.ErroNoneCap, match="conectar") as exc:
        nonecap.consultar_saldo("chave-ficticia")
    assert "chave-ficticia" not in str(exc.value)

    def invalido():
        raise ValueError("resposta não JSON")

    monkeypatch.setattr(nonecap.requests, "get", lambda *a, **kw: SimpleNamespace(status_code=200, json=invalido))
    with pytest.raises(nonecap.ErroNoneCap, match="inválida"):
        nonecap.consultar_saldo("chave-ficticia")


def test_nonecap_sem_reaproveitar_chave_anterior(monkeypatch, tmp_path):
    monkeypatch.setenv("VALIDADOR_BASE", str(tmp_path))
    config.salvar({"capmonster_api_key": "anterior", "intervalo": 4})
    cfg = config.carregar()
    assert cfg["nonecap_api_key"] == "" and cfg["intervalo"] == 4
    with pytest.raises(nonecap.ErroNoneCap, match="somente a chave"):
        nonecap.consultar_saldo("Bearer chave-ficticia")


def test_localizar_hektcaptcha(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    raiz = tmp_path / "Google" / "Chrome" / "User Data" / "Default" / "Extensions" / hekt_demo.EXTENSAO_ID
    with pytest.raises(hekt_demo.ErroDemoHekt):
        hekt_demo.encontrar_extensao()
    for versao in ("0.3.2", "0.10.0"):
        pasta = raiz / f"{versao}_0"
        pasta.mkdir(parents=True)
        (pasta / "manifest.json").write_text(json.dumps({
            "name": hekt_demo.EXTENSAO_NOME, "version": versao, "manifest_version": 3,
        }), encoding="utf-8")
    assert hekt_demo.encontrar_extensao() == (raiz / "0.10.0_0", "0.10.0")


def test_chromium_demo_executavel_empacotado(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    navegador = tmp_path / "ms-playwright" / "chromium-1260" / "chrome-win64" / "chrome.exe"
    navegador.parent.mkdir(parents=True)
    navegador.touch()
    esperado = tmp_path / "_MEI" / ".local-browsers" / "chromium-1260" / "chrome-win64" / "chrome.exe"
    assert hekt_demo.localizar_chromium(str(esperado)) == navegador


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
    assert ws["C4"].value == "NÃO CONSULTADA"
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


def test_navegador_em_maquina_nova(monkeypatch, tmp_path):
    import winreg
    from contextlib import nullcontext

    def registro(raiz, subchave):
        return nullcontext(tmp_path / subchave.split(chr(92))[-1])

    monkeypatch.setattr(winreg, "OpenKey", registro)
    monkeypatch.setattr(winreg, "QueryValueEx", lambda caminho, nome: (str(caminho), 1))
    (tmp_path / "msedge.exe").touch()
    assert config.navegador_portal() == "msedge.exe"
    (tmp_path / "chrome.exe").touch()
    assert config.navegador_portal() == "chrome.exe"


def test_escopo_do_chrome_habitual():
    from validador.chrome_habitual import _portal_oficial
    assert _portal_oficial(portal.URL)
    assert _portal_oficial("https://nfe.fazenda.gov.br/portal/consultaResumo.aspx")
    assert not _portal_oficial("https://nfe.fazenda.gov.br.exemplo.com/portal/")
    assert not _portal_oficial("https://exemplo.com/portal/consultaResumo.aspx")
    assert not _portal_oficial("http://www.nfe.fazenda.gov.br/portal/")


def test_consulta_manual(monkeypatch):
    chamadas = []
    monkeypatch.setattr(portal.os, "startfile", lambda nome, **kw: chamadas.append((nome, kw)))
    portal.abrir_chrome()
    assert chamadas == [("chrome.exe", {"arguments": portal.URL})]

    def solicitar(consulta):
        assert not consulta.receber("Falha na validação do Captcha.")
        assert not consulta.receber(pagina_resultado(chave(2)))
        assert consulta.receber(pagina_resultado(chave()))

    manual = portal.ConsultaManual(lambda: False, solicitar)
    assert manual.consultar(chave()).status == status.VALIDA
    assert not manual.primeira


def test_consulta_resumo_com_eventos():
    c = chave()
    grupos = [0, 2, 6, 20, 22, 25, 34, 43, 44]
    formatada = "-".join(c[a:b] for a, b in zip(grupos, grupos[1:]))
    resumo = ("NF-e Autorizadas\nDados da NFe\nChave de acesso " + formatada +
              "\nData/Hora da emissão\n05/11/2026 00:00:00-03:00\nValor total\n1.234,560\n"
              "Eventos e Serviços\nEvento\nProtocolo\nData autorização\nData Inclusão AN\n")
    evento = "Autorização de Uso\n135260000000001\n05/11/2026 às 12:34:56-03:00\n"
    r = portal.interpretar(resumo + evento, c)
    assert (r.status, r.situacao, r.protocolo) == (status.VALIDA, "AUTORIZADA", "135260000000001")
    assert r.data_emissao == "05/11/2026" and r.valor == 1234.56
    assert portal.interpretar(resumo + evento, chave(2)) is None
    assert portal.interpretar(resumo, c) is None
    assert portal.interpretar(resumo + "Autorização de Uso\n123", c) is None
    assert portal.interpretar(resumo + evento + "Cancelamento\n135260000000002", c).status == status.CANCELADA
    assert portal.interpretar(resumo + evento + "Cancelamento rejeitado", c).status == status.VALIDA
    assert portal.erro_de_leitura(resumo, c).situacao == "NÃO CONFIRMADA"


def test_avisos_sem_resultado():
    for aviso in ("NF-e não encontrada", "NF-e não consta na base de dados",
                  "Não foi localizada a NF-e para a chave informada."):
        r = portal.mensagem_de_erro(aviso)
        assert r.status == r.situacao == status.NAO_LOCALIZADA
    for aviso in ("Chave de acesso inválida", "Dígito verificador inválido"):
        r = portal.mensagem_de_erro(aviso)
        assert r.status == r.situacao == status.CHAVE_INVALIDA
    assert portal.mensagem_de_erro("Confira o dígito verificador antes do envio") is None
    assert portal.mensagem_de_erro("Falha ao validar o Captcha") is None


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
    """A fila recupera a página inicial, espera a pessoa e avança para a outra chave."""
    lista = [chave(), chave(2)]
    inicial = tmp_path / "inicio.html"
    inicial.write_text(
        '<meta charset=utf-8>Página Principal<a href="consultaRecaptcha.aspx?tipoConsulta=resumo">'
        'Consultar NF-e</a>', encoding="utf-8")
    formulario = """
        <meta charset=utf-8><p>Observações: NF-e inexistente é informada aqui</p>
        <form onsubmit="event.preventDefault(); enviar()">
        <input id="ctl00_ContentPlaceHolder1_txtChaveAcessoResumo">
        <textarea name="h-captcha-response"></textarea>
        <input type="submit" value="Continuar"></form>
        <script>
        function enviar() {
            const chave = document.querySelector('input').value;
            if (!document.querySelector('textarea').value) {
                document.body.innerText = 'Envio antecipado';
                return;
            }
            document.body.innerText = chave + ' Situação Atual: ' +
                (chave === 'PRIMEIRA' ? 'AUTORIZADA' : 'CANCELADA');
        }
        setTimeout(() => document.querySelector('textarea').value='ok', 800);
        </script>"""
    esperas, envios = [], []
    def criar(cancelado):
        consultor = portal.ConsultorPortal(tmp_path / "perfil", tmp_path / "diag", 0.15,
                                           cancelado, esperas.append, inicial.as_uri(), True, envios.append)
        consultor._abrir()
        consultor._pagina.route("**/consultaRecaptcha.aspx*", lambda rota: rota.fulfill(
            content_type="text/html", body=formulario.replace("PRIMEIRA", lista[0])))
        return consultor

    banco = Banco(tmp_path / "fila.db")
    try:
        lote = banco.importar("teste.xlsx", "simulado", lista)
        motor = Motor(banco, criar, lista, intervalo=0, tentativas=1)
        motor.iniciar()
        motor.aguardar(35)
        assert not motor.rodando and not motor.motivo_parada, motor.motivo_parada
        assert esperas == envios == lista
        assert [linha["status"] for linha in banco.linhas(lote)] == [status.VALIDA, status.CANCELADA]
    finally:
        banco.fechar()
