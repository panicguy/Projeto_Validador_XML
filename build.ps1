# Gera ValidadorNFe.exe na pasta do projeto.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    py -3.11 -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
}
.\.venv\Scripts\python -m pytest -q tests
if ($LASTEXITCODE) { throw 'Testes falharam' }
.\.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed --name ValidadorNFe `
    --collect-all playwright --hidden-import validador.sefaz_ws --hidden-import validador.portal `
    --distpath . --workpath build --specpath build main.py
