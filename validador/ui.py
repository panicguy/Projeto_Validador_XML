"""Interface gráfica (PySide6)."""
import ctypes
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QLockFile, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QProgressBar, QPushButton, QSpinBox, QSystemTrayIcon, QTableView,
    QTabWidget, QVBoxLayout, QWidget)

from . import config, planilha, status
from .banco import Banco
from .motor import Motor
from .planilha import COLUNAS

SAIDA = "Resultado_Validacao.xlsx"
ESTILO = """
QWidget { font-family: 'Segoe UI'; font-size: 10pt; }
QMainWindow, QTabWidget::pane { background: #f4f6fa; }
QPushButton { padding: 7px 14px; border: 1px solid #c8d0dc; border-radius: 6px; background: white; }
QPushButton:hover { background: #eef3fb; }
QPushButton:disabled { color: #9aa3af; background: #eef0f3; }
QPushButton#principal { background: #1f5fbf; color: white; border: none; font-weight: 600; }
QPushButton#principal:disabled { background: #9db7df; }
QFrame#cartao { background: white; border: 1px solid #e1e6ee; border-radius: 10px; }
QLabel#numero { font-size: 22pt; font-weight: 700; }
QProgressBar { border: none; border-radius: 6px; background: #e1e6ee; height: 18px; text-align: center; }
QProgressBar::chunk { background: #1f5fbf; border-radius: 6px; }
QTableView { background: white; color: #111; gridline-color: #e1e6ee; }
"""


class Modelo(QAbstractTableModel):
    def __init__(self, colunas, cor=True):
        super().__init__()
        self.colunas, self.cor, self.linhas = colunas, cor, []

    def definir(self, linhas):
        self.beginResetModel()
        self.linhas = linhas
        self.endResetModel()

    def atualizar(self, indice):
        self.dataChanged.emit(self.index(indice, 0), self.index(indice, len(self.colunas) - 1))

    def rowCount(self, pai=None):
        return 0 if pai is not None and pai.isValid() else len(self.linhas)

    def columnCount(self, pai=None):
        return len(self.colunas)

    def headerData(self, secao, orientacao, papel=Qt.DisplayRole):
        if papel == Qt.DisplayRole:
            return self.colunas[secao][0] if orientacao == Qt.Horizontal else secao + 1

    def data(self, indice, papel=Qt.DisplayRole):
        linha = self.linhas[indice.row()]
        campo = self.colunas[indice.column()][1]
        valor = linha.get(campo)
        if papel in (Qt.DisplayRole, Qt.ToolTipRole):
            if valor is None:
                return ""
            if campo == "valor":
                return f"R$ {valor:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
            return str(valor)
        if papel == Qt.BackgroundRole and self.cor:
            return QColor("#" + status.CORES.get(linha.get("status"), "FFFFFF"))


class Sinais(QObject):
    evento = Signal(str, str)
    saldo_capmonster = Signal(bool, str)


def icone() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#1f5fbf"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    p.setPen(QColor("white"))
    fonte = p.font()
    fonte.setPixelSize(30)
    fonte.setBold(True)
    p.setFont(fonte)
    p.drawText(pix.rect(), Qt.AlignCenter, "NF")
    p.end()
    return QIcon(pix)


def formatar_tempo(segundos):
    if segundos is None:
        return "—"
    m, s = divmod(int(segundos), 60)
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}min" if h else f"{m}min {s:02d}s"


