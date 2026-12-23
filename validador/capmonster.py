"""Autenticação e consulta de saldo da conta CapMonster Cloud."""
from decimal import Decimal, InvalidOperation
import re

import requests


class ErroCapMonster(Exception):
    """Falha na comunicação ou autenticação da conta."""


def consultar_saldo(chave: str) -> Decimal:
    if not chave.strip():
        raise ErroCapMonster("Informe a chave de API da sua conta CapMonster.")

    try:
        resposta = requests.post(
            "https://api.capmonster.cloud/getBalance",
            json={"clientKey": chave}, timeout=(5, 15), allow_redirects=False,
        )
    except requests.RequestException:
        raise ErroCapMonster("Não foi possível conectar ao CapMonster Cloud.") from None
    if resposta.status_code != 200:
        raise ErroCapMonster(f"CapMonster retornou HTTP {resposta.status_code}.")

    try:
        dados = resposta.json()
        if not isinstance(dados, dict):
            raise ValueError
        if dados.get("errorId") == 1:
            codigo = dados.get("errorCode", "")
            if codigo == "ERROR_KEY_DOES_NOT_EXIST":
                raise ErroCapMonster("A chave de API foi rejeitada pelo CapMonster.")
            if not isinstance(codigo, str) or not re.fullmatch(r"ERROR_[A-Z0-9_]{1,60}", codigo):
                codigo = "ERRO"
            raise ErroCapMonster(f"CapMonster recusou a operação ({codigo}).")
        if dados.get("errorId") != 0:
            raise ValueError
        saldo = Decimal(str(dados["balance"]))
        if not saldo.is_finite() or saldo < 0:
            raise ValueError
        return saldo
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise ErroCapMonster("Resposta de saldo inválida do CapMonster.") from None
