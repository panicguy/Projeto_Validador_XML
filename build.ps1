# Gera ValidadorNFe.exe na pasta do projeto.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    py -3.11 -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
}
.\.venv\Scripts\python -m pytest -q tests
if ($LASTEXITCODE) { throw 'Testes falharam' }
.\.venv\Scripts\python -c "from comtypes import client; client.GetModule('UIAutomationCore.dll')"
if ($LASTEXITCODE) { throw 'Falha ao carregar a acessibilidade do Windows' }
.\.venv\Scripts\python tools\python_portatil.py
if ($LASTEXITCODE) { throw 'Falha ao preparar o Python portatil' }
.\.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed --name ValidadorNFe `
    --add-data "$PSScriptRoot\build\python-runtime;Python" --hidden-import comtypes.gen.UIAutomationClient --collect-all playwright --hidden-import validador.sefaz_ws --hidden-import validador.portal `
    --distpath . --workpath build --specpath build main.py
if ($LASTEXITCODE) { throw 'Falha no PyInstaller' }