class Janela(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = config.carregar()
        self.banco = Banco(config.pasta_dados() / "validador.db")
        self.lote = None
        self.motor = None
        self.indices = {}
        self.pendentes_de_exportar = 0
        self.sair_de_verdade = False
        self.sinais = Sinais()
        self.sinais.evento.connect(self.ao_evento)
        self.sinais.saldo_capmonster.connect(self.ao_saldo_capmonster)
        self._chave_capmonster_pendente = ""
        self.setWindowTitle("Validador NF-e SEFAZ")
        self.setWindowIcon(icone())
        self.resize(1200, 760)
        self._montar()
        self._montar_bandeja()
        self.relogio = QTimer(self, interval=1000, timeout=self.atualizar_progresso)
        self.relogio.start()
        QTimer.singleShot(0, self.carregar_inicial)

    # ---------- montagem ----------
    def _botao(self, texto, acao, principal=False):
        b = QPushButton(texto)
        b.clicked.connect(acao)
        if principal:
            b.setObjectName("principal")
        return b

    def _tabela(self, modelo, larguras):
        t = QTableView()
        t.setModel(modelo)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        for i, largura in enumerate(larguras):
            t.setColumnWidth(i, largura)
        return t

    def _montar(self):
        abas = QTabWidget()
        self.setCentralWidget(abas)

        painel = QWidget()
        v = QVBoxLayout(painel)
        barra = QHBoxLayout()
        self.b_importar = self._botao("Importar planilha", self.escolher_planilha)
        self.b_iniciar = self._botao("▶ Iniciar", self.iniciar, True)
        self.b_pausar = self._botao("⏸ Pausar", self.alternar_pausa)
        self.b_cancelar = self._botao("■ Cancelar", self.cancelar)
        self.b_erros = self._botao("Reprocessar erros", lambda: self.iniciar({status.ERRO}))
        self.b_tudo = self._botao("Reconsultar tudo", self.reconsultar_tudo)
        self.b_exportar = self._botao("Exportar resultados", self.exportar_como)
        for b in (self.b_importar, self.b_iniciar, self.b_pausar, self.b_cancelar,
                  self.b_erros, self.b_tudo):
            barra.addWidget(b)
        barra.addStretch()
        barra.addWidget(self.b_exportar)
        v.addLayout(barra)

        grade = QGridLayout()
        self.cartoes = {}
        itens = [("total", "Chaves na planilha"), ("consultadas", "Consultadas"),
                 ("validas", "Válidas"), ("invalidas", "Inválidas / canceladas"),
                 ("pendentes", "Pendentes"), ("erros", "Erros"), ("tempo", "Tempo estimado")]
        cores = {"validas": "#1e7b34", "invalidas": "#b3261e", "pendentes": "#9a6700", "erros": "#5f6b7a"}
        for i, (nome, titulo) in enumerate(itens):
            quadro = QFrame(objectName="cartao")
            q = QVBoxLayout(quadro)
            q.addWidget(QLabel(titulo))
            numero = QLabel("0", objectName="numero")
            numero.setStyleSheet(f"color: {cores.get(nome, '#1f2937')}")
            q.addWidget(numero)
            self.cartoes[nome] = numero
            grade.addWidget(quadro, 0, i)
        v.addLayout(grade)
        self.progresso = QProgressBar()
        v.addWidget(self.progresso)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        v.addWidget(self.aviso)
        self.modelo = Modelo([(t, c) for t, c, _ in COLUNAS])
        v.addWidget(self._tabela(self.modelo, [340, 130, 210, 260, 110, 180, 120, 130, 110, 160, 90]))
        abas.addTab(painel, "Painel")

        self.modelo_hist = Modelo([("DATA E HORA", "quando"), ("CHAVE ACESSO", "chave"),
                                   ("STATUS", "status"), ("CÓDIGO", "codigo"),
                                   ("MOTIVO", "motivo"), ("FONTE", "fonte")])
        abas.addTab(self._tabela(self.modelo_hist, [150, 340, 140, 70, 380, 140]), "Histórico")
        abas.addTab(self._montar_config(), "Configurações")
        abas.currentChanged.connect(
            lambda i: i == 1 and self.modelo_hist.definir(self.banco.historico()))

    def _montar_config(self):
        w = QWidget()
        f = QFormLayout(w)
        self.c_modo = QComboBox()
        self.c_modo.addItem("Portal Nacional — assistida (você resolve o captcha)", "portal")
        self.c_modo.addItem("Web Service NFeConsultaProtocolo 4.00 — certificado A1", "webservice")
        self.c_modo.setCurrentIndex(self.c_modo.findData(self.cfg["modo"]))
        self.c_cert = QLineEdit(self.cfg["certificado"])
        linha = QHBoxLayout()
        linha.addWidget(self.c_cert)
        linha.addWidget(self._botao("Procurar…", self.escolher_certificado))
        self.c_senha = QLineEdit()
        self.c_senha.setEchoMode(QLineEdit.Password)
        self.c_senha.setPlaceholderText(
            "(senha salva — deixe em branco para manter)" if self.cfg["senha_certificado"] else "")
        self.c_intervalo = QDoubleSpinBox(minimum=config.MIN_INTERVALO, maximum=120, suffix=" s")
        self.c_intervalo.setValue(self.cfg["intervalo"])
        self.c_simult = QSpinBox(minimum=1, maximum=config.MAX_SIMULTANEAS)
        self.c_simult.setValue(self.cfg["simultaneas"])
        self.c_tent = QSpinBox(minimum=1, maximum=5)
        self.c_tent.setValue(self.cfg["tentativas"])
        self.c_espera = QSpinBox(minimum=1, maximum=60, suffix=" min")
        self.c_espera.setValue(self.cfg["espera_captcha"])
        self.c_bandeja = QCheckBox("Ao minimizar, ir para a bandeja do Windows")
        self.c_bandeja.setChecked(self.cfg["bandeja"])
        self.c_notif = QCheckBox("Exibir notificações")
        self.c_notif.setChecked(self.cfg["notificacoes"])
        f.addRow("Forma de consulta", self.c_modo)
        f.addRow("Certificado A1 (.pfx/.p12)", linha)
        f.addRow("Senha do certificado", self.c_senha)
        f.addRow("Intervalo entre consultas", self.c_intervalo)
        f.addRow("Consultas simultâneas (só Web Service)", self.c_simult)
        f.addRow("Tentativas em falhas temporárias", self.c_tent)
        f.addRow("Espera máxima pelo captcha", self.c_espera)
        f.addRow(self.c_bandeja)
        f.addRow(self.c_notif)
        f.addRow(self._botao("Salvar configurações", self.salvar_config, True))
        self.c_capmonster = QLineEdit()
        self.c_capmonster.setEchoMode(QLineEdit.Password)
        self.c_capmonster.setPlaceholderText(
            "Chave salva" if self.cfg["capmonster_api_key"] else "Chave de API do CapMonster")
        linha_capmonster = QHBoxLayout()
        linha_capmonster.addWidget(self.c_capmonster)
        self.b_capmonster = self._botao("Conectar / consultar saldo", self.conectar_capmonster)
        linha_capmonster.addWidget(self.b_capmonster)
        f.addRow("CapMonster Cloud", linha_capmonster)
        self.saldo_capmonster = QLabel("Conta ainda não verificada nesta sessão.")
        self.saldo_capmonster.setWordWrap(True)
        f.addRow(self.saldo_capmonster)
        nota = QLabel(
            "A senha e a chave CapMonster são cifradas pelo Windows (DPAPI).\n"
            "No portal, as consultas são uma de cada vez, numa janela visível e separada do seu "
            "navegador. O CapMonster permite verificar a conta e o saldo. "
            "O captcha do Portal Nacional é resolvido manualmente.")
        nota.setWordWrap(True)
        f.addRow(nota)
        return w

    def _montar_bandeja(self):
        self.bandeja = QSystemTrayIcon(icone(), self)
        menu = QMenu(self)
        for texto, acao in (("Abrir", self.mostrar), ("Pausar / retomar", self.alternar_pausa),
                            ("Cancelar consultas", self.cancelar), ("Sair", self.sair)):
            a = QAction(texto, self)
            a.triggered.connect(acao)
            menu.addAction(a)
        self.bandeja.setContextMenu(menu)
        self.bandeja.setToolTip("Validador NF-e SEFAZ")
        self.bandeja.activated.connect(
            lambda m: m in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) and self.mostrar())
        self.bandeja.messageClicked.connect(self.mostrar)
        self.bandeja.show()
        self.lembrete = QTimer(self, singleShot=True, interval=45000, timeout=lambda: self.notificar(
            "Intervenção necessária", "Resolva o captcha na janela do portal para continuar."))

    # ---------- dados ----------
    def carregar_inicial(self):
        ultimo = self.banco.ultimo_lote()
        arquivo = self.cfg["planilha"] or str(config.pasta_base() / "Pasta1.xlsx")
        if Path(arquivo).exists():
            self.importar(arquivo)
        elif ultimo:
            self.abrir_lote(ultimo["id"])
        else:
            self.aviso.setText("Importe uma planilha para começar.")
        self.atualizar_botoes()

    def importar(self, arquivo):
        try:
            lista = planilha.ler_chaves(arquivo)
            assinatura = planilha.assinatura(arquivo)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Importação", f"Não foi possível ler a planilha:\n{e}")
            return
        if not lista:
            QMessageBox.warning(self, "Importação", "Nenhuma chave encontrada na planilha.")
            return
        self.cfg["planilha"] = str(arquivo)
        config.salvar(self.cfg)
        self.abrir_lote(self.banco.importar(str(arquivo), assinatura, lista))
        repetidas = sum(l["duplicada"] for l in self.modelo.linhas)
        invalidas = sum(l["status"] == status.CHAVE_INVALIDA for l in self.modelo.linhas)
        self.aviso.setText(f"{len(lista)} chaves de {Path(arquivo).name} · "
                           f"{repetidas} repetidas · {invalidas} com chave inválida")

    def abrir_lote(self, lote):
        self.lote = lote
        self.modelo.definir(self.banco.linhas(lote))
        self.indices = {}
        for i, linha in enumerate(self.modelo.linhas):
            self.indices.setdefault(linha["chave"], []).append(i)
        self.atualizar_cartoes()

    def escolher_planilha(self):
        arquivo, _ = QFileDialog.getOpenFileName(
            self, "Importar planilha", str(config.pasta_base()), "Excel (*.xlsx *.xlsm)")
        if arquivo:
            self.importar(arquivo)
            self.atualizar_botoes()

    def escolher_certificado(self):
        arquivo, _ = QFileDialog.getOpenFileName(self, "Certificado A1", "", "Certificado (*.pfx *.p12)")
        if arquivo:
            self.c_cert.setText(arquivo)

    def salvar_config(self):
        self.cfg.update(
            modo=self.c_modo.currentData(), certificado=self.c_cert.text().strip(),
            intervalo=self.c_intervalo.value(), simultaneas=self.c_simult.value(),
            tentativas=self.c_tent.value(), espera_captcha=self.c_espera.value(),
            bandeja=self.c_bandeja.isChecked(), notificacoes=self.c_notif.isChecked())
        if self.c_senha.text():
            self.cfg["senha_certificado"] = config.proteger(self.c_senha.text())
            self.c_senha.clear()
            self.c_senha.setPlaceholderText("(senha salva — deixe em branco para manter)")
        config.salvar(self.cfg)
        self.statusBar().showMessage("Configurações salvas", 4000)

    def conectar_capmonster(self):
        from .capmonster import ErroCapMonster, consultar_saldo

        digitada = self.c_capmonster.text().strip()
        try:
            chave = digitada or os.environ.get("CAPMONSTER_API_KEY", "").strip()
            if not chave:
                chave = config.revelar(self.cfg["capmonster_api_key"])
        except (OSError, ValueError):
            self.saldo_capmonster.setText("Não foi possível ler a chave salva. Informe-a novamente.")
            return
        if not chave:
            self.saldo_capmonster.setText("Informe a chave de API do painel CapMonster Cloud.")
            return

        self._chave_capmonster_pendente = digitada
        self.c_capmonster.setEnabled(False)
        self.b_capmonster.setEnabled(False)
        self.saldo_capmonster.setText("Verificando conexão…")

        def verificar():
            try:
                saldo = consultar_saldo(chave)
                self.sinais.saldo_capmonster.emit(True, f"Conectado — saldo US$ {saldo:f}")
            except ErroCapMonster as erro:
                self.sinais.saldo_capmonster.emit(False, str(erro))

        threading.Thread(target=verificar, daemon=True).start()

    def ao_saldo_capmonster(self, sucesso, mensagem):
        self.b_capmonster.setEnabled(True)
        self.c_capmonster.setEnabled(True)
        chave = self._chave_capmonster_pendente
        self._chave_capmonster_pendente = ""
        if sucesso and chave:
            try:
                cfg = {**self.cfg, "capmonster_api_key": config.proteger(chave)}
                config.salvar(cfg)
                self.cfg = cfg
            except (OSError, ValueError):
                self.saldo_capmonster.setText(f"{mensagem}. Não foi possível salvar a chave.")
                return
            self.c_capmonster.clear()
            self.c_capmonster.setPlaceholderText("Chave salva")
        self.saldo_capmonster.setText(mensagem)

    # ---------- consultas ----------
    def _fabrica(self):
        """Devolve a função que cria um consultor dentro da thread de trabalho."""
        cfg = dict(self.cfg)
        if cfg["modo"] == "webservice":
            from .sefaz_ws import ConsultorWS, carregar_contexto
            if not cfg["certificado"]:
                raise ValueError("Informe o certificado A1 em Configurações")
            contexto = carregar_contexto(cfg["certificado"], config.revelar(cfg["senha_certificado"]))
            return lambda cancelado: ConsultorWS(contexto, cfg["ambiente"])
        from .portal import ConsultorPortal
        dados = config.pasta_dados()
        return lambda cancelado: ConsultorPortal(
            dados / "navegador", dados / "diagnosticos", cfg["espera_captcha"], cancelado,
            lambda chave: self.sinais.evento.emit("captcha", chave))

    def iniciar(self, filtros=None):
        if self.motor and self.motor.rodando:
            return
        if self.lote is None:
            return
        if not isinstance(filtros, set):  # o clique do botão envia um booleano
            filtros = set(status.REPROCESSAVEIS)
        elif filtros == set(status.TODOS):
            filtros = None
        lista = self.banco.a_consultar(self.lote, filtros)
        if not lista:
            self.aviso.setText("Nada a consultar: todas as chaves deste filtro já têm resultado.")
            self.exportar_automatico()
            return
        try:
            criar = self._fabrica()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Não foi possível iniciar", str(e))
            return
        ws = self.cfg["modo"] == "webservice"
        self.motor = Motor(self.banco, criar, lista, intervalo=self.cfg["intervalo"],
                           simultaneas=self.cfg["simultaneas"] if ws else 1,
                           tentativas=self.cfg["tentativas"], evento=self.sinais.evento.emit)
        self.aviso.setText(f"Consultando {len(lista)} chave(s)…")
        self.motor.iniciar()
        self.atualizar_botoes()

    def reconsultar_tudo(self):
        if QMessageBox.question(self, "Reconsultar tudo",
                "Consultar novamente todas as chaves, inclusive as já concluídas?") == QMessageBox.Yes:
            self.iniciar(set(status.TODOS))

    def alternar_pausa(self):
        if not (self.motor and self.motor.rodando):
            return
        if self.motor.pausado:
            self.motor.retomar()
            self.aviso.setText("Consultas retomadas.")
        else:
            self.motor.pausar()
            self.aviso.setText("Pausado. A consulta em andamento ainda será concluída.")
            self.exportar_automatico()
        self.atualizar_botoes()

    def cancelar(self):
        if self.motor and self.motor.rodando:
            self.motor.cancelar()
            self.aviso.setText("Cancelando…")

    def ao_evento(self, tipo, dado):
        if tipo == "captcha":
            self.aviso.setText(f"Resolva o captcha na janela do portal — chave {dado}")
            self.lembrete.start()
            if not getattr(self, "_avisou_captcha", False):
                self._avisou_captcha = True
                self.notificar("Intervenção necessária", "Resolva o captcha na janela do portal.")
        elif tipo == "resultado":
            self.lembrete.stop()
            nota = self.banco.nota(dado)
            for i in self.indices.get(dado, []):
                self.modelo.linhas[i].update(nota)
                self.modelo.atualizar(i)
            self.atualizar_cartoes()
            self.pendentes_de_exportar += 1
            if self.pendentes_de_exportar >= 10:
                self.exportar_automatico()
        elif tipo == "fim":
            self.lembrete.stop()
            self._avisou_captcha = False
            self.motor.aguardar(30)
            self.exportar_automatico()
            texto = dado or ("Consultas canceladas." if self.motor.cancelado()
                             else "Processamento concluído.")
            self.aviso.setText(texto)
            self.notificar("Validador NF-e", texto)
            self.atualizar_botoes()

    # ---------- exibição ----------
    def atualizar_cartoes(self):
        linhas = self.modelo.linhas
        conta = lambda *s: sum(l["status"] in s for l in linhas)
        self.cartoes["total"].setText(str(len(linhas)))
        self.cartoes["consultadas"].setText(str(sum(bool(l["consultado_em"]) for l in linhas)))
        self.cartoes["validas"].setText(str(conta(status.VALIDA)))
        self.cartoes["invalidas"].setText(str(conta(
            status.INVALIDA, status.CANCELADA, status.DENEGADA, status.CHAVE_INVALIDA)))
        self.cartoes["pendentes"].setText(str(conta(status.PENDENTE, status.NAO_LOCALIZADA)))
        self.cartoes["erros"].setText(str(conta(status.ERRO)))
        self.progresso.setMaximum(max(1, len(linhas)))
        self.progresso.setValue(len(linhas) - conta(status.PENDENTE, status.ERRO))
        self.progresso.setFormat("%v de %m resolvidas (%p%)")

    def atualizar_progresso(self):
        rodando = bool(self.motor and self.motor.rodando)
        self.cartoes["tempo"].setText(formatar_tempo(self.motor.tempo_restante()) if rodando else "—")

    def atualizar_botoes(self):
        rodando = bool(self.motor and self.motor.rodando)
        for b in (self.b_importar, self.b_iniciar, self.b_erros, self.b_tudo):
            b.setEnabled(not rodando)
        self.b_pausar.setEnabled(rodando)
        self.b_cancelar.setEnabled(rodando)
        self.b_pausar.setText("▶ Retomar" if rodando and self.motor.pausado else "⏸ Pausar")

    # ---------- exportação ----------
    def exportar_automatico(self):
        if self.lote is None:
            return
        self.pendentes_de_exportar = 0
        try:
            planilha.exportar(self.modelo.linhas, config.pasta_base() / SAIDA, self.cfg["planilha"])
        except Exception as e:  # noqa: BLE001
            self.statusBar().showMessage(f"Resultado não gravado: {e}", 15000)
        else:
            self.statusBar().showMessage(f"{SAIDA} atualizado", 4000)

    def exportar_como(self):
        if self.lote is None:
            return
        arquivo, _ = QFileDialog.getSaveFileName(
            self, "Exportar resultados", str(config.pasta_base() / SAIDA), "Excel (*.xlsx)")
        if arquivo:
            try:
                planilha.exportar(self.modelo.linhas, arquivo, self.cfg["planilha"])
                self.statusBar().showMessage("Resultado exportado", 5000)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Exportação", str(e))

    # ---------- janela ----------
    def notificar(self, titulo, texto):
        if self.cfg["notificacoes"]:
            self.bandeja.showMessage(titulo, texto, icone(), 8000)

    def mostrar(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, e):
        super().changeEvent(e)
        if (e.type() == e.Type.WindowStateChange and self.isMinimized() and self.cfg["bandeja"]
                and QSystemTrayIcon.isSystemTrayAvailable()):
            QTimer.singleShot(0, self.hide)

    def sair(self):
        self.sair_de_verdade = True
        self.close()

    def closeEvent(self, e):
        if self.motor and self.motor.rodando:
            if not self.sair_de_verdade and QMessageBox.question(
                    self, "Sair", "Há consultas em andamento. O progresso já está salvo.\n"
                    "Deseja sair?") != QMessageBox.Yes:
                e.ignore()
                return
            self.motor.cancelar()
            self.motor.aguardar(15)
        self.exportar_automatico()
        self.relogio.stop()
        self.bandeja.hide()
        e.accept()
        QApplication.quit()


