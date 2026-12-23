"""Fila de consultas, fora da thread da interface: pausa, cancelamento, novas
tentativas e limite de ritmo. Cada resultado é gravado assim que chega."""
import collections
import threading
import time

from . import status
from .portal import Interrompido


class Motor:
    def __init__(self, banco, criar_consultor, lista, *, intervalo=3.0, simultaneas=1,
                 tentativas=3, evento=lambda tipo, dado: None, recuo=5.0):
        self.banco, self.criar_consultor, self.evento = banco, criar_consultor, evento
        self.intervalo, self.tentativas, self.recuo = intervalo, tentativas, recuo
        self.fila = collections.deque((c, 1) for c in dict.fromkeys(lista))
        self.total = len(self.fila)
        self.feitas = 0
        self.simultaneas = max(1, simultaneas)
        self.motivo_parada = ""
        self._trava = threading.Lock()
        self._ativo = threading.Event()
        self._ativo.set()
        self._cancelar = threading.Event()
        self._proxima = 0.0
        self._threads = []
        self._vivos = 0
        self._inicio = 0.0
        self._pausado_em = None
        self._pausado = 0.0

    # --- controles ---
    def iniciar(self):
        self._inicio = time.monotonic()
        self._vivos = self.simultaneas
        self._threads = [threading.Thread(target=self._trabalhar, daemon=True)
                         for _ in range(self.simultaneas)]
        for t in self._threads:
            t.start()

    def pausar(self):
        if self._ativo.is_set():
            self._pausado_em = time.monotonic()
            self._ativo.clear()

    def retomar(self):
        if not self._ativo.is_set():
            self._pausado += time.monotonic() - self._pausado_em
            self._pausado_em = None
            self._ativo.set()

    def cancelar(self):
        self._cancelar.set()
        self._ativo.set()

    def aguardar(self, limite=None):
        for t in self._threads:
            t.join(limite)

    @property
    def rodando(self):
        return any(t.is_alive() for t in self._threads)

    @property
    def pausado(self):
        return not self._ativo.is_set()

    def cancelado(self):
        return self._cancelar.is_set()

    def tempo_restante(self) -> float | None:
        if not self.feitas:
            return None
        agora = self._pausado_em or time.monotonic()
        return (agora - self._inicio - self._pausado) / self.feitas * (self.total - self.feitas)

    # --- execução ---
    def _esperar_vez(self):
        """Espaça o início das consultas entre todas as threads."""
        with self._trava:
            vez = max(time.monotonic(), self._proxima)
            self._proxima = vez + self.intervalo
        self._cancelar.wait(max(0.0, vez - time.monotonic()))

    def _parar(self, motivo):
        with self._trava:
            self.motivo_parada = self.motivo_parada or motivo
        self.cancelar()

    def _trabalhar(self):
        consultor = None
        try:
            consultor = self.criar_consultor(self.cancelado)
            while not self._cancelar.is_set():
                self._ativo.wait()
                with self._trava:
                    item = self.fila.popleft() if self.fila else None
                if item is None or self._cancelar.is_set():
                    break
                chave, tentativa = item
                self._esperar_vez()
                if self._cancelar.is_set():
                    break
                self.evento("consultando", chave)
                resultado = consultor.consultar(chave)
                self.banco.gravar(chave, resultado, consultor.fonte)
                repetir = (resultado.status == status.ERRO and not resultado.parar_lote
                           and tentativa < self.tentativas)
                if repetir:
                    self.evento("resultado", chave)
                    self._cancelar.wait(self.recuo * tentativa)
                    with self._trava:
                        self.fila.append((chave, tentativa + 1))
                else:
                    with self._trava:
                        self.feitas += 1
                    self.evento("resultado", chave)
                if resultado.parar_lote:
                    self._parar(f"Consultas interrompidas: {resultado.situacao or resultado.motivo}")
        except Interrompido as e:
            if not self._cancelar.is_set():
                self._parar(str(e))
        except Exception as e:  # noqa: BLE001
            self._parar(f"Erro inesperado: {e}")
        finally:
            if consultor:
                consultor.fechar()
            with self._trava:
                self._vivos -= 1
                ultimo = self._vivos == 0
            if ultimo:
                self.evento("fim", self.motivo_parada)
