#!/usr/bin/env python3
"""Testes do Dicionário, sem tela, com dicionários pequenos feitos na hora (dictzip de verdade e um tesauro MyThes).
Uso: python3 teste_dicionario.py [caminho/do/dicionario.py]     SO=trecho filtra os casos."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
BASE = Path(tempfile.mkdtemp(prefix='teste-dicionario-'))
for k, sub in (('XDG_CACHE_HOME', 'cache'), ('XDG_CONFIG_HOME', 'config'), ('XDG_RUNTIME_DIR', 'run'),
               ('XDG_DATA_HOME', 'dados')):
    os.environ[k] = str(BASE / sub)
    (BASE / sub).mkdir(mode=0o700)
os.environ['HOME'] = str(BASE)
os.environ['MACBOOK_APARENCIA'] = 'claro'
APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('dicionario.py'))
casos = []
B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'


def caso(f):
    casos.append(f)
    return f


def b64(n):
    s = ''
    while True:
        s = B64[n % 64] + s
        n //= 64
        if not n:
            return s


def dictzip(dados, destino, chlen=64):
    """Grava um .dict.dz de verdade (gzip com o campo RA e blocos com Z_FULL_FLUSH), em blocos pequenos de
    propósito: os verbetes atravessam blocos."""
    blocos = [dados[i:i + chlen] for i in range(0, len(dados), chlen)]
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    comp = []
    for b in blocos:
        comp.append(co.compress(b) + co.flush(zlib.Z_FULL_FLUSH))
    comp[-1] += co.flush(zlib.Z_FINISH)
    ra = struct.pack('<HHH', 1, chlen, len(comp)) + b''.join(struct.pack('<H', len(c)) for c in comp)
    extra = b'RA' + struct.pack('<H', len(ra)) + ra
    cab = b'\x1f\x8b\x08\x04' + b'\0\0\0\0' + b'\x02\x03' + struct.pack('<H', len(extra)) + extra
    corpo = b''.join(comp)
    fim = struct.pack('<II', zlib.crc32(dados) & 0xffffffff, len(dados) & 0xffffffff)
    Path(destino).write_bytes(cab + corpo + fim)


def base_dictd(pasta, nome, verbetes, curto=None):
    """verbetes: [(palavra, texto)] → nome.index + nome.dict.dz"""
    dados, idx = b'', []
    if curto:
        verbetes = [('00-database-short', f'00-database-short\n     {curto}\n')] + list(verbetes)
    for w, t in verbetes:
        b = t.encode('utf-8')
        idx.append(f'{w}\t{b64(len(dados))}\t{b64(len(b))}')
        dados += b
    Path(pasta, nome + '.index').write_text('\n'.join(sorted(idx, key=str.lower)) + '\n', encoding='utf-8')
    dictzip(dados, Path(pasta, nome + '.dict.dz'))
    return dados


WN = [
    ('apple', 'apple\n    n 1: fruit with red or yellow or green skin and sweet to tart\n         crisp whitish flesh\n'
              '    2: native Eurasian tree widely cultivated in many varieties for\n       its firm rounded edible '
              'fruits [syn: {apple}, {orchard apple\n       tree}, {Malus pumila}]\n'),
    ('apply', 'apply\n    v 1: put into service; make work or employ for a particular\n         purpose; "she applied '
              'her knowledge" [syn: {use}, {employ}]\n'),
    ('applet', 'applet\n    n 1: a small program\n'),
    ('run', 'run\n    n 1: a score in baseball\n    v 1: move fast by using one\'s feet; "Don\'t run--you\'ll be '
            'out of breath" [ant: {walk}]\n'),
    ('Apple', 'Apple\n    n 1: the company\n'),
]
GCIDE = [('Apple', 'Apple \\Ap"ple\\ ([a^]p"p\'l), n. [OE. appel, eppel, AS. [ae]ppel.]\n   1. The fleshy pome or '
                   'fruit of a rosaceous tree ({Pyrus\n      malus}).\n      [1913 Webster]\n\n   Note: The crab apple '
                   'is the original kind.\n         [1913 Webster]\n\n   2. (bot.) Any tree genus {Pyrus}.\n')]
POR_ENG = [('maçã', 'maçã /mɐsˈɐ̃/\napple\n'), ('maca', 'maca /ˈmakɐ/\nstretcher\n'), ('casa', 'casa /ˈkazɐ/\nhouse, home\n')]
ENG_POR = [('apple', 'apple /æpl/\nmaçã\n'), ('house', 'house /haʊs/\ncasa, lar\n')]
MYTHES = ['casa|2', '(Sinônimo)lar|lar|casa|domicílio|residência|morada',
          '(Sinônimo)família|família|casa|linhagem',
          'maçã|1', '(Substantivo)fruto|pomo|fruto|maçã',
          'casar|1', '(Verbo)unir|unir|casar|juntar',
          'felicidade|1', '(Sinônimo)alegria|alegria|contentamento|felicidade|júbilo']


def mythes(pasta):
    linhas = ['UTF-8']
    idx = []
    dat = 'UTF-8\n'
    i = 0
    corpo = MYTHES
    while i < len(corpo):
        w, n = corpo[i].split('|')
        idx.append((w, len(dat.encode('utf-8'))))
        dat += corpo[i] + '\n' + '\n'.join(corpo[i + 1:i + 1 + int(n)]) + '\n'
        i += 1 + int(n)
    Path(pasta, 'th_pt_BR.dat').write_text(dat, encoding='utf-8')
    Path(pasta, 'th_pt_BR.idx').write_text('UTF-8\n%d\n' % len(idx) + ''.join(f'{w}|{o}\n' for w, o in sorted(idx)),
                                           encoding='utf-8')
    return Path(pasta, 'th_pt_BR.dat')


def main():
    dd = BASE / 'dictd'
    dd.mkdir()
    base_dictd(dd, 'wn', WN)
    base_dictd(dd, 'gcide', GCIDE)
    base_dictd(dd, 'freedict-por-eng', POR_ENG)
    base_dictd(dd, 'freedict-eng-por', ENG_POR)
    base_dictd(dd, 'meu-wikcionario', [('casa', 'casa\n edifício para morar; {lar}\n')], curto='Wikcionário (meu)')
    th = mythes(BASE)
    sys.path.insert(0, str(APP.parent))
    for p in (str(APP.parent), '/usr/local/share/pomar/dicionario'):
        if p not in sys.path:
            sys.path.insert(0, p)
    import fontes as F
    F.INDICE_SISTEMA = str(BASE / 'nao-existe.sqlite')
    fs = F.fontes_instaladas(pastas=[str(dd)], mythes=[str(th)])
    dic = F.Dicionario(fs)

    from PyQt5.QtCore import QEvent, QPoint, QUrl, Qt
    from PyQt5.QtGui import QKeyEvent
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    spec = spec_from_file_location('dicionario_app', APP, loader=SourceFileLoader('dicionario_app', str(APP)))
    D = module_from_spec(spec)
    spec.loader.exec_module(D)

    def esperar(cond, t=3.0):
        fim = time.time() + t
        while time.time() < fim:
            app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        return cond()

    @caso
    def dictzip_le_verbetes_que_cruzam_blocos():
        dados = ''.join(t for _, t in WN).encode()
        z = F.DictZip(str(dd / 'wn.dict.dz'))
        assert z.chlen == 64 and len(z.tams) > 5
        for pos, tam in ((0, 10), (60, 20), (100, 200), (len(dados) - 30, 30)):
            assert z.ler(pos, tam) == dados[pos:pos + tam], (pos, tam)

    @caso
    def acha_as_fontes_e_as_do_usuario():
        ids = [f['id'] for f in fs]
        assert ids[:5] == ['pt', 'wn', 'gcide', 'pt-en', 'en-pt'], ids
        extra = [f for f in fs if f['aba'] == 'outros']
        assert len(extra) == 1 and extra[0]['nome'] == 'Wikcionário (meu)', extra

    @caso
    def indice_reusado_e_refeito_se_mudar():
        c = dic.indice
        m = os.path.getmtime(c)
        time.sleep(0.05)
        F.Dicionario(fs)
        assert os.path.getmtime(c) == m, 'refez o índice sem precisar'
        os.utime(dd / 'wn.dict.dz', (time.time() + 5, time.time() + 5))
        F.Dicionario(F.fontes_instaladas(pastas=[str(dd)], mythes=[str(th)]))
        assert os.path.getmtime(c) != m, 'não refez o índice depois da mudança'

    @caso
    def sugestoes_ranqueadas_como_no_mac():
        s = dic.sugestoes('app')
        assert s[:3] == ['apple', 'apply', 'applet'], s
        assert dic.sugestoes('Apple')[0] == 'Apple'
        assert dic.sugestoes('apple')[0] == 'apple'
        assert dic.sugestoes('MACA')[:2] == ['maca', 'maçã'], dic.sugestoes('MACA')
        assert dic.sugestoes('cas')[:2] == ['casa', 'casar']
        assert dic.sugestoes('') == [] and dic.sugestoes('zzz') == []
        assert F.ranquear('ca', ['casa', 'Casa', 'ca', 'cabo']) == ['ca', 'cabo', 'casa']

    @caso
    def verbetes_e_acentos():
        vs = [(f['id'], w) for f, w, _ in dic.verbetes('maçã')]
        assert vs == [('pt', 'maçã'), ('pt-en', 'maçã')], vs
        vs = [(f['id'], w) for f, w, _ in dic.verbetes('maca')]
        assert vs == [('pt-en', 'maca')], vs            # a grafia exata existe: "maçã" fica de fora
        vs = [(f['id'], w) for f, w, _ in dic.verbetes('Felicidade')]
        assert vs == [('pt', 'felicidade')], vs
        assert [f['id'] for f, _, _ in dic.verbetes('apple', aba='en')] == ['wn', 'wn', 'gcide']   # apple e Apple
        assert [f['id'] for f, _, _ in dic.verbetes('casa', aba='outros')] == ['x:meu-wikcionario']
        assert [f['id'] for f, _, _ in dic.verbetes('apple', fontes_ativas=['en-pt'])] == ['en-pt']

    @caso
    def voce_quis_dizer():
        assert 'apple' in dic.parecidas('appel')
        assert 'felicidade' in dic.parecidas('felicidadi')
        assert dic.parecidas('xy') == []

    @caso
    def formatacao_dos_verbetes():
        f = {x['id']: x for x in fs}
        h = F.formatar(f['wn'], 'apple', WN[0][1])
        assert '<p class="classe">noun</p>' in h and h.count('<li>') == 2
        assert 'palavra:orchard apple tree' in h and 'palavra:apple"' not in h      # sem repetir a própria
        h = F.formatar(f['wn'], 'run', WN[3][1])
        assert 'noun' in h and 'verb' in h and 'ANTÔNIMOS' in h and 'class="ex"' in h, h
        h = F.formatar(f['gcide'], 'Apple', GCIDE[0][1])
        assert 'Ap·ple' in h and 'ă' in h and 'æ' in h and '1913 Webster' not in h, h
        assert 'palavra:Pyrus malus' in h and 'Nota:' in h and h.count('<li>') == 2
        h = F.formatar(f['pt'], 'casa', dic.verbetes('casa', aba='pt')[0][2])
        assert '<b>lar</b>' in h and 'palavra:domicílio' in h and 'palavra:casa"' not in h, h
        h = F.formatar(f['pt-en'], 'casa', dic.verbetes('casa', aba='pt-en')[0][2])
        assert '/ˈkazɐ/' in h and 'palavra:house' in h and 'palavra:home' in h
        assert F.primeira_definicao(f['en-pt'], 'house', 'house /haʊs/\ncasa, lar\n') == ['casa, lar']

    @caso
    def limpar_o_texto_escolhido():
        assert D.limpar_selecao('  “Felicidade,”  ') == 'Felicidade'
        assert D.limpar_selecao('apple\npie.') == 'apple pie'
        assert D.limpar_selecao('x' * 30 + ' ' + 'y' * 40) == 'x' * 30
        assert D.limpar_selecao('') == ''

    @caso
    def janela_busca_sugestoes_e_historico():
        j = D.Dicionario(dic)
        j.show()
        j.busca.setText('app')
        j._sugerir()
        assert [j.lista.item(i).text() for i in range(3)] == ['apple', 'apply', 'applet']
        assert j.palavra == 'apple' and 'fruit with red' in j.texto.toPlainText()     # o primeiro já aparece
        QApplication.sendEvent(j.busca, QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier))
        assert j.palavra == 'apply'
        j._enter()
        assert j.hist == ['apply']
        j._link(QUrl('palavra:employ'))
        assert j.palavra == 'employ' and 'Nenhum resultado' in j.texto.toPlainText()
        j.consultar('run')
        assert j.hist == ['apply', 'employ', 'run']
        j.voltar()
        assert j.palavra == 'employ' and j.b_avancar.isEnabled()
        j.voltar()
        assert j.palavra == 'apply' and not j.b_voltar.isEnabled()
        j.avancar()
        assert j.palavra == 'employ'
        j.consultar('appel')
        assert 'Você quis dizer' in j.texto.toPlainText() and 'apple' in j.texto.toPlainText()
        j.close()

    @caso
    def abas_fontes_e_tamanho():
        j = D.Dicionario(dic, 'apple')
        abas = [k for k, _ in j.abas.abas]
        assert abas == ['todos', 'pt', 'en', 'pt-en', 'en-pt', 'outros', 'wiki'], abas
        t = j.texto.toPlainText()
        assert 'INGLÊS (WORDNET)' in t and 'INGLÊS–PORTUGUÊS' in t and 'maçã' in t
        j.abas.escolher('en-pt')
        t = j.texto.toPlainText()
        assert 'INGLÊS (WORDNET)' not in t and 'maçã' in t
        assert D.ler_cfg()['aba'] == 'en-pt'
        j.abas.escolher('todos')
        antes = j.cfg['tamanho']
        j.tamanho(+1)
        assert j.cfg['tamanho'] == antes + 2 and D.ler_cfg()['tamanho'] == antes + 2
        j.tamanho(0)
        assert j.cfg['tamanho'] == 15
        j.close()

    @caso
    def ajustes_desligam_fontes():
        j = D.Dicionario(dic, 'apple')
        dlg = D.Ajustes(j, dic, j.cfg)
        dlg.caixas['gcide'].setChecked(False)
        dlg.accept()
        j.cfg = dlg.cfg
        j._redesenhar()
        assert 'GCIDE' not in j.texto.toPlainText() and 'WORDNET' in j.texto.toPlainText()
        assert j.cfg['wikipedia'] is False
        j.cfg['desligadas'] = []
        D.gravar_cfg(j.cfg)
        j.close()

    @caso
    def wikipedia_so_com_permissao_e_ao_clicar():
        pedidos = []

        class FalsaWiki:
            def __init__(self, palavra, idioma):
                pedidos.append((palavra, idioma))
                self.palavra = palavra
                from PyQt5.QtCore import QObject, pyqtSignal

                class S(QObject):
                    pronto = pyqtSignal(str, object)
                self.s = S()
                self.pronto = self.s.pronto

            def start(self):
                self.pronto.emit(self.palavra, {'title': 'Maçã', 'extract': 'A maçã é o fruto da macieira.',
                                                'content_urls': {'desktop': {'page': 'https://pt.wikipedia.org/x'}}})

            def isRunning(self):
                return False
        antigo = D.BuscaWiki
        D.BuscaWiki = FalsaWiki
        try:
            j = D.Dicionario(dic, 'maçã')
            assert not pedidos                                  # nada na internet sem clicar na aba
            j.abas.escolher('wiki')
            assert not pedidos and 'desligada' in j.texto.toPlainText()
            j.cfg['wikipedia'] = True
            j._redesenhar()
            assert pedidos == [('maçã', 'pt')], pedidos
            assert 'fruto da macieira' in j.texto.toPlainText() and 'Ler mais' in j.texto.toPlainText()
            j.abas.escolher('todos')
            j.consultar('casa')
            assert len(pedidos) == 1                            # outra palavra, fora da aba: não consulta
            j.close()
        finally:
            D.BuscaWiki = antigo
            D.gravar_cfg(dict(D.PADRAO_CFG))

    @caso
    def consultar_selecao_abre_balao_e_depois_a_janela():
        D.selecao_primaria = lambda: '  felicidade. '
        enviados = []
        D.enviar_a_janela_aberta = lambda w: enviados.append(w) or False
        b = D.consultar(app, None, dic)
        assert b.isVisible() and b.palavra == 'felicidade'
        assert 'PORTUGUÊS (SINÔNIMOS)' in b.corpo.toPlainText() and 'alegria' in b.corpo.toPlainText()
        r = b.geometry()
        tela = app.primaryScreen().availableGeometry()
        assert tela.contains(r), (r, tela)
        b.b_abrir.click()
        assert enviados == ['felicidade']
        j = D.JANELAS[-1]
        assert j.isVisible() and j.palavra == 'felicidade'
        j.close()
        b2 = D.consultar(app, 'zzzz', dic)
        assert not b2.encontrado and 'Nenhum resultado' in b2.corpo.toPlainText()
        b2.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        assert not b2.isVisible()
        b3 = D.consultar(app, '', dic)
        assert 'Escolha uma palavra' in b3.corpo.toPlainText()
        b3.close()

    @caso
    def residente_atende_o_lancador_pelo_socket():
        srv = D.Servidor(app, dic)
        assert srv.ok
        lanc = APP.with_name('macbook-dicionario')
        if not lanc.exists():                      # módulo instalado: o lançador fica em /usr/local/bin
            lanc = Path(shutil.which('macbook-dicionario') or Path(__file__).with_name('macbook-dicionario'))
        env = dict(os.environ, MACBOOK_DICIONARIO_LIB=str(APP.parent))
        antes = len(D.JANELAS)
        t0 = time.time()
        p = subprocess.Popen([sys.executable, str(lanc), '--consultar', 'apple'], env=env)
        assert esperar(lambda: srv.balao is not None and srv.balao.isVisible(), 4)
        p.wait(3)
        assert srv.balao.palavra == 'apple' and (time.time() - t0) < 3
        srv.balao.close()
        p = subprocess.Popen([sys.executable, str(lanc), 'run'], env=env)
        assert esperar(lambda: len(D.JANELAS) > antes and D.JANELAS[-1].palavra == 'run', 4)
        p.wait(3)
        p = subprocess.Popen([sys.executable, str(lanc), 'apply'], env=env)   # já aberta: a mesma janela
        assert esperar(lambda: D.JANELAS[-1].palavra == 'apply', 4)
        p.wait(3)
        assert len([j for j in D.JANELAS if j.isVisible()]) == 1
        for j in D.JANELAS:
            j.close()
        srv.srv.close()

    @caso
    def atalho_ctrl_cmd_d():
        a = D.Atalho.__new__(D.Atalho)
        assert D.Atalho.TECLA == int(Qt.ControlModifier | Qt.MetaModifier) | Qt.Key_D
        assert a.ident()[:2] == ['macbook-dicionario', 'consultar']

        from PyQt5.QtDBus import QDBusConnection
        x = D.Atalho(QDBusConnection('nenhum'))         # sem barramento: não registra e não quebra
        assert x.registrar() is False
        # registra de novo quando o kglobalaccel reinicia (senão o componente fica inativo e ⌃⌘D não chega)
        assert list(x.vigia.watchedServices()) == ['org.kde.kglobalaccel']
        assert D.residente_no_ar() is False             # nenhum residente no socket de teste

    @caso
    def sem_dicionarios_instalados():
        vazio = F.Dicionario([])
        assert vazio.vazio() and vazio.sugestoes('a') == [] and vazio.verbetes('a') == []
        j = D.Dicionario(vazio)
        assert 'Nenhum dicionário instalado' in j.texto.toPlainText()
        j.close()

    so = os.environ.get('SO', '')
    ok = 0
    for f in casos:
        if so and so not in f.__name__:
            continue
        try:
            f()
            ok += 1
            print('OK   ', 'dicionario:', f.__name__.replace('_', ' '))
        except Exception:
            print('FALHA', 'dicionario:', f.__name__.replace('_', ' '))
            traceback.print_exc()
    total = len([f for f in casos if not so or so in f.__name__])
    print(f'== Dicionário: {ok}/{total} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
