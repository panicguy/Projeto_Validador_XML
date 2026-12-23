"""SQLite: progresso, lotes importados e histórico."""
import sqlite3
import threading
from datetime import datetime

from . import chaves, status
from .status import Resultado

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS notas(
  chave TEXT PRIMARY KEY, status TEXT NOT NULL, situacao TEXT DEFAULT '', motivo TEXT DEFAULT '',
  numero TEXT DEFAULT '', protocolo TEXT DEFAULT '', data_emissao TEXT DEFAULT '',
  cnpj TEXT DEFAULT '', valor REAL, consultado_em TEXT DEFAULT '', tentativas INTEGER DEFAULT 0,
  fonte TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS lotes(id INTEGER PRIMARY KEY, arquivo TEXT, assinatura TEXT, importado_em TEXT);
CREATE TABLE IF NOT EXISTS itens(lote INTEGER, ordem INTEGER, chave TEXT, duplicada INTEGER,
  PRIMARY KEY(lote, ordem));
CREATE TABLE IF NOT EXISTS historico(id INTEGER PRIMARY KEY, chave TEXT, quando TEXT, status TEXT,
  codigo TEXT, motivo TEXT, fonte TEXT);
"""


def agora() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M:%S")


class Banco:
    def __init__(self, caminho):
        self._trava = threading.RLock()
        self.con = sqlite3.connect(str(caminho), check_same_thread=False, timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(_ESQUEMA)

    def fechar(self):
        self.con.close()

    def importar(self, arquivo: str, assinatura: str, lista: list[str]) -> int:
        """Cria um lote. Chaves já conhecidas mantêm o resultado anterior."""
        with self._trava, self.con:
            anterior = self.con.execute(
                "SELECT id FROM lotes WHERE arquivo=? AND assinatura=? ORDER BY id DESC LIMIT 1",
                (arquivo, assinatura)).fetchone()
            if anterior:
                return anterior["id"]
            lote = self.con.execute(
                "INSERT INTO lotes(arquivo, assinatura, importado_em) VALUES(?,?,?)",
                (arquivo, assinatura, agora())).lastrowid
            vistas = set()
            for ordem, chave in enumerate(lista):
                self.con.execute("INSERT INTO itens VALUES(?,?,?,?)",
                                 (lote, ordem, chave, int(chave in vistas)))
                vistas.add(chave)
                erro = chaves.validar(chave)
                if erro:
                    self.con.execute(
                        "INSERT OR IGNORE INTO notas(chave,status,motivo) VALUES(?,?,?)",
                        (chave, status.CHAVE_INVALIDA, erro))
                else:
                    d = chaves.dados_da_chave(chave)
                    self.con.execute(
                        "INSERT OR IGNORE INTO notas(chave,status,numero,cnpj) VALUES(?,?,?,?)",
                        (chave, status.PENDENTE, d["numero"], d["cnpj"]))
            return lote

    def ultimo_lote(self):
        with self._trava:
            return self.con.execute("SELECT * FROM lotes ORDER BY id DESC LIMIT 1").fetchone()

    def lote(self, lote_id: int):
        with self._trava:
            return self.con.execute("SELECT * FROM lotes WHERE id=?", (lote_id,)).fetchone()

    def linhas(self, lote: int) -> list[dict]:
        with self._trava:
            return [dict(r) for r in self.con.execute(
                "SELECT i.ordem, i.duplicada, n.* FROM itens i JOIN notas n USING(chave) "
                "WHERE i.lote=? ORDER BY i.ordem", (lote,))]

    def nota(self, chave: str) -> dict:
        with self._trava:
            return dict(self.con.execute("SELECT * FROM notas WHERE chave=?", (chave,)).fetchone())

    def a_consultar(self, lote: int, filtros: set[str] | None) -> list[str]:
        """Chaves únicas do lote nos status pedidos; None = todas as válidas localmente."""
        vistas, saida = set(), []
        for linha in self.linhas(lote):
            c = linha["chave"]
            if c in vistas or chaves.validar(c):
                continue
            vistas.add(c)
            if filtros is None or linha["status"] in filtros:
                saida.append(c)
        return saida

    def gravar(self, chave: str, r: Resultado, fonte: str):
        quando = agora()
        with self._trava, self.con:
            atual = self.nota(chave)
            # Uma falha na reconsulta não apaga um resultado já obtido da SEFAZ.
            if r.status in status.REPROCESSAVEIS and atual["status"] not in status.REPROCESSAVEIS:
                self.con.execute(
                    "UPDATE notas SET tentativas=tentativas+1, motivo=? WHERE chave=?",
                    (f"Reconsulta em {quando} falhou: {r.motivo}", chave))
            else:
                self.con.execute(
                    "UPDATE notas SET status=?, situacao=?, motivo=?, protocolo=?, data_emissao=?, "
                    "valor=?, consultado_em=?, tentativas=tentativas+1, fonte=? WHERE chave=?",
                    (r.status, r.situacao, r.motivo, r.protocolo, r.data_emissao, r.valor,
                     quando, fonte, chave))
            self.con.execute(
                "INSERT INTO historico(chave,quando,status,codigo,motivo,fonte) VALUES(?,?,?,?,?,?)",
                (chave, quando, r.status, r.codigo, r.motivo, fonte))

    def historico(self, limite=2000) -> list[dict]:
        with self._trava:
            return [dict(r) for r in self.con.execute(
                "SELECT * FROM historico ORDER BY id DESC LIMIT ?", (limite,))]
