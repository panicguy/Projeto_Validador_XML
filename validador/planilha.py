"""Leitura da planilha de entrada (somente leitura) e geração do resultado."""
import hashlib
import os
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from . import chaves, status

COLUNAS = [
    ("CHAVE ACESSO", "chave", 50), ("STATUS", "status", 20), ("SITUAÇÃO SEFAZ", "situacao", 34),
    ("MOTIVO", "motivo", 60), ("NÚMERO DA NF-E", "numero", 18),
    ("PROTOCOLO DE AUTORIZAÇÃO", "protocolo", 28), ("DATA DE EMISSÃO", "data_emissao", 18),
    ("CNPJ EMITENTE", "cnpj", 20), ("VALOR TOTAL", "valor", 16),
    ("DATA E HORA DA CONSULTA", "consultado_em", 26), ("TENTATIVAS", "tentativas", 13),
]


def assinatura(caminho) -> str:
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def ler_chaves(caminho) -> list[str]:
    """Lê a coluna 'CHAVE ACESSO' (ou a coluna A), sem nunca gravar no arquivo."""
    wb = load_workbook(caminho, read_only=True, data_only=True)
    try:
        ws = wb["Planilha1"] if "Planilha1" in wb.sheetnames else wb.worksheets[0]
        linhas = ws.iter_rows(values_only=True)
        cabecalho = next(linhas, None) or ()
        nomes = [str(c or "").strip().upper() for c in cabecalho]
        col = nomes.index("CHAVE ACESSO") if "CHAVE ACESSO" in nomes else 0
        saida = []
        # Planilha sem cabeçalho: a primeira linha já é uma chave.
        if cabecalho and len(chaves.normalizar(cabecalho[col])) == 44:
            saida.append(chaves.normalizar(cabecalho[col]))
        for linha in linhas:
            valor = linha[col] if col < len(linha) else None
            if valor is None or str(valor).strip() == "":
                continue
            # Célula numérica já perdeu dígitos no Excel: fica marcada como inválida.
            saida.append(chaves.normalizar(valor))
        return saida
    finally:
        wb.close()


def exportar(linhas: list[dict], destino, origem="") -> Path:
    destino = Path(destino)
    if origem and destino.resolve() == Path(origem).resolve():
        raise ValueError("O resultado não pode sobrescrever a planilha de entrada")
    wb = Workbook()
    ws = wb.active
    ws.title = "Resultado"
    ws.append([c[0] for c in COLUNAS])
    for i, (_, _, largura) in enumerate(COLUNAS):
        ws.column_dimensions[chr(65 + i)].width = largura
        celula = ws.cell(1, i + 1)
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor="1F3864")
        celula.alignment = Alignment(horizontal="center")
    fundos = {s: PatternFill("solid", fgColor=cor) for s, cor in status.CORES.items()}
    for n, linha in enumerate(linhas, start=2):
        valores = [linha.get(campo) for _, campo, _ in COLUNAS]
        valores[2] = status.situacao_exibida(linha)
        if linha.get("duplicada"):
            valores[3] = f"[Chave repetida na planilha] {valores[3] or ''}".strip()
        for col, valor in enumerate(valores, start=1):
            celula = ws.cell(n, col, valor)
            celula.fill = fundos[linha["status"]]
            if isinstance(valor, str):
                celula.data_type = "s"  # nunca interpretar texto externo como fórmula
                celula.number_format = "@"
        ws.cell(n, 9).number_format = 'R$ #,##0.00'
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    tmp = destino.with_name("~" + destino.name)
    wb.save(tmp)
    try:
        os.replace(tmp, destino)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise PermissionError(f"Feche o arquivo {destino.name} no Excel para atualizá-lo")
    return destino
