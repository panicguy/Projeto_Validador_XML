"""Cria o ZIP público por lista explícita e testa o executável extraído."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from openpyxl import Workbook

BASE = Path(__file__).resolve().parents[1]
NOME = "ValidadorNFe.exe"
ZIP = "ValidadorNFe-Portable-Windows-x64.zip"


def gerar(origem: Path):
    saida = BASE / "dist"
    saida.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=saida) as tmp:
        pasta = Path(tmp)
        modelo = pasta / "Modelo.xlsx"
        wb = Workbook()
        aba = wb.active
        aba.title = "Planilha1"
        aba["A1"] = "CHAVE ACESSO"
        aba.column_dimensions["A"].width = 54
        aba.column_dimensions["A"].number_format = "@"
        aba.freeze_panes = "A2"
        wb.save(modelo)
        wb.close()
        pacote = pasta / ZIP
        exemplo = BASE / "exemplos" / "programa_python.py"
        incluir = (origem, BASE / "LEIA-ME.txt", modelo, exemplo)
        with ZipFile(pacote, "w", ZIP_DEFLATED, compresslevel=6) as z:
            for arquivo in incluir:
                z.write(arquivo, arquivo.name)
        teste = pasta / "Instalação limpa"
        with ZipFile(pacote) as z:
            if z.testzip() or set(z.namelist()) != {NOME, "Modelo.xlsx", "LEIA-ME.txt", exemplo.name}:
                raise RuntimeError("Conteúdo inesperado no ZIP")
            z.extractall(teste)
        ambiente = os.environ.copy()
        ambiente.pop("VALIDADOR_BASE", None)
        ambiente["PATH"] = os.pathsep.join([os.environ["SystemRoot"], os.path.join(os.environ["SystemRoot"], "System32")])
        processo = subprocess.run([str(teste / NOME), "--autoteste"], cwd=teste, env=ambiente, timeout=120)
        relatorio = json.loads((teste / "dados" / "autoteste.json").read_text(encoding="utf-8"))
        if processo.returncode or not relatorio.get("ok"):
            raise RuntimeError(relatorio.get("erro", "Falha no autoteste"))
        if not relatorio.get("python_portatil"):
            raise RuntimeError("O executável precisa incluir e testar o interpretador Python.")
        print("Python incorporado: OK")
        print("Autoteste do ZIP:", relatorio["habitual"], relatorio["resumo"])
        hashes = []
        for item in (teste / NOME, pacote):
            with item.open("rb") as f:
                hashes.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {item.name}")
            os.replace(item, saida / item.name)
        (saida / "SHA256SUMS.txt").write_text(chr(10).join(hashes) + chr(10), encoding="ascii")
        print(*hashes, sep=chr(10))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=BASE / NOME)
    gerar(parser.parse_args().exe.resolve())
