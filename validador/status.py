from dataclasses import dataclass

VALIDA = "VÁLIDA"
INVALIDA = "INVÁLIDA"
CANCELADA = "CANCELADA"
DENEGADA = "DENEGADA"
NAO_LOCALIZADA = "NÃO LOCALIZADA"
CHAVE_INVALIDA = "CHAVE INVÁLIDA"
ERRO = "ERRO NA CONSULTA"
PENDENTE = "PENDENTE"

TODOS = [VALIDA, INVALIDA, CANCELADA, DENEGADA, NAO_LOCALIZADA, CHAVE_INVALIDA, ERRO, PENDENTE]
REPROCESSAVEIS = {ERRO, PENDENTE}

# Verde: válidas; vermelho: recusadas; amarelo: pendências; cinza: erros.
CORES = {
    VALIDA: "C6EFCE",
    INVALIDA: "FFC7CE", CANCELADA: "FFC7CE", DENEGADA: "FFC7CE", CHAVE_INVALIDA: "FFC7CE",
    PENDENTE: "FFEB9C", NAO_LOCALIZADA: "FFEB9C",
    ERRO: "D9D9D9",
}


def situacao_exibida(nota: dict) -> str:
    """Preserva a resposta real e identifica consultas sem confirmação fiscal."""
    if nota.get("situacao"):
        return nota["situacao"]
    if nota["status"] == CHAVE_INVALIDA:
        return "CHAVE INVÁLIDA" if nota.get("consultado_em") else "NÃO CONSULTADA"
    if nota["status"] == ERRO:
        return "NÃO CONFIRMADA"
    if nota["status"] == NAO_LOCALIZADA:
        return NAO_LOCALIZADA
    return ""


@dataclass
class Resultado:
    status: str
    situacao: str = ""
    motivo: str = ""
    protocolo: str = ""
    data_emissao: str = ""
    valor: float | None = None
    codigo: str = ""          # cStat, quando houver
    parar_lote: bool = False  # bloqueio/certificado: não adianta continuar