def aplicar_tema(app):
    """Tema claro fixo, mesmo com o Windows no modo escuro."""
    app.setStyle("Fusion")
    if hasattr(app.styleHints(), "setColorScheme"):
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    paleta = QPalette()
    for papel, cor in (("Window", "#f4f6fa"), ("WindowText", "#1f2937"), ("Base", "#ffffff"),
                       ("AlternateBase", "#eef1f6"), ("Text", "#1f2937"), ("Button", "#ffffff"),
                       ("ButtonText", "#1f2937"), ("ToolTipBase", "#ffffff"),
                       ("ToolTipText", "#1f2937"), ("PlaceholderText", "#8a94a6"),
                       ("Highlight", "#1f5fbf"), ("HighlightedText", "#ffffff")):
        paleta.setColor(getattr(QPalette, papel), QColor(cor))
    app.setPalette(paleta)
    app.setStyleSheet(ESTILO)


def executar() -> int:
    # Prioridade abaixo do normal: o computador continua livre para outras tarefas.
    if os.name == "nt":
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    app = QApplication(sys.argv)
    aplicar_tema(app)
    app.setQuitOnLastWindowClosed(False)
    trava = QLockFile(str(config.pasta_dados() / "instancia.lock"))
    trava.setStaleLockTime(0)
    if not trava.tryLock(100):
        QMessageBox.information(None, "Validador NF-e",
                                "O programa já está aberto (veja a bandeja do Windows).")
        return 1
    janela = Janela()
    janela.show()
    return app.exec()
