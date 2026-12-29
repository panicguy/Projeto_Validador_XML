"""Relatórios Python locais sobre cópias dos dados do painel."""
import ast
import io
import multiprocessing
import time
from pathlib import Path

from . import status
from .planilha import COLUNAS

EXEMPLO = """# Recebe apenas as linhas do painel ou o último resultado.
print(f"Notas recebidas: {len(notas)}")
for nota in notas:
    numero = nota.get("numero") or "sem número"
    print(f"NF-e {numero} · {nota['status']} · {nota['situacao']}")
"""
MAX_CODIGO = 64 * 1024
MAX_SAIDA = 64 * 1024
TEMPO = 15

FUNCOES = (abs, all, any, bool, dict, enumerate, float, int, len, list, max, min,
           range, reversed, round, set, sorted, str, sum, tuple, zip)
METODOS = {"get", "items", "keys", "values", "append", "count", "upper", "lower",
           "strip", "split", "join", "replace", "startswith", "endswith", "casefold"}
INSTRUCOES = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.For, ast.If, ast.IfExp,
    ast.Break, ast.Continue, ast.Pass, ast.Compare, ast.BoolOp, ast.BinOp, ast.UnaryOp,
    ast.Constant, ast.Name, ast.Load, ast.Store, ast.Call, ast.keyword, ast.Attribute,
    ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice, ast.JoinedStr,
    ast.FormattedValue, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
    ast.comprehension, ast.cmpop, ast.operator, ast.boolop, ast.unaryop,
)


def compilar(codigo):
    if not codigo.strip():
        raise ValueError("O script está vazio.")
    if len(codigo.encode("utf-8")) > MAX_CODIGO:
        raise ValueError("O limite é 64 KiB por script.")
    arvore = ast.parse(codigo, filename="relatorio.py")
    for item in ast.walk(arvore):
        motivo = ""
        if not isinstance(item, INSTRUCOES):
            motivo = f"Instrução indisponível: {type(item).__name__}."
        elif isinstance(item, (ast.BinOp, ast.AugAssign)) and not isinstance(
                item.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)):
            motivo = "Operador indisponível para relatórios."
        elif isinstance(item, ast.Attribute) and item.attr not in METODOS:
            motivo = f"Método indisponível: {item.attr}."
        elif isinstance(item, ast.Name) and item.id.startswith("_"):
            motivo = "Nomes internos não são permitidos."
        elif isinstance(item, ast.Call) and isinstance(item.func, ast.Name):
            if item.func.id not in {f.__name__ for f in FUNCOES} | {"print"}:
                motivo = f"Função indisponível: {item.func.id}."
        if motivo:
            raise ValueError(f"Linha {getattr(item, 'lineno', 1)}: {motivo}")
    return compile(arvore, "relatorio.py", "exec")


def ler(arquivo):
    caminho = Path(arquivo)
    if caminho.suffix.lower() != ".py" or not caminho.is_file() or caminho.is_symlink():
        raise ValueError("Escolha um arquivo Python .py local.")
    if caminho.stat().st_size > MAX_CODIGO:
        raise ValueError("O limite é 64 KiB por script.")
    codigo = caminho.read_text(encoding="utf-8-sig")
    compilar(codigo)
    return codigo


def copiar_notas(linhas):
    notas = []
    for linha in linhas:
        nota = {campo: linha.get(campo) for _, campo, _ in COLUNAS}
        nota["situacao"] = status.situacao_exibida(linha)
        notas.append(nota)
    return notas


def analisar(codigo, notas):
    saida = io.StringIO()

    def imprimir(*args, sep=" ", end="\n"):
        linha = sep.join(str(arg) for arg in args) + end
        if saida.tell() + len(linha) > MAX_SAIDA:
            raise ValueError("Saída acima de 64 mil caracteres. Filtre ou resuma as notas.")
        saida.write(linha)

    funcoes = {f.__name__: f for f in FUNCOES}
    contexto = {"__builtins__": funcoes, "notas": notas, "print": imprimir}
    exec(compilar(codigo), contexto)
    return saida.getvalue().rstrip() or "Concluído sem saída. Use print() para exibir resultados."


def _trabalhar(canal, codigo, notas):
    try:
        canal.send((True, analisar(codigo, notas)))
    except Exception as erro:
        canal.send((False, f"{type(erro).__name__}: {str(erro)[:400]}"))
    finally:
        canal.close()


class Execucao:
    """Processo descartável para que uma análise lenta não trave o painel."""
    def __init__(self, codigo, linhas):
        contexto = multiprocessing.get_context("spawn")
        self.leitor, escritor = contexto.Pipe(duplex=False)
        self.processo = contexto.Process(target=_trabalhar, args=(escritor, codigo, copiar_notas(linhas)))
        self.limite = time.monotonic() + TEMPO
        try:
            self.processo.start()
        except Exception:
            self.leitor.close()
            raise
        finally:
            escritor.close()

    def consultar(self):
        if self.leitor.poll():
            try:
                return self.leitor.recv()
            except EOFError:
                return False, "O processo terminou sem resposta."
        if time.monotonic() > self.limite:
            return False, f"Tempo máximo de {TEMPO} segundos excedido."
        return None

    def fechar(self):
        self.leitor.close()
        self.processo.join(0.1)
        if self.processo.is_alive():
            self.processo.terminate()
            self.processo.join(1)
        if not self.processo.is_alive():
            self.processo.close()
