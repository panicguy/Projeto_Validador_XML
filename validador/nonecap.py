"""Consulta somente os créditos da conta NoneCap, independente da fila fiscal."""
import requests


class ErroNoneCap(Exception):
    """Falha de autenticação ou de comunicação com a conta."""


def consultar_saldo(chave: str) -> int:
    chave = chave.strip()
    if not chave or not chave.isascii() or any(not 33 <= ord(c) <= 126 for c in chave):
        raise ErroNoneCap("Informe somente a chave de API do NoneCap, sem o prefixo Bearer.")

    try:
        resposta = requests.get(
            "https://api.nonecap.com/v1/me",
            headers={"Authorization": f"Bearer {chave}", "Accept": "application/json"},
            timeout=(5, 15), allow_redirects=False,
        )
    except requests.RequestException:
        raise ErroNoneCap("Não foi possível conectar ao NoneCap. Verifique a conexão.") from None

    if resposta.status_code == 401:
        raise ErroNoneCap("Chave rejeitada pelo NoneCap. Confira se a chave está ativa.")
    if resposta.status_code == 403:
        raise ErroNoneCap("O NoneCap não permitiu a leitura da conta com esta chave.")
    if resposta.status_code == 429:
        raise ErroNoneCap("Limite de consultas de saldo atingido. Tente novamente mais tarde.")
    if resposta.status_code != 200:
        raise ErroNoneCap(f"Falha na consulta de saldo do NoneCap (HTTP {resposta.status_code}).")
    try:
        conta = resposta.json()
    except ValueError:
        raise ErroNoneCap("Resposta inválida do NoneCap.") from None
    if not isinstance(conta, dict) or conta.get("object") != "account":
        raise ErroNoneCap("Resposta de conta inválida do NoneCap.")
    saldo = conta.get("credits_balance")
    if type(saldo) is not int or saldo < 0:
        raise ErroNoneCap("Resposta de saldo inválida do NoneCap.")
    return saldo
