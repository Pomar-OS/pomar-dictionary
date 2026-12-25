#!/usr/bin/env python3
"""Dicionário: o Dicionário do macOS, offline, com o Consultar (⌃⌘D) que explica a palavra escolhida.

- Campo de busca com sugestões enquanto se digita (a lista à esquerda), ↑ ↓ e ↩ escolhem.
- Abas por fonte: Todos, Português (sinônimos), Inglês (WordNet e GCIDE), Português–Inglês, Inglês–Português,
  Outros (bases dictd instaladas pelo usuário) e Wikipédia (só ao clicar e só se ligada nos Ajustes; vem desligada).
- Verbetes com a tipografia do Mac; as palavras dos verbetes são links. Voltar e Avançar (⌘[ ⌘]),
  tamanho do texto (⌘+ ⌘−), Ajustes (⌘,) com as fontes ligadas.
- macbook-dicionario --consultar [texto]: pega o texto escolhido (seleção PRIMÁRIA do X11) e abre um balão
  junto do ponteiro com a definição e "Abrir no Dicionário", como o Consultar do Mac (⌃⌘D ou toque com três dedos).
O motor (índice e formatação) fica em fontes.py, instalado em /usr/local/share/pomar/dicionario/.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

T0 = time.time()
AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, '/usr/local/share/pomar/dicionario', os.path.join(AQUI, '..', 'comum')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import fontes as F                     # noqa: E402

from PyQt5.QtCore import (QEvent, QObject, QPoint, QPointF, QRectF, QSize, QThread, QTimer, QUrl, Qt,  # noqa: E402
                          pyqtSignal, pyqtSlot)
from PyQt5.QtGui import (QClipboard, QColor, QCursor, QDesktopServices, QFont, QFontMetrics, QIcon,  # noqa: E402
                         QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap)
from PyQt5.QtWidgets import (QAction, QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout,  # noqa: E402
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QPushButton, QTextBrowser,
                             QVBoxLayout, QWidget)

__version__ = '1.0.0'
NOME = 'Dicionário'
CONFIG = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'macbook-dicionario.json')
APARENCIA = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'macbook-aparencia')
SERIF = 'P052, Palatino Linotype, Palatino, Noto Serif, DejaVu Serif, serif'
SANS = 'Inter, Ubuntu Sans, Noto Sans, DejaVu Sans, sans-serif'
PADRAO_CFG = {'tamanho': 15, 'desligadas': [], 'wikipedia': False, 'wiki_idioma': 'pt', 'aba': 'todos'}


def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(APARENCIA) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        app = QApplication.instance()
        return bool(app) and app.palette().color(QPalette.Window).lightness() < 128


class Cores:
    def __init__(self, escuro):
        self.escuro = escuro
        if escuro:
            self.fundo, self.barra, self.lateral = QColor('#1e1e1e'), QColor('#2c2c2e'), QColor('#262628')
            self.texto, self.sub, self.linha = QColor('#f2f2f7'), QColor('#98989d'), QColor(255, 255, 255, 30)
            self.campo, self.link = QColor('#3a3a3c'), QColor('#64a8ff')
        else:
            self.fundo, self.barra, self.lateral = QColor('#ffffff'), QColor('#f2f2f4'), QColor('#ececef')
            self.texto, self.sub, self.linha = QColor('#1c1c1e'), QColor('#6e6e73'), QColor(0, 0, 0, 28)
            self.campo, self.link = QColor('#ffffff'), QColor('#0a64d8')


def ler_cfg():
    cfg = dict(PADRAO_CFG)
    try:
        with open(CONFIG) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def gravar_cfg(cfg):
    try:
        tmp = CONFIG + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CONFIG)
    except OSError:
        pass


def limpar_selecao(t):
    """Do texto escolhido sai a palavra (ou expressão curta) a consultar."""
    t = ' '.join((t or '').split())
    t = t.strip(' \t.,;:!?¿¡"\'“”‘’«»()[]{}<>…—–-*/\\|')
    if len(t) > 60:
        t = t.split(' ')[0]
    return t


def html_verbetes(dic, palavra, aba, cfg, cores, tam):
    """A página do verbete: título grande, e cada fonte com o nome em versalete, como no Dicionário do Mac."""
    ativas = [f['id'] for f in dic.fontes if f['id'] not in cfg.get('desligadas', [])]
    vs = dic.verbetes(palavra, aba, ativas)
    corpo = []
    fonte_ant = None
    for f, w, t in vs:
        if f['id'] != fonte_ant:
            corpo.append(f'<p class="fonte">{html.escape(f["nome"].upper())}</p>')
            fonte_ant = f['id']
        corpo.append(f'<h1>{html.escape(w)}</h1>')
        corpo.append(F.formatar(f, w, t))
    if not vs:
        corpo.append(f'<h1>{html.escape(palavra)}</h1>')
        perto = [w for w in dic.parecidas(palavra) if w.lower() != palavra.lower()]
        nome_aba = dict(F.ABAS).get(aba, '')
        onde = '' if aba == 'todos' else f' em {html.escape(nome_aba)}'
        corpo.append(f'<p class="nada">Nenhum resultado{onde}.</p>')
        if perto:
            corpo.append('<p class="nada">Você quis dizer: ' + ', '.join(F._link(w) for w in perto) + '?</p>')
    css = estilo_html(cores, tam)
    return f'<html><head><style>{css}</style></head><body>{"".join(corpo)}</body></html>', bool(vs)


def estilo_html(c, tam):
    sub = c.sub.name()
    return f"""
        body {{ font-family: {SERIF}; font-size: {tam}px; color: {c.texto.name()}; }}
        h1 {{ font-family: {SERIF}; font-size: {round(tam * 2.1)}px; font-weight: 600; margin: 4px 0 4px 0; }}
        p.fonte {{ font-family: {SANS}; font-size: {round(tam * 0.72)}px; font-weight: 600; color: {sub};
                  margin-top: 22px; margin-bottom: 0; }}
        p.pron {{ font-family: {SANS}; font-size: {round(tam * 0.9)}px; color: {sub}; margin: 0 0 6px 0; }}
        p.classe, span.classe {{ font-style: italic; font-weight: 600; color: {c.texto.name()}; }}
        p.classe {{ margin: 12px 0 2px 0; }}
        ol.sentidos {{ margin-top: 2px; margin-left: 0px; -qt-list-indent: 1; }}
        li {{ margin-bottom: 7px; line-height: 135%; }}
        span.ex {{ font-style: italic; color: {sub}; }}
        span.rot {{ font-family: {SANS}; font-size: {round(tam * 0.68)}px; font-weight: 600; color: {sub}; }}
        span.etim {{ color: {sub}; }}
        span.nota {{ font-style: italic; color: {sub}; }}
        p.trad {{ font-size: {round(tam * 1.1)}px; }}
        p.nada {{ font-family: {SANS}; color: {sub}; }}
        a {{ color: {c.link.name()}; text-decoration: none; }}
    """


# ---------------------------------------------------------------- símbolos e botões
def simbolo(nome, cor, tam=18):
    px = QPixmap(tam * 2, tam * 2)
    px.setDevicePixelRatio(2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tam / 24, tam / 24)
    p.setPen(QPen(cor, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if nome == 'voltar':
        p.drawLine(QPointF(15, 5), QPointF(8, 12))
        p.drawLine(QPointF(8, 12), QPointF(15, 19))
    elif nome == 'avancar':
        p.drawLine(QPointF(9, 5), QPointF(16, 12))
        p.drawLine(QPointF(16, 12), QPointF(9, 19))
    elif nome in ('menor', 'maior'):
        f = QFont()
        f.setPixelSize(11 if nome == 'menor' else 17)
        p.setFont(f)
        p.drawText(QRectF(0, 0, 24, 24), Qt.AlignCenter, 'A')
    elif nome == 'lupa':
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    elif nome == 'livro':                # o ícone do app no balão
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(5, 3, 14, 18), 2, 2)
        p.drawPath(cam)
        p.drawLine(QPointF(8, 3), QPointF(8, 21))
        p.drawText(QRectF(8, 4, 11, 15), Qt.AlignCenter, 'Aa')
    p.end()
    return px


class Botao(QWidget):
    clicado = pyqtSignal()

    def __init__(self, nome, dica):
        super().__init__()
        self.nome = nome
        self.setFixedSize(30, 26)
        self.setToolTip(dica)
        self.setAccessibleName(dica)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = Cores(tema_escuro())
        if not self.isEnabled():
            p.setOpacity(0.3)
        if self.underMouse() and self.isEnabled():
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
            p.fillPath(cam, QColor(128, 128, 128, 50))
        p.drawPixmap(6, 4, simbolo(self.nome, c.texto, 18))

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.pos()) and self.isEnabled():
            self.clicado.emit()


class Abas(QWidget):
    """Controle segmentado das fontes (como no Dicionário do Mac)."""
    mudou = pyqtSignal(str)

    def __init__(self, abas):
        super().__init__()
        self.abas = abas
        self.atual = abas[0][0]
        self.setFixedHeight(26)
        self._rets = []
        self.setCursor(Qt.PointingHandCursor)

    def definir_abas(self, abas):
        self.abas = abas
        if self.atual not in [k for k, _ in abas]:
            self.atual = abas[0][0]
        self.updateGeometry()
        self.update()

    def _fonte(self):
        f = QFont(self.font())
        f.setPixelSize(12)
        return f

    def sizeHint(self):
        fm = QFontMetrics(self._fonte())
        return QSize(sum(fm.horizontalAdvance(n) + 22 for _, n in self.abas) + 4, 26)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = Cores(tema_escuro())
        f = self._fonte()
        p.setFont(f)
        fm = QFontMetrics(f)
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        p.fillPath(cam, QColor(118, 118, 128, 50 if c.escuro else 30))
        x = 2
        self._rets = []
        for k, n in self.abas:
            w = fm.horizontalAdvance(n) + 22
            r = QRectF(x, 2, w, self.height() - 4)
            self._rets.append((k, r))
            if k == self.atual:
                cc = QPainterPath()
                cc.addRoundedRect(r, 5.5, 5.5)
                p.fillPath(cc, QColor('#636366') if c.escuro else QColor('#ffffff'))
                p.setPen(QPen(QColor(0, 0, 0, 25), 0.6))
                p.drawPath(cc)
            p.setPen(c.texto)
            p.drawText(r, Qt.AlignCenter, n)
            x += w
        self._rets = self._rets

    def mousePressEvent(self, e):
        for k, r in self._rets:
            if r.contains(QPointF(e.pos())):
                self.escolher(k)

    def escolher(self, k):
        if k != self.atual:
            self.atual = k
            self.update()
            self.mudou.emit(k)


class Faixa(QWidget):
    def paintEvent(self, e):
        p = QPainter(self)
        c = Cores(tema_escuro())
        p.fillRect(self.rect(), c.barra)
        p.setPen(QColor(0, 0, 0, 110) if c.escuro else QColor(0, 0, 0, 40))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


# ---------------------------------------------------------------- Wikipédia (só quando o usuário pede)
class BuscaWiki(QThread):
    pronto = pyqtSignal(str, object)          # palavra, dict ou str (erro)

    def __init__(self, palavra, idioma='pt'):
        super().__init__()
        self.palavra, self.idioma = palavra, idioma

    def run(self):
        import urllib.parse
        import urllib.request
        url = (f'https://{self.idioma}.wikipedia.org/api/rest_v1/page/summary/'
               + urllib.parse.quote(self.palavra.replace(' ', '_')))
        req = urllib.request.Request(url, headers={'User-Agent': 'macbook-dicionario/1.0', 'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                self.pronto.emit(self.palavra, json.loads(r.read().decode('utf-8')))
        except Exception as e:
            self.pronto.emit(self.palavra, str(e))


def html_wiki(dados, palavra, cores, tam):
    css = estilo_html(cores, tam)
    if isinstance(dados, str):
        corpo = (f'<h1>{html.escape(palavra)}</h1><p class="nada">Não foi possível consultar a Wikipédia '
                 f'({html.escape(dados[:80])}).</p>')
    else:
        tit = dados.get('title') or palavra
        ext = dados.get('extract') or ''
        desc = dados.get('description') or ''
        link = (dados.get('content_urls') or {}).get('desktop', {}).get('page', '')
        corpo = f'<p class="fonte">WIKIPÉDIA</p><h1>{html.escape(tit)}</h1>'
        if desc:
            corpo += f'<p class="pron">{html.escape(desc)}</p>'
        corpo += f'<p>{html.escape(ext)}</p>'
        if link:
            corpo += f'<p><a href="{html.escape(link, quote=True)}">Ler mais na Wikipédia</a></p>'
    return f'<html><head><style>{css}</style></head><body>{corpo}</body></html>'


def html_wiki_desligada(cores, tam):
    css = estilo_html(cores, tam)
    return (f'<html><head><style>{css}</style></head><body><p class="fonte">WIKIPÉDIA</p>'
            '<p class="nada">A consulta à Wikipédia usa a internet e está desligada.</p>'
            '<p><a href="ajustes:">Ligar em Dicionário ▸ Ajustes…</a></p></body></html>')


# ---------------------------------------------------------------- a janela
class Dicionario(QMainWindow):
    def __init__(self, dic=None, palavra=None):
        super().__init__()
        self.cfg = ler_cfg()
        self.dic = dic or F.Dicionario()
        self.hist, self.pos_hist = [], -1
        self.palavra = None
        self.wiki = None
        self.wiki_cache = {}
        self.resize(1040, 660)
        self.setMinimumSize(560, 360)
        self.setWindowTitle(NOME)
        self._montar()
        self._menus()
        self._estilo()
        if palavra:
            self.consultar(palavra)
        else:
            self._redesenhar()

    def _montar(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        barra = Faixa()
        barra.setFixedHeight(44)
        h = QHBoxLayout(barra)
        h.setContentsMargins(10, 4, 10, 4)
        h.setSpacing(2)
        self.b_voltar = Botao('voltar', 'Voltar (⌘[)')
        self.b_voltar.clicado.connect(self.voltar)
        self.b_avancar = Botao('avancar', 'Avançar (⌘])')
        self.b_avancar.clicado.connect(self.avancar)
        self.b_menor = Botao('menor', 'Diminuir o texto (⌘−)')
        self.b_menor.clicado.connect(lambda: self.tamanho(-1))
        self.b_maior = Botao('maior', 'Aumentar o texto (⌘+)')
        self.b_maior.clicado.connect(lambda: self.tamanho(+1))
        for b in (self.b_voltar, self.b_avancar):
            h.addWidget(b)
        h.addSpacing(6)
        for b in (self.b_menor, self.b_maior):
            h.addWidget(b)
        h.addStretch(1)
        self.abas = Abas(self._abas())
        self.abas.atual = self.cfg.get('aba', 'todos') if self.cfg.get('aba') in [k for k, _ in self._abas()] else 'todos'
        self.abas.mudou.connect(self._aba_mudou)
        h.addWidget(self.abas)
        h.addStretch(1)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.setFixedWidth(210)
        self.busca.addAction(QIcon(simbolo('lupa', QColor(140, 140, 146), 16)), QLineEdit.LeadingPosition)
        self.busca.textEdited.connect(self._digitou)
        self.busca.returnPressed.connect(self._enter)
        self.busca.installEventFilter(self)
        h.addWidget(self.busca)
        v.addWidget(barra)
        corpo = QHBoxLayout()
        corpo.setSpacing(0)
        self.lista = QListWidget()
        self.lista.setObjectName('lista')
        self.lista.setFixedWidth(210)
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.itemClicked.connect(lambda it: self.consultar(it.text(), de_lista=True))
        self.lista.currentItemChanged.connect(self._sugestao_atual)
        self.lista.hide()
        corpo.addWidget(self.lista)
        self.texto = QTextBrowser()
        self.texto.setObjectName('texto')
        self.texto.setFrameShape(QFrame.NoFrame)
        self.texto.setOpenLinks(False)
        self.texto.anchorClicked.connect(self._link)
        self.texto.document().setDocumentMargin(28)
        corpo.addWidget(self.texto, 1)
        v.addLayout(corpo, 1)
        self.setCentralWidget(central)
        self.tempo = QTimer(self, singleShot=True, interval=120)
        self.tempo.timeout.connect(self._sugerir)

    def _abas(self):
        tem = {f['aba'] for f in self.dic.fontes}
        return [(k, n) for k, n in F.ABAS if k in ('todos', 'wiki') or k in tem]

    def _menus(self):
        def acao(menu, nome, atalhos, f):
            a = QAction(nome, self)
            if atalhos:
                a.setShortcuts([QKeySequence(x) for x in (atalhos if isinstance(atalhos, list) else [atalhos])])
            a.triggered.connect(lambda *_: f())
            menu.addAction(a)
            self.addAction(a)
            return a
        b = self.menuBar()
        m = b.addMenu(NOME)
        acao(m, 'Ajustes…', 'Ctrl+,', self.ajustes)
        m.addSeparator()
        acao(m, f'Sair do {NOME}', 'Ctrl+Q', self.close)
        m = b.addMenu('Arquivo')
        acao(m, 'Nova Janela', 'Ctrl+N', lambda: nova_janela(self.dic))
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        m = b.addMenu('Editar')
        acao(m, 'Copiar', ['Ctrl+C', 'Ctrl+Insert'], self.copiar)
        acao(m, 'Selecionar Tudo', 'Ctrl+A', lambda: self.texto.selectAll())
        m.addSeparator()
        acao(m, 'Buscar', ['Ctrl+F', 'Ctrl+L'], lambda: (self.busca.setFocus(), self.busca.selectAll()))
        m = b.addMenu('Ir')
        acao(m, 'Voltar', ['Ctrl+[', 'Alt+Left'], self.voltar)
        acao(m, 'Avançar', ['Ctrl+]', 'Alt+Right'], self.avancar)
        m.addSeparator()
        for k, (ab, nome) in enumerate(self._abas()):
            acao(m, nome, f'Ctrl+{k + 1}' if k < 9 else None, lambda ab=ab: self.abas.escolher(ab))
        m = b.addMenu('Visualizar')
        acao(m, 'Aumentar Texto', ['Ctrl++', 'Ctrl+=', 'Ctrl+Num++'], lambda: self.tamanho(+1))
        acao(m, 'Diminuir Texto', ['Ctrl+-', 'Ctrl+Num+-'], lambda: self.tamanho(-1))
        acao(m, 'Tamanho Normal', 'Ctrl+0', lambda: self.tamanho(0))
        m = b.addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)

    def _estilo(self):
        c = Cores(tema_escuro())
        self.setStyleSheet(f"""
            QListWidget#lista {{ background: {c.lateral.name()}; color: {c.texto.name()}; border: none; outline: none;
                font-size: 13px; padding-top: 6px; }}
            QListWidget#lista::item {{ padding: 4px 10px; border-radius: 5px; margin: 0 6px; }}
            QListWidget#lista::item:selected {{ background: #0a84ff; color: white; }}
            QTextBrowser#texto {{ background: {c.fundo.name()}; color: {c.texto.name()}; border: none; }}
            QLineEdit#busca {{ background: {c.campo.name()}; color: {c.texto.name()}; border: 1px solid
                {'#4a4a4e' if c.escuro else '#d0d0d6'}; border-radius: 7px; padding: 3px 6px; font-size: 13px; }}
        """)
        self._redesenhar()

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_est', 0):
            self._est = 1
            self._estilo()
            self._est = 0
        super().changeEvent(e)

    # ---------- busca e sugestões
    def eventFilter(self, o, e):
        if o is self.busca and e.type() == QEvent.KeyPress and self.lista.isVisible() and self.lista.count():
            if e.key() in (Qt.Key_Down, Qt.Key_Up):
                r = self.lista.currentRow() + (1 if e.key() == Qt.Key_Down else -1)
                self.lista.setCurrentRow(max(0, min(self.lista.count() - 1, r)))
                return True
        return super().eventFilter(o, e)

    def _digitou(self, t):
        self.tempo.start()

    def _sugerir(self):
        t = self.busca.text().strip()
        self.lista.blockSignals(True)
        self.lista.clear()
        if t:
            for w in self.dic.sugestoes(t):
                self.lista.addItem(QListWidgetItem(w))
        self.lista.blockSignals(False)
        self.lista.setVisible(bool(t) and self.lista.count() > 0)
        if self.lista.count():
            self.lista.setCurrentRow(0)          # mostra já o primeiro, como o Mac

    def _sugestao_atual(self, it, _ant=None):
        if it is not None:
            self.mostrar(it.text())

    def _enter(self):
        t = self.busca.text().strip()
        if not t:
            return
        it = self.lista.currentItem()
        self.consultar(it.text() if it is not None and self.lista.isVisible() else t)

    # ---------- consultar e mostrar
    def consultar(self, palavra, de_lista=False):
        palavra = palavra.strip()
        if not palavra:
            return
        if self.pos_hist < 0 or self.hist[self.pos_hist] != palavra:
            del self.hist[self.pos_hist + 1:]
            self.hist.append(palavra)
            self.pos_hist = len(self.hist) - 1
        if not de_lista and self.busca.text().strip() != palavra:
            self.busca.setText(palavra)
            self._sugerir()
        self.mostrar(palavra)

    def mostrar(self, palavra):
        self.palavra = palavra
        self.setWindowTitle(f'{palavra} — {NOME}' if palavra else NOME)
        self._redesenhar()
        self._botoes()

    def _redesenhar(self):
        if not hasattr(self, 'texto'):
            return
        c = Cores(tema_escuro())
        tam = self.cfg.get('tamanho', 15)
        if self.dic.vazio():
            self.texto.setHtml(f'<html><head><style>{estilo_html(c, tam)}</style></head><body><h1>{NOME}</h1>'
                               '<p class="nada">Nenhum dicionário instalado. Instale os pacotes mythes-pt-br, '
                               'dict-wn, dict-gcide, dict-freedict-por-eng e dict-freedict-eng-por.</p></body></html>')
            return
        if not self.palavra:
            self._inicio()
            return
        aba = self.abas.atual
        if aba == 'wiki':
            if not self.cfg.get('wikipedia'):
                self.texto.setHtml(html_wiki_desligada(c, tam))
            elif self.palavra in self.wiki_cache:
                self.texto.setHtml(html_wiki(self.wiki_cache[self.palavra], self.palavra, c, tam))
            else:
                self.texto.setHtml(f'<html><head><style>{estilo_html(c, tam)}</style></head><body>'
                                   f'<p class="fonte">WIKIPÉDIA</p><h1>{html.escape(self.palavra)}</h1>'
                                   '<p class="nada">Consultando…</p></body></html>')
                self._buscar_wiki(self.palavra)
            return
        h, _ = html_verbetes(self.dic, self.palavra, aba, self.cfg, c, tam)
        self.texto.setHtml(h)
        self.texto.verticalScrollBar().setValue(0)

    def _inicio(self):
        c = Cores(tema_escuro())
        tam = self.cfg.get('tamanho', 15)
        fontes = ''.join(f'<li>{html.escape(f["nome"])}</li>' for f in self.dic.fontes)
        self.texto.setHtml(f'<html><head><style>{estilo_html(c, tam)}</style></head><body><h1>{NOME}</h1>'
                           '<p class="nada">Digite uma palavra no campo de busca. Para consultar uma palavra em '
                           'qualquer app, escolha-a e use ⌃⌘D.</p>'
                           f'<p class="fonte">DICIONÁRIOS INSTALADOS</p><ul>{fontes}</ul></body></html>')

    def _buscar_wiki(self, palavra):
        if self.wiki is not None and self.wiki.isRunning():
            return
        self.wiki = BuscaWiki(palavra, self.cfg.get('wiki_idioma', 'pt'))
        self.wiki.pronto.connect(self._wiki_pronta)
        self.wiki.start()

    def _wiki_pronta(self, palavra, dados):
        self.wiki_cache[palavra] = dados
        if self.palavra == palavra and self.abas.atual == 'wiki':
            self._redesenhar()
        elif self.abas.atual == 'wiki' and self.palavra not in self.wiki_cache:
            self._buscar_wiki(self.palavra)

    def _aba_mudou(self, k):
        self.cfg['aba'] = k
        gravar_cfg(self.cfg)
        self._redesenhar()

    def _link(self, url):
        u = url.toString()
        if u.startswith('palavra:'):
            self.consultar(QUrl.fromPercentEncoding(u[8:].encode()))
        elif u.startswith('ajustes:'):
            self.ajustes()
        elif u.startswith('http'):
            QDesktopServices.openUrl(url)

    # ---------- histórico, tamanho, copiar
    def _botoes(self):
        self.b_voltar.setEnabled(self.pos_hist > 0)
        self.b_avancar.setEnabled(self.pos_hist < len(self.hist) - 1)

    def voltar(self):
        if self.pos_hist > 0:
            self.pos_hist -= 1
            self._ir_hist()

    def avancar(self):
        if self.pos_hist < len(self.hist) - 1:
            self.pos_hist += 1
            self._ir_hist()

    def _ir_hist(self):
        w = self.hist[self.pos_hist]
        self.busca.setText(w)
        self._sugerir()
        self.mostrar(w)

    def tamanho(self, d):
        t = self.cfg.get('tamanho', 15)
        t = 15 if d == 0 else max(11, min(30, t + d * 2))
        self.cfg['tamanho'] = t
        gravar_cfg(self.cfg)
        self._redesenhar()

    def copiar(self):
        if self.busca.hasFocus():
            self.busca.copy()
            return
        t = self.texto.textCursor().selectedText()
        if t:
            QApplication.clipboard().setText(t.replace('\u2029', '\n'))

    def ajustes(self):
        dlg = Ajustes(self, self.dic, self.cfg)
        if dlg.exec_() == QDialog.Accepted:
            self.cfg = dlg.cfg
            gravar_cfg(self.cfg)
            self._redesenhar()
        return dlg


class Ajustes(QDialog):
    def __init__(self, pai, dic, cfg):
        super().__init__(pai)
        self.setWindowTitle('Ajustes')
        self.cfg = dict(cfg)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        t = QLabel('<b>Dicionários</b>')
        v.addWidget(t)
        self.caixas = {}
        for f in dic.fontes:
            c = QCheckBox(f['nome'])
            c.setChecked(f['id'] not in cfg.get('desligadas', []))
            self.caixas[f['id']] = c
            v.addWidget(c)
        v.addSpacing(10)
        v.addWidget(QLabel('<b>Wikipédia</b>'))
        self.wiki = QCheckBox('Consultar a Wikipédia pela internet (só ao clicar na aba)')
        self.wiki.setChecked(bool(cfg.get('wikipedia')))
        v.addWidget(self.wiki)
        h = QHBoxLayout()
        h.addWidget(QLabel('Idioma:'))
        self.idioma = QComboBox()
        for k, n in (('pt', 'Português'), ('en', 'Inglês'), ('es', 'Espanhol')):
            self.idioma.addItem(n, k)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(cfg.get('wiki_idioma', 'pt'))))
        h.addWidget(self.idioma)
        h.addStretch(1)
        v.addLayout(h)
        nota = QLabel('Sem a Wikipédia ligada, o Dicionário nunca usa a internet.')
        nota.setStyleSheet('color: #8e8e93; font-size: 11px;')
        v.addWidget(nota)
        b = QHBoxLayout()
        b.addStretch(1)
        c = QPushButton('Cancelar')
        c.clicked.connect(self.reject)
        ok = QPushButton('OK')
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        b.addWidget(c)
        b.addWidget(ok)
        v.addLayout(b)

    def accept(self):
        self.cfg['desligadas'] = [k for k, c in self.caixas.items() if not c.isChecked()]
        self.cfg['wikipedia'] = self.wiki.isChecked()
        self.cfg['wiki_idioma'] = self.idioma.currentData()
        super().accept()


JANELAS = []


def nova_janela(dic=None, palavra=None):
    j = Dicionario(dic, palavra)
    JANELAS.append(j)
    j.show()
    j.raise_()
    j.activateWindow()
    if not palavra:
        j.busca.setFocus()
    return j


# ---------------------------------------------------------------- o balão do Consultar (⌃⌘D)
class Balao(QWidget):
    """Balão junto ao ponteiro com a definição curta e "Abrir no Dicionário" (some ao clicar fora ou Esc)."""
    abrir = pyqtSignal(str)

    def __init__(self, dic, palavra):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.dic, self.palavra = dic, palavra
        self.c = Cores(tema_escuro())
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 10)
        v.setSpacing(4)
        self.titulo = QLabel()
        self.titulo.setStyleSheet(f'color: {self.c.texto.name()}; font-family: {SERIF.split(",")[0]};'
                                  f' font-size: 24px; font-weight: 600;')
        v.addWidget(self.titulo)
        self.corpo = QTextBrowser()
        self.corpo.setFrameShape(QFrame.NoFrame)
        self.corpo.setOpenLinks(False)
        self.corpo.anchorClicked.connect(lambda u: self._palavra(QUrl.fromPercentEncoding(u.toString()[8:].encode()))
                                         if u.toString().startswith('palavra:') else None)
        self.corpo.setStyleSheet('background: transparent; border: none;')
        self.corpo.viewport().setAutoFillBackground(False)
        self.corpo.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.corpo.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)     # rola pelo trackpad, como no Mac
        v.addWidget(self.corpo, 1)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f'background: {"rgba(255,255,255,0.12)" if self.c.escuro else "rgba(0,0,0,0.10)"};')
        v.addWidget(sep)
        h = QHBoxLayout()
        self.b_abrir = QPushButton(f'Abrir no {NOME}')
        self.b_abrir.setFlat(True)
        self.b_abrir.setCursor(Qt.PointingHandCursor)
        self.b_abrir.setStyleSheet(f'QPushButton {{ color: {self.c.link.name()}; border: none; font-size: 13px;'
                                   ' text-align: left; padding: 4px 0; }')
        self.b_abrir.clicked.connect(lambda: self.abrir.emit(self.palavra))
        h.addWidget(self.b_abrir)
        h.addStretch(1)
        v.addLayout(h)
        self.resize(400, 280)
        self._palavra(palavra)

    def _palavra(self, palavra):
        self.palavra = palavra
        self.titulo.setText(html.escape(palavra) or NOME)
        tam = 14
        css = estilo_html(self.c, tam)
        vs = self.dic.resumo(palavra) if palavra else None
        if not vs:
            perto = self.dic.parecidas(palavra) if palavra else []
            txt = 'Nenhum resultado.' if palavra else 'Escolha uma palavra e use ⌃⌘D.'
            if perto:
                txt += ' Você quis dizer: ' + ', '.join(F._link(w) for w in perto) + '?'
            self.corpo.setHtml(f'<html><head><style>{css}</style></head><body><p class="nada">{txt}</p></body></html>')
            self.encontrado = False
            self._ajustar_altura()
            return
        self.encontrado = True
        partes = []
        vistos = 0
        for f, w, t in vs:
            if vistos >= 2:
                break
            defs = F.primeira_definicao(f, w, t, limite=3)
            if not defs:
                continue
            vistos += 1
            partes.append(f'<p class="fonte">{html.escape(f["nome"].upper())}</p>')
            partes.append('<ol class="sentidos">' + ''.join(f'<li>{html.escape(d)}</li>' for d in defs) + '</ol>')
        self.corpo.setHtml(f'<html><head><style>{css}</style></head><body>{"".join(partes)}</body></html>')
        self._ajustar_altura()

    def _ajustar_altura(self):
        """O balão cresce com o verbete (até um limite; o resto rola pelo trackpad)."""
        d = self.corpo.document()
        d.setTextWidth(self.width() - 36)
        h = int(d.size().height()) + 4
        self.corpo.setFixedHeight(max(40, min(300, h)))
        self.adjustSize()
        self.resize(400, self.sizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        p.fillPath(cam, QColor(44, 44, 46, 250) if self.c.escuro else QColor(252, 252, 253, 252))
        p.setPen(QPen(QColor(255, 255, 255, 40) if self.c.escuro else QColor(0, 0, 0, 45), 1))
        p.drawPath(cam)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.abrir.emit(self.palavra)
        else:
            super().keyPressEvent(e)

    def mostrar_perto(self, pos):
        """Abaixo do ponteiro (ou acima, se não couber), sempre dentro da tela."""
        tela = QApplication.screenAt(pos) or QApplication.primaryScreen()
        g = tela.availableGeometry()
        x = min(max(g.left() + 8, pos.x() - 40), g.right() - self.width() - 8)
        y = pos.y() + 22
        if y + self.height() > g.bottom() - 8:
            y = max(g.top() + 8, pos.y() - self.height() - 12)
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()


def selecao_primaria():
    cb = QApplication.clipboard()
    t = cb.text(QClipboard.Selection) if cb.supportsSelection() else ''
    return t or ''


def consultar(app, texto=None, dic=None):
    """O fluxo do ⌃⌘D: texto escolhido → balão perto do ponteiro → "Abrir no Dicionário"."""
    palavra = limpar_selecao(texto if texto is not None else selecao_primaria())
    dic = dic or F.Dicionario()
    b = Balao(dic, palavra)

    def abrir(w):
        b.close()
        if not enviar_a_janela_aberta(w):
            servir(app, dic)
            try:
                import macmenu
                macmenu.instalar(app)
            except ImportError:
                pass
            nova_janela(dic, w)
    b.abrir.connect(abrir)
    b.mostrar_perto(QCursor.pos())
    if os.environ.get('MACBOOK_DICIONARIO_TEMPO'):
        QTimer.singleShot(0, lambda: print(f'balao: {1000 * (time.time() - T0):.0f} ms desde o import; '
                                           f'agora={time.time():.3f}', file=sys.stderr, flush=True))
    return b


# ---------------------------------------------------------------- residente e instância única
# O lançador macbook-dicionario (só biblioteca padrão) manda uma linha JSON para este socket: com o residente no ar,
# o balão do ⌃⌘D aparece em poucos milissegundos (sem ele, subir o Python com o Qt leva perto de 1 s).
def caminho_socket():
    return os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', f'macbook-dicionario-{os.getuid()}.sock')


def enviar_a_janela_aberta(palavra):
    import socket
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            s.connect(caminho_socket())
            s.sendall(json.dumps({'cmd': 'janela', 'texto': palavra or ''}).encode() + b'\n')
        return True
    except OSError:
        return False


def residente_no_ar():
    import socket
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            s.connect(caminho_socket())
        return True
    except OSError:
        return False


class Servidor:
    """Atende o lançador: {"cmd": "consultar"|"janela", "texto": ...}."""

    def __init__(self, app, dic):
        from PyQt5.QtNetwork import QLocalServer
        self.app, self.dic = app, dic
        self.balao = None
        c = caminho_socket()
        QLocalServer.removeServer(c)
        self.srv = QLocalServer(app)
        self.srv.newConnection.connect(self._chegou)
        self.ok = self.srv.listen(c)

    def _chegou(self):
        c = self.srv.nextPendingConnection()
        buf = []

        def ler():
            buf.append(bytes(c.readAll()))
            if b'\n' in b''.join(buf):
                try:
                    pedido = json.loads(b''.join(buf).decode('utf-8', 'replace').strip())
                except ValueError:
                    pedido = {}
                c.disconnectFromServer()
                self.atender(pedido)
        c.readyRead.connect(ler)

    def atender(self, pedido):
        cmd, texto = pedido.get('cmd'), pedido.get('texto')
        if cmd == 'consultar':
            if self.balao is not None:
                try:
                    self.balao.close()
                except RuntimeError:
                    pass
            self.balao = consultar(self.app, texto if texto else None, self.dic)
            return self.balao
        j = next((x for x in JANELAS if x.isVisible()), None)
        if j is None:
            j = nova_janela(self.dic, texto or None)
        elif texto:
            j.consultar(texto)
        j.showNormal()
        j.raise_()
        j.activateWindow()
        if shutil.which('wmctrl'):
            subprocess.call(['wmctrl', '-ia', hex(int(j.winId()))], stderr=subprocess.DEVNULL)
        return j


SERVIDOR = None


class Atalho(QObject):
    """⌃⌘D atendido pelo residente direto do kglobalaccel (D-Bus), como o Emoji e Símbolos: sem abrir processo.
    Aparece em Configurações ▸ Atalhos como "Dicionário ▸ Consultar", e o usuário pode trocá-lo."""
    COMPONENTE, ACAO = 'macbook-dicionario', 'consultar'
    TECLA = int(Qt.ControlModifier | Qt.MetaModifier) | Qt.Key_D        # o keyd entrega ⌃⌘D assim
    acionado = pyqtSignal()

    def __init__(self, bus=None):
        super().__init__()
        from PyQt5.QtDBus import QDBusConnection
        self.bus = bus or QDBusConnection.sessionBus()
        self.ok = False
        self._caminho = None
        # o kglobalaccel esquece quem está presente ao reiniciar (instalação, troca de atalhos): o componente fica
        # inativo e a tecla não chega mais. Como os apps do KDE, registra de novo quando ele volta ao barramento.
        from PyQt5.QtDBus import QDBusServiceWatcher
        self.vigia = QDBusServiceWatcher('org.kde.kglobalaccel', self.bus,
                                         QDBusServiceWatcher.WatchForRegistration, self)
        self.vigia.serviceRegistered.connect(lambda _n: QTimer.singleShot(300, self.registrar))

    def ident(self):
        return [self.COMPONENTE, self.ACAO, NOME, 'Consultar']

    def registrar(self):
        from PyQt5.QtCore import QMetaType
        from PyQt5.QtDBus import QDBusArgument, QDBusInterface, QDBusMessage
        k = QDBusInterface('org.kde.kglobalaccel', '/kglobalaccel', 'org.kde.KGlobalAccel', self.bus)
        if not k.isValid():
            return False

        def lista(valores, tipo):             # 'as' e 'ai' (uma lista do Python iria como 'av')
            a = QDBusArgument()
            a.beginArray(tipo)
            for v in valores:
                a.add(v, tipo)
            a.endArray()
            return a

        def ident():
            return lista(self.ident(), QMetaType.QString)
        k.call('doRegister', ident())
        # o padrão (IsDefault|NoAutoloading) e o atual, respeitando o que o usuário já escolheu (SetPresent)
        k.call('setShortcut', ident(), lista([self.TECLA], QMetaType.Int), QDBusArgument(1 | 4, QMetaType.UInt))
        k.call('setShortcut', ident(), lista([self.TECLA], QMetaType.Int), QDBusArgument(2, QMetaType.UInt))
        r = k.call('getComponent', self.COMPONENTE)
        if r.type() != QDBusMessage.ReplyMessage or not r.arguments():
            return False
        caminho = r.arguments()[0]
        caminho = caminho.path() if hasattr(caminho, 'path') else str(caminho)
        if caminho != self._caminho:          # liga o sinal uma vez só (o caminho não muda ao registrar de novo)
            self.ok = self.bus.connect('org.kde.kglobalaccel', caminho, 'org.kde.kglobalaccel.Component',
                                       'globalShortcutPressed', self._apertou)
            self._caminho = caminho if self.ok else None
        return self.ok

    @pyqtSlot(str, str, 'qlonglong')
    def _apertou(self, componente, acao, _tempo):
        if componente == self.COMPONENTE and acao == self.ACAO:
            self.acionado.emit()


def servir(app, dic):
    global SERVIDOR
    if SERVIDOR is None:
        SERVIDOR = Servidor(app, dic)
    return SERVIDOR


def main():
    args = sys.argv[1:]
    if '--version' in args:
        print(f'macbook-dicionario {__version__}')
        return 0
    if '--indexar' in args:                   # na instalação: o índice de todas as fontes (alguns segundos)
        destino = args[args.index('--indexar') + 1] if len(args) > args.index('--indexar') + 1 else F.INDICE_SISTEMA
        fs = F.fontes_instaladas(pastas=['/usr/share/dictd'])
        if not fs:
            print('dicionario: nenhuma fonte instalada')
            return 0
        F.construir_indice(destino, fs)
        os.chmod(destino, 0o644)
        print(f'dicionario: índice com {len(fs)} fontes em {destino}')
        return 0
    for k, v in (('XDG_CURRENT_DESKTOP', 'KDE'), ('KDE_FULL_SESSION', 'true'), ('KDE_SESSION_VERSION', '5')):
        os.environ.setdefault(k, v)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setApplicationName(NOME)
    app.setDesktopFileName('macbook-dicionario')
    app.setWindowIcon(QIcon.fromTheme('accessories-dictionary'))
    livres = [a for a in args if not a.startswith('--')]
    if '--residente' in args:                 # no início da sessão: atende o ⌃⌘D e abre janelas na hora
        app.setQuitOnLastWindowClosed(False)
        try:
            import macmenu
            macmenu.instalar(app)
        except ImportError:
            pass
        if residente_no_ar():
            return 0                          # já há um residente: não rouba o socket dele (seriam dois ⌃⌘D)
        dic = F.Dicionario()
        srv = servir(app, dic)
        if not srv.ok:
            return 0
        atalho = Atalho()
        atalho.acionado.connect(lambda: srv.atender({'cmd': 'consultar'}))
        if not atalho.registrar():
            print('dicionario: kglobalaccel indisponível; o ⌃⌘D fica sem atalho', file=sys.stderr)
        return app.exec_()
    if '--consultar' in args:
        app.setQuitOnLastWindowClosed(False)
        dic = F.Dicionario()
        servir(app, dic)
        b = consultar(app, ' '.join(livres) if livres else None, dic)
        b.destroyed.connect(lambda: QTimer.singleShot(0, lambda: app.quit() if not any(
            j.isVisible() for j in JANELAS) else app.setQuitOnLastWindowClosed(True)))
        return app.exec_()
    palavra = ' '.join(livres) or None
    if enviar_a_janela_aberta(palavra or ''):
        return 0
    try:
        import macmenu
        macmenu.instalar(app)
    except ImportError:
        pass
    dic = F.Dicionario()
    servir(app, dic)                          # as próximas janelas e consultas vêm para este processo
    j = nova_janela(dic, palavra)
    if shutil.which('wmctrl'):
        QTimer.singleShot(250, lambda: subprocess.call(['wmctrl', '-ia', hex(int(j.winId()))], stderr=subprocess.DEVNULL))
    return app.exec_()


if __name__ == '__main__':
    sys.exit(main())
