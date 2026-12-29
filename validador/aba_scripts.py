"""Importação, prévia e execução de relatórios na aba Scripts Python."""
from collections import deque
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from . import config, scripts


class AbaScripts(QWidget):
    def __init__(self, modelo):
        super().__init__()
        self.modelo = modelo
        self.pasta = config.pasta_dados() / "scripts"
        self.fila = deque()
        self.ativa = None
        self.codigo = ""
        self.temporizador = QTimer(self, interval=150)
        self.temporizador.timeout.connect(self.verificar)
        layout = QVBoxLayout(self)
        barra = QHBoxLayout()
        self.lista = QComboBox()
        barra.addWidget(self.lista, 1)
        self.importar = QPushButton("Importar script .py")
        self.importar.setObjectName("principal")
        self.importar.clicked.connect(self.escolher)
        barra.addWidget(self.importar)
        self.remover = QPushButton("Remover")
        self.remover.clicked.connect(self.excluir)
        barra.addWidget(self.remover)
        layout.addLayout(barra)
        ajuda = QLabel(
            "Use notas para ler os dados do painel e print() para exibir o relatório. "
            "A execução é local, sem bibliotecas externas nem controle das abas. "
            "Importe somente scripts de confiança em UTF-8.")
        ajuda.setWordWrap(True)
        layout.addWidget(ajuda)
        self.automatico = QCheckBox("Executar após cada consulta do portal nesta sessão")
        self.automatico.setToolTip("Recebe uma nota por vez após a leitura do resultado. "
                                  "A fila do navegador continua independente.")
        layout.addWidget(self.automatico)
        divisor = QSplitter()
        self.previa = QPlainTextEdit(readOnly=True)
        self.saida = QPlainTextEdit(readOnly=True)
        self.saida.setPlaceholderText("A saída do script aparecerá aqui.")
        self.saida.setMaximumBlockCount(3000)
        for titulo, editor in (("Código do script", self.previa), ("Resultado", self.saida)):
            bloco = QWidget()
            coluna = QVBoxLayout(bloco)
            coluna.setContentsMargins(0, 0, 0, 0)
            coluna.addWidget(QLabel(titulo))
            coluna.addWidget(editor)
            divisor.addWidget(bloco)
        layout.addWidget(divisor, 1)
        linha = QHBoxLayout()
        self.executar = QPushButton("Executar no painel")
        self.executar.setObjectName("principal")
        self.executar.clicked.connect(self.rodar)
        linha.addWidget(self.executar)
        self.parar = QPushButton("Interromper script")
        self.parar.clicked.connect(self.cancelar)
        linha.addWidget(self.parar)
        self.info = QLabel()
        linha.addWidget(self.info, 1)
        salvar = QPushButton("Salvar saída")
        salvar.clicked.connect(self.salvar)
        linha.addWidget(salvar)
        layout.addLayout(linha)
        self.lista.addItem("Exemplo · Resumo das notas", None)
        self.lista.currentIndexChanged.connect(self.selecionar)
        for arquivo in sorted(self.pasta.glob("*.py")):
            self.lista.addItem(arquivo.name, arquivo)
        self.selecionar()

    def selecionar(self):
        self.automatico.setChecked(False)
        self.saida.clear()
        caminho = self.lista.currentData()
        self.remover.setEnabled(caminho is not None)
        try:
            self.codigo = scripts.ler(caminho) if caminho else scripts.EXEMPLO
            self.previa.setPlainText(self.codigo)
            self.info.setText("Pronto para executar.")
        except (OSError, SyntaxError, ValueError) as erro:
            self.codigo = ""
            self.previa.clear()
            self.saida.setPlainText(str(erro))
            self.info.setText("Falha ao carregar o script.")
        self.atualizar()

    def escolher(self):
        nome, _ = QFileDialog.getOpenFileName(self, "Importar script Python", "", "Python (*.py)")
        if not nome:
            return
        try:
            self.adicionar(Path(nome))
        except (OSError, SyntaxError, ValueError, RecursionError) as erro:
            QMessageBox.warning(self, "Script não importado", str(erro))

    def adicionar(self, origem):
        codigo = scripts.ler(origem)
        self.pasta.mkdir(parents=True, exist_ok=True)
        destino = self.pasta / origem.with_suffix(".py").name
        if destino.exists():
            if destino.is_symlink():
                raise ValueError("O destino precisa ser um arquivo comum.")
            if destino.read_text(encoding="utf-8") != codigo and QMessageBox.question(
                    self, "Atualizar script", f"Substituir a cópia de {destino.name} no validador?") != QMessageBox.Yes:
                return
        with NamedTemporaryFile(dir=self.pasta, mode="w", encoding="utf-8", delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(codigo)
        try:
            temporario.replace(destino)
        finally:
            temporario.unlink(missing_ok=True)
        indice = self.lista.findText(destino.name)
        if indice < 0:
            self.lista.addItem(destino.name, destino)
            indice = self.lista.count() - 1
        if indice == self.lista.currentIndex():
            self.selecionar()
        else:
            self.lista.setCurrentIndex(indice)
        self.info.setText("Importado. Confira o código antes de executar.")

    def excluir(self):
        caminho = self.lista.currentData()
        if caminho and QMessageBox.question(self, "Remover script",
                f"Remover a cópia de {caminho.name} da biblioteca do validador?") == QMessageBox.Yes:
            try:
                caminho.unlink(missing_ok=True)
                self.lista.removeItem(self.lista.currentIndex())
            except OSError as erro:
                QMessageBox.warning(self, "Não foi possível remover", str(erro))

    def atualizar(self):
        livre = self.ativa is None
        self.executar.setEnabled(livre and bool(self.codigo))
        self.parar.setEnabled(not livre)
        self.lista.setEnabled(livre)
        self.importar.setEnabled(livre)
        self.remover.setEnabled(livre and self.lista.currentData() is not None)
        self.automatico.setEnabled(bool(self.codigo))

    def rodar(self):
        if not self.modelo.linhas:
            self.info.setText("Importe uma planilha no Painel primeiro.")
            return
        self.saida.clear()
        self.iniciar(self.modelo.linhas)

    def receber(self, nota):
        if self.automatico.isChecked():
            self.fila.append(dict(nota))
            self.proxima()

    def proxima(self):
        if not self.ativa and self.fila:
            nota = self.fila.popleft()
            self.saida.appendPlainText(f"Consulta · final {nota['chave'][-6:]}")
            self.iniciar([nota])

    def iniciar(self, linhas):
        try:
            self.ativa = scripts.Execucao(self.codigo, linhas)
        except Exception as erro:
            self.falha(str(erro))
            return
        self.info.setText(f"Analisando {len(linhas)} nota(s)…")
        self.temporizador.start()
        self.atualizar()

    def falha(self, mensagem):
        self.saida.appendPlainText("Erro: " + mensagem)
        self.cancelar()
        self.info.setText("Falha no script. Confira o resultado.")

    def verificar(self):
        if not self.ativa:
            return
        retorno = self.ativa.consultar()
        if retorno is None:
            return
        self.temporizador.stop()
        self.ativa.fechar()
        self.ativa = None
        ok, texto = retorno
        if not ok:
            self.falha(texto)
            return
        self.saida.appendPlainText(texto)
        self.info.setText("Relatório concluído.")
        self.atualizar()
        self.proxima()

    def cancelar(self):
        self.temporizador.stop()
        self.fila.clear()
        self.automatico.setChecked(False)
        if self.ativa:
            self.ativa.fechar()
            self.ativa = None
        self.info.setText("Execução interrompida.")
        self.atualizar()

    def salvar(self):
        if not self.saida.toPlainText():
            self.info.setText("Execute um script antes de salvar.")
            return
        nome, _ = QFileDialog.getSaveFileName(self, "Salvar saída", "Relatorio.txt", "Texto (*.txt)")
        if nome:
            try:
                Path(nome).write_text(self.saida.toPlainText(), encoding="utf-8-sig")
                self.info.setText("Relatório salvo.")
            except OSError as erro:
                QMessageBox.warning(self, "Falha ao salvar", str(erro))
