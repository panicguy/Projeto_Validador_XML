"""Web Service oficial NFeConsultaProtocolo 4.00 com certificado A1."""
import os
import secrets
import ssl
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests
import truststore
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption, Encoding, PrivateFormat, pkcs12)
from requests.adapters import HTTPAdapter

from . import chaves, status
from .status import Resultado

NS = "http://www.portalfiscal.inf.br/nfe"
NS_WSDL = NS + "/wsdl/NFeConsultaProtocolo4"
ACAO = NS_WSDL + "/nfeConsultaNF"

# Produção: relação oficial em https://www.nfe.fazenda.gov.br/portal/webServices.aspx
_SVRS = "https://nfe.svrs.rs.gov.br/ws/NfeConsulta/NfeConsulta4.asmx"
URLS = {
    "AM": "https://nfe.sefaz.am.gov.br/services2/services/NfeConsulta4",
    "BA": "https://nfe.sefaz.ba.gov.br/webservices/NFeConsultaProtocolo4/NFeConsultaProtocolo4.asmx",
    "GO": "https://nfe.sefaz.go.gov.br/nfe/services/NFeConsultaProtocolo4",
    "MG": "https://nfe.fazenda.mg.gov.br/nfe2/services/NFeConsultaProtocolo4",
    "MS": "https://nfe.sefaz.ms.gov.br/ws/NFeConsultaProtocolo4",
    "MT": "https://nfe.sefaz.mt.gov.br/nfews/v2/services/NfeConsulta4",
    "PE": "https://nfe.sefaz.pe.gov.br/nfe-service/services/NFeConsultaProtocolo4",
    "PR": "https://nfe.sefa.pr.gov.br/nfe/NFeConsultaProtocolo4",
    "RS": "https://nfe.sefazrs.rs.gov.br/ws/NfeConsulta/NfeConsulta4.asmx",
    "SP": "https://nfe.fazenda.sp.gov.br/ws/nfeconsultaprotocolo4.asmx",
    "MA": "https://www.sefazvirtual.fazenda.gov.br/NFeConsultaProtocolo4/NFeConsultaProtocolo4.asmx",
}

_POR_CODIGO = {
    status.VALIDA: ("100", "150"),
    status.CANCELADA: ("101", "151", "155", "218"),
    status.DENEGADA: ("110", "205", "301", "302", "303"),
    status.NAO_LOCALIZADA: ("217",),
    status.CHAVE_INVALIDA: ("236",),
    status.INVALIDA: ("102", "561", "562", "613"),
}
CODIGOS = {c: s for s, lista in _POR_CODIGO.items() for c in lista}
# Problemas de certificado ou bloqueio por consumo indevido.
CODIGOS_PARADA = {"280", "281", "282", "283", "284", "285", "286", "656"}


def montar_pedido(chave: str, ambiente: int) -> bytes:
    if chaves.validar(chave):
        raise ValueError("Chave inválida")
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap12:Envelope xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">'
        f'<soap12:Body><nfeDadosMsg xmlns="{NS_WSDL}">'
        f'<consSitNFe xmlns="{NS}" versao="4.00"><tpAmb>{int(ambiente)}</tpAmb>'
        f'<xServ>CONSULTAR</xServ><chNFe>{chave}</chNFe></consSitNFe>'
        '</nfeDadosMsg></soap12:Body></soap12:Envelope>'
    ).encode("utf-8")


