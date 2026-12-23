"""Validação local da chave de acesso (44 posições)."""
import re

# 6 dígitos (cUF+AAMM), CNPJ (12 alfanuméricos + 2 dígitos) e 24 dígitos.
_FORMATO = re.compile(r"^\d{6}[0-9A-Z]{12}\d{26}$")

UFS = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO",
    "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL",
    "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR",
    "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF",
}


def normalizar(valor) -> str:
    texto = "" if valor is None else str(valor)
    texto = re.sub(r"[\s.\-/]", "", texto).upper()
    return texto[3:] if texto.startswith("NFE") else texto


def digito_verificador(base43: str) -> int:
    """Módulo 11. Letras (CNPJ alfanumérico) valem o código ASCII menos 48."""
    soma = sum((ord(c) - 48) * (2 + i % 8) for i, c in enumerate(reversed(base43)))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def validar(chave: str) -> str | None:
    """Devolve o motivo da invalidade, ou None se a chave for válida."""
    if len(chave) != 44:
        return f"A chave deve ter 44 posições (tem {len(chave)})"
    if not _FORMATO.match(chave):
        return "A chave contém caracteres não permitidos"
    if chave[:2] not in UFS:
        return f"Código de UF inexistente: {chave[:2]}"
    if not 1 <= int(chave[4:6]) <= 12:
        return "Mês de emissão inválido na chave"
    if chave[20:22] not in ("55", "65"):
        return f"Modelo {chave[20:22]} não é NF-e nem NFC-e"
    if digito_verificador(chave[:43]) != int(chave[43]):
        return "Dígito verificador não confere"
    return None


def dados_da_chave(chave: str) -> dict:
    """Informações contidas na própria chave (não vêm da SEFAZ)."""
    return {
        "uf": UFS.get(chave[:2], ""),
        "cnpj": chave[6:20],
        "modelo": chave[20:22],
        "numero": str(int(chave[25:34])),
    }
