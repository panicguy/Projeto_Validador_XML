"""Obtém o CPython incorporável x64 da distribuição oficial para o build."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

NOME = "python-3.14.4-embed-amd64.zip"
URL = f"https://www.python.org/ftp/python/3.14.4/{NOME}"
HASH = "cda80a9b1e75c0f1b4f9872ca1b417f0d19bce32facc811aea9180e70fad5fb9"
BUILD = Path(__file__).resolve().parents[1] / "build"


def preparar():
    BUILD.mkdir(exist_ok=True)
    zip_local = BUILD / NOME
    if zip_local.exists():
        conteudo = zip_local.read_bytes()
    else:
        with urlopen(URL, timeout=60) as resposta:
            conteudo = resposta.read()
    if sha256(conteudo).hexdigest() != HASH:
        raise RuntimeError("A soma SHA-256 do Python oficial diverge do valor esperado.")
    if not zip_local.exists():
        zip_local.write_bytes(conteudo)
    runtime = BUILD / "python-runtime"
    with ZipFile(zip_local) as pacote:
        for nome in pacote.namelist():
            if Path(nome).name != nome:
                raise ValueError("O pacote do Python deveria conter apenas arquivos na raiz.")
            pacote.extract(nome, runtime)
    if {p.name for p in runtime.iterdir()} != set(pacote.namelist()):
        raise RuntimeError("Arquivos extras em build/python-runtime. Confira a pasta antes de recompilar.")
    print("Python para scripts conferido.")


if __name__ == "__main__":
    preparar()