def interpretar(xml: bytes, chave: str) -> Resultado:
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError:
        return Resultado(status.ERRO, motivo="Resposta da SEFAZ não é um XML válido")
    ret = raiz.find(f".//{{{NS}}}retConsSitNFe")
    if ret is None:
        return Resultado(status.ERRO, motivo="Resposta sem retConsSitNFe")
    codigo = ret.findtext(f"{{{NS}}}cStat", "")
    texto = ret.findtext(f"{{{NS}}}xMotivo", "")
    devolvida = ret.findtext(f"{{{NS}}}chNFe", "")
    if devolvida and devolvida != chave:
        return Resultado(status.ERRO, motivo="A SEFAZ respondeu sobre outra chave", codigo=codigo)
    situacao = CODIGOS.get(codigo, status.ERRO)
    # Cancelamento registrado como evento prevalece sobre a autorização.
    for evento in ret.iter(f"{{{NS}}}infEvento"):
        if (evento.findtext(f"{{{NS}}}tpEvento") in ("110111", "110112")
                and evento.findtext(f"{{{NS}}}cStat") in ("135", "136", "155", None)):
            situacao = status.CANCELADA
    protocolo = ret.findtext(f"{{{NS}}}protNFe/{{{NS}}}infProt/{{{NS}}}nProt", "")
    return Resultado(situacao, situacao=f"{codigo} - {texto}", motivo=texto, protocolo=protocolo,
                     codigo=codigo, parar_lote=codigo in CODIGOS_PARADA)


class _AdaptadorTLS(HTTPAdapter):
    def __init__(self, contexto, **kw):
        self._contexto = contexto
        super().__init__(**kw)

    def init_poolmanager(self, *a, **kw):
        kw["ssl_context"] = self._contexto
        super().init_poolmanager(*a, **kw)


def carregar_contexto(caminho_pfx: str, senha: str):
    """Contexto TLS com o certificado do cliente; raízes do repositório do Windows."""
    with open(caminho_pfx, "rb") as f:
        dados = f.read()
    try:
        chave, cert, cadeia = pkcs12.load_key_and_certificates(dados, senha.encode())
    except ValueError:
        raise ValueError("Senha incorreta ou arquivo de certificado inválido")
    if chave is None or cert is None:
        raise ValueError("O arquivo não contém certificado com chave privada")
    if cert.not_valid_after_utc < datetime.now(timezone.utc):
        raise ValueError(f"Certificado vencido em {cert.not_valid_after_utc:%d/%m/%Y}")
    # A chave só toca o disco cifrada com senha aleatória, e é apagada em seguida.
    temporaria = secrets.token_urlsafe(32)
    pem = chave.private_bytes(Encoding.PEM, PrivateFormat.PKCS8,
                              BestAvailableEncryption(temporaria.encode()))
    pem += b"".join(c.public_bytes(Encoding.PEM) for c in [cert, *(cadeia or [])])
    fd, arq = tempfile.mkstemp(suffix=".pem")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(pem)
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_cert_chain(arq, password=temporaria)
    finally:
        os.unlink(arq)
    return ctx


class ConsultorWS:
    fonte = "Web Service"

    def __init__(self, contexto, ambiente=1):
        self.ambiente = ambiente
        self.sessao = requests.Session()
        self.sessao.mount("https://", _AdaptadorTLS(contexto))

    def consultar(self, chave: str) -> Resultado:
        dados = chaves.dados_da_chave(chave)
        if dados["modelo"] != "55":
            return Resultado(status.ERRO, motivo="NFC-e (modelo 65) não é atendida por este serviço")
        if self.ambiente != 1:
            return Resultado(status.ERRO, motivo="Homologação não configurada: use produção",
                             parar_lote=True)
        url = URLS.get(dados["uf"], _SVRS)
        try:
            resposta = self.sessao.post(url, data=montar_pedido(chave, self.ambiente), timeout=30,
                headers={"Content-Type": f'application/soap+xml; charset=utf-8; action="{ACAO}"'})
        except requests.exceptions.SSLError as e:
            return Resultado(status.ERRO, motivo=f"Falha TLS/certificado: {e}"[:300])
        except requests.RequestException as e:
            return Resultado(status.ERRO, motivo=f"Falha de comunicação: {type(e).__name__}")
        if resposta.status_code != 200:
            return Resultado(status.ERRO, motivo=f"HTTP {resposta.status_code} em {url}",
                             parar_lote=resposta.status_code == 403)
        return interpretar(resposta.content, chave)

    def fechar(self):
        self.sessao.close()
