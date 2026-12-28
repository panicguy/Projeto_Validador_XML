"""Diagnóstico local do carregamento da extensão hektCaptcha."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


EXTENSAO_ID = "bpfdbfnkjelhloljelooneehdalcmljb"
EXTENSAO_NOME = "hektCaptcha: hCaptcha Solver"
_URL_DEMO = "https://validador-demo.example/"
_HTML_DEMO = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Demonstração local do Validador</title>
<script>window.demoValidado = false;
function confirmarDemo(resposta) {
    window.demoValidado = resposta === '10000000-aaaa-bbbb-cccc-000000000001';
}</script>
<script src="https://js.hcaptcha.com/1/api.js" async defer></script></head>
<body><h1>Demonstração de integração</h1>
<p>O widget usa a chave de testes pública do hCaptcha.</p>
<div class="h-captcha" data-sitekey="10000000-ffff-ffff-ffff-000000000001"
data-callback="confirmarDemo"></div></body></html>"""


class ErroDemoHekt(Exception):
    """A extensão não pôde ser identificada ou inicializada na demonstração."""


def encontrar_extensao() -> tuple[Path, str]:
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    raiz = local / "Google" / "Chrome" / "User Data"
    candidatas = []
    for manifesto in raiz.glob(f"*/Extensions/{EXTENSAO_ID}/*/manifest.json"):
        try:
            dados = json.loads(manifesto.read_text(encoding="utf-8"))
            versao = dados["version"]
            if dados["name"] == EXTENSAO_NOME and dados["manifest_version"] == 3:
                candidatas.append((tuple(int(n) for n in versao.split(".")), manifesto.parent, versao))
        except (KeyError, ValueError, TypeError, OSError):
            continue
    if not candidatas:
        raise ErroDemoHekt("Instale a extensão hektCaptcha no Google Chrome para executar o teste.")
    _, pasta, versao = max(candidatas, key=lambda c: c[0])
    return pasta, versao


def localizar_chromium(caminho_playwright: str) -> Path:
    navegador = Path(caminho_playwright)
    if navegador.is_file():
        return navegador
    # O executável empacotado procura em .local-browsers; o instalador do Playwright
    # usa o cache do usuário. Reaproveita a mesma revisão, nunca outra versão.
    for indice, parte in enumerate(navegador.parts):
        if parte.startswith("chromium-"):
            local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            cache = local / "ms-playwright" / Path(*navegador.parts[indice:])
            if cache.is_file():
                return cache
    raise ErroDemoHekt("O Chromium do Playwright precisa estar instalado para a demonstração.")


def testar_extensao() -> str:
    """Verifica os módulos e um widget oficial de teste em um perfil temporário."""
    from playwright.sync_api import Error, TimeoutError, sync_playwright

    pasta, versao = encontrar_extensao()
    with TemporaryDirectory(prefix="validador-hekt-demo-") as perfil, sync_playwright() as pw:
        navegador = localizar_chromium(pw.chromium.executable_path)
        try:
            contexto = pw.chromium.launch_persistent_context(
                perfil, channel="chromium", executable_path=str(navegador), headless=True,
                args=[f"--disable-extensions-except={pasta}", f"--load-extension={pasta}"],
            )
        except Error as erro:
            raise ErroDemoHekt("Não foi possível iniciar o Chromium isolado.") from erro
        try:
            prefixo = f"chrome-extension://{EXTENSAO_ID}/"
            worker = next((w for w in contexto.service_workers if w.url.startswith(prefixo)), None)
            if worker is None:
                worker = contexto.wait_for_event(
                    "serviceworker", predicate=lambda w: w.url.startswith(prefixo), timeout=15000)

            manifesto = worker.evaluate("() => chrome.runtime.getManifest()")
            if manifesto.get("name") != EXTENSAO_NOME or manifesto.get("version") != versao:
                raise ErroDemoHekt("O manifesto em execução diverge da extensão instalada.")
            popup = manifesto.get("action", {}).get("default_popup")
            if popup != "popup.html":
                raise ErroDemoHekt("A página de configuração esperada da extensão não foi encontrada.")
            pagina = contexto.new_page()
            pagina.goto(prefixo + popup, wait_until="domcontentloaded", timeout=10000)
            if not pagina.locator("body").inner_text(timeout=10000).strip():
                raise ErroDemoHekt("A página de configuração da extensão está vazia.")

            mensagem = f"hektCaptcha {versao} carregada. Manifesto, service worker e popup verificados."
            demo = contexto.new_page()
            # A origem reservada pertence à demonstração e é servida pelo próprio teste.
            demo.route(_URL_DEMO, lambda rota: rota.fulfill(content_type="text/html", body=_HTML_DEMO))
            try:
                demo.goto(_URL_DEMO, wait_until="domcontentloaded", timeout=15000)
                demo.wait_for_function("() => window.demoValidado === true", timeout=30000)
            except TimeoutError:
                return mensagem + " O widget oficial de teste não retornou a confirmação no prazo."
            except Error:
                return mensagem + " O widget oficial de teste não pôde ser acessado."

            return mensagem + " O widget com chave pública de teste confirmou a validação."
        except Error as erro:
            raise ErroDemoHekt("A extensão foi localizada, mas seus módulos não iniciaram corretamente.") from erro
        finally:
            contexto.close()
