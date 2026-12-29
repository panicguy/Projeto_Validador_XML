"""Execução manual de programas pelo interpretador Python escolhido pelo usuário."""
import codecs
from pathlib import Path
import shutil
import sys
import tokenize

from PySide6.QtCore import QProcess, QProcessEnvironment, QSettings
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from . import config


def python_portatil():
    base = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else config.pasta_base()
    return base / "Python" / "python.exe"


def detectar_python():
    opcoes = [python_portatil()]
    if not getattr(sys, "frozen", False):
        opcoes.append(Path(sys.executable))
    instalado = shutil.which("python.exe")
    if instalado and "windowsapps" not in instalado.lower():
        opcoes.append(Path(instalado))
    return next((str(p) for p in opcoes if p.is_file()), "")


def argumentos_python(python, arquivo, parametros):
    args = ["-X", "utf8", "-u"]
    if python == python_portatil():
        # O Python embutido usa ._pth e, por padrão, exclui a pasta do .py.
        args.extend(["-c", "import os, runpy, sys; sys.argv.pop(0); "
                     "sys.path.insert(0, os.path.dirname(sys.argv[0])); "
                     "runpy.run_path(sys.argv[0], run_name='__main__')"])
    return args + [str(arquivo), *QProcess.splitCommand(parametros)]


class Programas(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = QSettings(str(config.pasta_dados() / "programas.ini"), QSettings.IniFormat)
        self.processo = QProcess(self)
        self.processo.setProcessChannelMode(QProcess.MergedChannels)
        self.processo.readyReadStandardOutput.connect(self.ler)
        self.processo.finished.connect(self.finalizar)
        self.processo.errorOccurred.connect(self.erro)
        self.interrompendo = False
        layout = QVBoxLayout(self)
        aviso = QLabel("Executa o arquivo original com as permissões do seu usuário, inclusive para "
                       "acessar arquivos e a rede. Escolha apenas programas de confiança.")
        aviso.setWordWrap(True)
        layout.addWidget(aviso)
        form = QFormLayout()
        self.lista = QComboBox()
        self.lista.setPlaceholderText("Selecione um arquivo .py")
        self.lista.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.importar = QPushButton("Importar .py")
        self.importar.setObjectName("principal")
        self.importar.clicked.connect(self.escolher)
        self.remover = QPushButton("Remover da lista")
        self.remover.clicked.connect(self.excluir)
        linha = QHBoxLayout()
        linha.addWidget(self.lista, 1)
        linha.addWidget(self.importar)
        linha.addWidget(self.remover)
        form.addRow("Programa", linha)
        self.python = QLineEdit(self.cfg.value("python", "") or self.padrao())
        self.python.setPlaceholderText("Selecione python.exe ou o executável do seu ambiente virtual")
        self.selecionar = QPushButton("Escolher Python…")
        self.selecionar.clicked.connect(self.escolher_python)
        ambiente = QHBoxLayout()
        ambiente.addWidget(self.python, 1)
        ambiente.addWidget(self.selecionar)
        self.restaurar = QPushButton("Usar padrão")
        self.restaurar.clicked.connect(lambda: self.python.setText(self.padrao()))
        ambiente.addWidget(self.restaurar)
        form.addRow("Interpretador", ambiente)
        self.parametros = QLineEdit()
        self.parametros.setPlaceholderText('Opcional. Ex.: --arquivo "minha pasta/entrada.csv"')
        form.addRow("Argumentos", self.parametros)
        layout.addLayout(form)
        divisor = QSplitter()
        self.codigo = QPlainTextEdit(readOnly=True)
        self.saida = QPlainTextEdit(readOnly=True)
        self.codigo.setPlaceholderText("Importe um .py para conferir a prévia. O código só roda quando você clicar em Executar.")
        self.saida.setPlaceholderText("A saída do Python e as mensagens de erro aparecerão aqui.")
        self.saida.setMaximumBlockCount(5000)
        for titulo, caixa in (("Prévia do arquivo", self.codigo), ("Console", self.saida)):
            grupo = QWidget()
            coluna = QVBoxLayout(grupo)
            coluna.setContentsMargins(0, 0, 0, 0)
            coluna.addWidget(QLabel(titulo))
            coluna.addWidget(caixa)
            divisor.addWidget(grupo)
        layout.addWidget(divisor, 1)
        entrada = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Digite a resposta para input() e pressione Enter")
        self.entrada.returnPressed.connect(self.enviar)
        self.envio = QPushButton("Enviar")
        self.envio.clicked.connect(self.enviar)
        entrada.addWidget(self.entrada, 1)
        entrada.addWidget(self.envio)
        layout.addLayout(entrada)
        rodape = QHBoxLayout()
        self.executar = QPushButton("▶ Executar Python")
        self.executar.setObjectName("principal")
        self.executar.clicked.connect(self.rodar)
        self.parar = QPushButton("Interromper")
        self.parar.clicked.connect(self.cancelar)
        self.info = QLabel()
        self.info.setWordWrap(True)
        rodape.addWidget(self.executar)
        rodape.addWidget(self.parar)
        rodape.addWidget(self.info, 1)
        layout.addLayout(rodape)
        for arq in self.cfg.value("arquivos", [], type=list):
            self.lista.addItem(arq)
        self.lista.currentIndexChanged.connect(self.prever)
        self.prever()

    def padrao(self):
        if python_portatil().is_file():
            return "Python portátil (incluído)"
        return detectar_python()

    def escolher(self):
        nomes, _ = QFileDialog.getOpenFileNames(self, "Importar programas", "", "Programas Python (*.py *.pyw)")
        for nome in nomes:
            self.adicionar(Path(nome))

    def adicionar(self, caminho):
        if caminho.suffix.lower() not in (".py", ".pyw") or not caminho.is_file():
            raise ValueError("Escolha um arquivo Python existente.")
        nome = str(caminho.absolute())
        indice = self.lista.findText(nome)
        if indice == -1:
            self.lista.addItem(nome)
            indice = self.lista.count() - 1
            self.persistir()
        self.lista.setCurrentIndex(indice)
        self.prever()

    def persistir(self):
        self.cfg.setValue("arquivos", [self.lista.itemText(i) for i in range(self.lista.count())])
        self.cfg.sync()

    def excluir(self):
        self.lista.removeItem(self.lista.currentIndex())
        self.persistir()

    def escolher_python(self):
        nome, _ = QFileDialog.getOpenFileName(self, "Selecionar interpretador Python", "",
                                             "Python (python.exe python3.exe pythonw.exe);;Executáveis (*.exe)")
        if nome:
            self.python.setText(str(Path(nome)))

    def prever(self):
        self.codigo.clear()
        self.saida.clear()
        if self.lista.currentText():
            try:
                with tokenize.open(self.lista.currentText()) as f:
                    previa = f.read(100001)
                self.codigo.setPlainText(previa[:100000])
                self.info.setText("Prévia parcial. O programa será executado por inteiro." if len(previa) > 100000
                                  else "Pronto. A pasta de trabalho é a pasta do programa selecionado.")
            except (OSError, UnicodeError, SyntaxError) as erro:
                self.info.setText(f"Prévia indisponível: {erro}")
        else:
            self.info.setText("Importe um programa para começar.")
        self.atualizar()

    def rodando(self):
        return self.processo.state() != QProcess.NotRunning

    def atualizar(self):
        ativo = self.rodando()
        for campo in (self.lista, self.importar, self.python, self.selecionar, self.restaurar, self.parametros):
            campo.setEnabled(not ativo)
        self.remover.setEnabled(not ativo and self.lista.count() > 0)
        self.executar.setEnabled(not ativo and self.lista.count() > 0)
        for campo in (self.parar, self.entrada, self.envio):
            campo.setEnabled(ativo)

    def rodar(self):
        if self.rodando():
            return
        arquivo = Path(self.lista.currentText())
        selecao = self.python.text().strip().strip('"')
        python = python_portatil() if selecao == "Python portátil (incluído)" else Path(selecao)
        if not arquivo.is_file():
            self.info.setText("Arquivo ausente. Importe o .py pelo novo caminho.")
            return
        proprio_app = getattr(sys, "frozen", False) and python.resolve() == Path(sys.executable).resolve()
        if not python.is_file() or proprio_app:
            self.info.setText("Escolha um python.exe válido, inclusive o de uma pasta .venv.")
            return
        python = python.absolute()
        self.cfg.setValue("python", "" if python == python_portatil() else str(python))
        self.cfg.sync()
        self.prever()
        self.interrompendo = False
        self.decodificar = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.processo.setWorkingDirectory(str(arquivo.parent))
        ambiente = QProcessEnvironment.systemEnvironment()
        for nome in ("NONECAP_API_KEY", "CAPMONSTER_API_KEY", "VALIDADOR_BASE", "PYTHONHOME", "PYTHONPATH"):
            ambiente.remove(nome)
        self.processo.setProcessEnvironment(ambiente)
        self.info.setText(f"Executando {arquivo.name}…")
        self.processo.start(str(python), argumentos_python(python, arquivo, self.parametros.text()))
        self.atualizar()

    def enviar(self):
        if self.rodando():
            self.processo.write((self.entrada.text() + "\n").encode("utf-8"))
            self.entrada.clear()

    def ler(self, final=False):
        texto = self.decodificar.decode(bytes(self.processo.readAllStandardOutput()), final=final)
        if texto:
            self.saida.moveCursor(QTextCursor.End)
            self.saida.insertPlainText(texto)
            self.saida.ensureCursorVisible()

    def erro(self, tipo):
        if tipo == QProcess.FailedToStart:
            self.info.setText("Falha ao abrir o Python. " + self.processo.errorString())
            self.atualizar()

    def finalizar(self, codigo, estado):
        self.ler(final=True)
        self.entrada.clear()
        if self.interrompendo:
            self.info.setText("Programa interrompido.")
        elif estado == QProcess.NormalExit and codigo == 0:
            self.info.setText("Programa concluído (código 0).")
        else:
            self.info.setText(f"O programa encerrou com erro (código {codigo}). Confira o console.")
        self.atualizar()

    def cancelar(self):
        if self.rodando():
            self.interrompendo = True
            self.processo.kill()
            self.processo.waitForFinished(2000)
