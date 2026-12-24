"""Dicionário: as fontes (sem Qt), o índice e a formatação dos verbetes.

Fontes offline, todas pacotes do Ubuntu (nada é baixado da internet):
- Português (sinônimos): o tesauro do LibreOffice, mythes-pt-br (/usr/share/mythes/th_pt_BR.dat, LGPL-3 ou MPL);
- Inglês: WordNet 3.0 (dict-wn, licença WordNet) e GCIDE (dict-gcide, GPL), no formato do dictd;
- Português–Inglês e Inglês–Português: FreeDict (dict-freedict-por-eng e dict-freedict-eng-por, GPL-2+);
- Outras: qualquer base dictd que o usuário instalar (/usr/share/dictd ou ~/.local/share/dictd), por exemplo uma
  feita do Wikcionário; ela aparece numa aba própria. O daemon dictd não é usado: os arquivos são lidos direto
  (o .dict.dz é um gzip com acesso aleatório, "dictzip").
O índice de todas as palavras fica num SQLite (o da instalação em /var/cache/pomar, ou um no cache do usuário,
refeito sozinho quando um dicionário muda): sugestões enquanto se digita levam milissegundos.
"""
import difflib
import gzip
import html
import json
import os
import re
import sqlite3
import struct
import unicodedata
import zlib

PASTAS_DICTD = ['/usr/share/dictd', os.path.expanduser('~/.local/share/dictd')]
MYTHES_PT = ['/usr/share/mythes/th_pt_BR.dat', '/usr/share/mythes/th_pt_BR_v2.dat']
INDICE_SISTEMA = '/var/cache/pomar/dicionario/indice.sqlite'
B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'

# id, nome, aba, tipo, arquivo base, idioma
CONHECIDAS = [
    ('pt', 'Português (sinônimos)', 'pt', 'mythes', None, 'pt'),
    ('wn', 'Inglês (WordNet)', 'en', 'dictd', 'wn', 'en'),
    ('gcide', 'Inglês (GCIDE · Webster 1913)', 'en', 'dictd', 'gcide', 'en'),
    ('pt-en', 'Português–Inglês', 'pt-en', 'dictd', 'freedict-por-eng', 'pt'),
    ('en-pt', 'Inglês–Português', 'en-pt', 'dictd', 'freedict-eng-por', 'en'),
]
ABAS = [('todos', 'Todos'), ('pt', 'Português'), ('en', 'Inglês'), ('pt-en', 'Português–Inglês'),
        ('en-pt', 'Inglês–Português'), ('outros', 'Outros'), ('wiki', 'Wikipédia')]


def chave(s):
    """Forma de busca: minúsculas e sem acentos ("Maçã" → "maca")."""
    s = unicodedata.normalize('NFKD', s.strip().lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def b64(s):
    n = 0
    for c in s:
        n = n * 64 + B64.index(c)
    return n


# ---------------------------------------------------------------- dictzip (gzip com acesso aleatório)
class DictZip:
    def __init__(self, caminho):
        self.caminho = caminho
        self.f = open(caminho, 'rb')
        self.blocos = None
        self.texto = None
        if caminho.endswith('.dz'):
            self._cabecalho()

    def _cabecalho(self):
        f = self.f
        cab = f.read(10)
        if cab[:2] != b'\x1f\x8b':
            raise ValueError('não é gzip')
        flg = cab[3]
        if flg & 4:
            xlen = struct.unpack('<H', f.read(2))[0]
            extra = f.read(xlen)
            i = 0
            while i + 4 <= len(extra):
                si1, si2, ln = extra[i], extra[i + 1], struct.unpack('<H', extra[i + 2:i + 4])[0]
                dado = extra[i + 4:i + 4 + ln]
                if (si1, si2) == (ord('R'), ord('A')):
                    _ver, chlen, chcnt = struct.unpack('<HHH', dado[:6])
                    tams = struct.unpack('<%dH' % chcnt, dado[6:6 + 2 * chcnt])
                    self.chlen, self.tams = chlen, tams
                i += 4 + ln
        if flg & 8:
            while f.read(1) not in (b'\0', b''):
                pass
        if flg & 16:
            while f.read(1) not in (b'\0', b''):
                pass
        if flg & 2:
            f.read(2)
        self.inicio = f.tell()
        if hasattr(self, 'tams'):
            self.offs = [self.inicio]
            for t in self.tams:
                self.offs.append(self.offs[-1] + t)
        else:                                  # gzip comum: lê tudo uma vez
            self.f.seek(0)
            self.texto = gzip.decompress(self.f.read())

    def ler(self, pos, tam):
        if self.texto is not None:
            return self.texto[pos:pos + tam]
        if not self.caminho.endswith('.dz'):
            self.f.seek(pos)
            return self.f.read(tam)
        a, b = pos // self.chlen, (pos + tam - 1) // self.chlen
        dados = b''
        for k in range(a, min(b + 1, len(self.tams))):
            self.f.seek(self.offs[k])
            dados += zlib.decompressobj(-15).decompress(self.f.read(self.tams[k]))
        ini = pos - a * self.chlen
        return dados[ini:ini + tam]


# ---------------------------------------------------------------- as fontes instaladas
def fontes_instaladas(pastas=None, mythes=None):
    """[{id, nome, aba, tipo, indice, dados, idioma}] das fontes cujos arquivos existem."""
    pastas = pastas or PASTAS_DICTD
    out = []
    usados = set()
    for fid, nome, aba, tipo, base, idioma in CONHECIDAS:
        if tipo == 'mythes':
            for c in (mythes or MYTHES_PT):
                if os.path.isfile(c):
                    idx = c[:-4] + '.idx'
                    out.append(dict(id=fid, nome=nome, aba=aba, tipo=tipo, dados=c,
                                    indice=idx if os.path.isfile(idx) else None, idioma=idioma))
                    break
            continue
        for p in pastas:
            idx = os.path.join(p, base + '.index')
            dz = _dados_dictd(p, base)
            if os.path.isfile(idx) and dz:
                out.append(dict(id=fid, nome=nome, aba=aba, tipo=tipo, indice=idx, dados=dz, idioma=idioma))
                usados.add(base)
                break
    for p in pastas:                                  # bases que o usuário instalou: aba "Outros"
        try:
            nomes = sorted(os.listdir(p))
        except OSError:
            continue
        for n in nomes:
            if not n.endswith('.index'):
                continue
            base = n[:-6]
            dz = _dados_dictd(p, base)
            if base in usados or not dz:
                continue
            usados.add(base)
            out.append(dict(id='x:' + base, nome=_nome_dictd(os.path.join(p, n), dz) or base, aba='outros',
                            tipo='dictd', indice=os.path.join(p, n), dados=dz, idioma=''))
    return out


def _dados_dictd(pasta, base):
    for ext in ('.dict.dz', '.dict'):
        c = os.path.join(pasta, base + ext)
        if os.path.isfile(c):
            return c
    return None


def _nome_dictd(idx, dados):
    """O nome curto que a própria base declara (00-database-short)."""
    try:
        with open(idx, encoding='utf-8', errors='replace') as f:
            for linha in f:
                p = linha.rstrip('\n').split('\t')
                if p[0] in ('00-database-short', '00databaseshort'):
                    t = DictZip(dados).ler(b64(p[1]), b64(p[2])).decode('utf-8', 'replace')
                    t = t.split('\n', 1)[-1].strip() if t.startswith('00') else t.strip()
                    return t.splitlines()[0].strip() if t else None
    except (OSError, ValueError):
        pass
    return None


def assinatura(fontes):
    return json.dumps([(f['id'], f['dados'], os.path.getsize(f['dados']), int(os.path.getmtime(f['dados'])))
                       for f in fontes])


# ---------------------------------------------------------------- índice
def construir_indice(destino, fontes):
    tmp = destino + '.novo'
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.execute('PRAGMA journal_mode=OFF')
    db.execute('PRAGMA synchronous=OFF')
    db.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)')
    db.execute('CREATE TABLE e (fonte TEXT, chave TEXT, palavra TEXT, pos INTEGER, tam INTEGER)')
    for f in fontes:
        db.executemany('INSERT INTO e VALUES (?,?,?,?,?)', _entradas(f))
    db.execute('CREATE INDEX e_chave ON e (chave, fonte)')
    db.execute('INSERT INTO meta VALUES (?,?)', ('assinatura', assinatura(fontes)))
    db.commit()
    db.close()
    os.replace(tmp, destino)
    return destino


def _entradas(f):
    fid = f['id']
    if f['tipo'] == 'mythes':
        if f.get('indice'):
            with open(f['indice'], encoding='utf-8', errors='replace') as arq:
                arq.readline()
                arq.readline()
                for linha in arq:
                    p = linha.rstrip('\n').rsplit('|', 1)
                    if len(p) == 2 and p[1].isdigit():
                        yield fid, chave(p[0]), p[0], int(p[1]), 0
        else:                                  # sem .idx: percorre o .dat
            with open(f['dados'], 'rb') as arq:
                arq.readline()
                pos = arq.tell()
                for linha in iter(arq.readline, b''):
                    t = linha.decode('utf-8', 'replace').rstrip('\n')
                    if not t.startswith('(') and '|' in t:
                        w = t.rsplit('|', 1)[0]
                        yield fid, chave(w), w, pos, 0
                    pos = arq.tell()
        return
    with open(f['indice'], encoding='utf-8', errors='replace') as arq:
        for linha in arq:
            p = linha.rstrip('\n').split('\t')
            if len(p) < 3 or p[0].startswith('00-database') or p[0].startswith('00database') or \
                    p[0].startswith('00-gcide') or p[0].startswith('00-web1913'):
                continue
            try:
                yield fid, chave(p[0]), p[0], b64(p[1]), b64(p[2])
            except ValueError:
                continue


class Dicionario:
    """Consultas: sugestões, verbetes de cada fonte e o "você quis dizer"."""

    def __init__(self, fontes=None, indice=None, cache=None):
        self.fontes = fontes if fontes is not None else fontes_instaladas()
        self.por_id = {f['id']: f for f in self.fontes}
        self._arquivos = {}
        self.indice = indice or self._achar_indice(cache)
        self.db = sqlite3.connect(self.indice, check_same_thread=False) if self.indice else None

    def _achar_indice(self, cache):
        """O índice da instalação se estiver em dia; senão o do usuário (feito agora, se preciso)."""
        ass = assinatura(self.fontes)
        if not self.fontes:
            return None
        for c in (INDICE_SISTEMA, cache or _cache_usuario()):
            if os.path.isfile(c) and _assinatura_de(c) == ass:
                return c
        c = cache or _cache_usuario()
        return construir_indice(c, self.fontes)

    def vazio(self):
        return self.db is None

    def _arquivo(self, fid):
        a = self._arquivos.get(fid)
        if a is None:
            f = self.por_id[fid]
            a = self._arquivos[fid] = DictZip(f['dados']) if f['tipo'] == 'dictd' else open(f['dados'], 'rb')
        return a

    # ---------- sugestões
    def sugestoes(self, consulta, limite=60):
        """Palavras que começam com a consulta: a exata primeiro, depois as mais curtas (como no Mac)."""
        if not self.db or not consulta.strip():
            return []
        k = chave(consulta)
        rows = self.db.execute('SELECT DISTINCT palavra, chave FROM e WHERE chave >= ? AND chave < ? LIMIT 4000',
                               (k, k + '\uffff')).fetchall()
        return ranquear(consulta, [r[0] for r in rows])[:limite]

    def parecidas(self, consulta, n=6):
        """Para "Você quis dizer": palavras parecidas (erros de digitação)."""
        if not self.db:
            return []
        k = chave(consulta)
        if len(k) < 3:
            return []
        rows = self.db.execute('SELECT DISTINCT chave, palavra FROM e WHERE chave >= ? AND chave < ? LIMIT 20000',
                               (k[:2], k[:2] + '\uffff')).fetchall()
        por = {}
        for c, w in rows:
            por.setdefault(c, w)
        perto = difflib.get_close_matches(k, list(por), n=n, cutoff=0.75)
        return [por[c] for c in perto]

    # ---------- verbetes
    def verbetes(self, palavra, aba='todos', fontes_ativas=None):
        """[(fonte, palavra do verbete, texto cru)] para a palavra, na ordem das fontes."""
        if not self.db:
            return []
        k = chave(palavra)
        rows = self.db.execute('SELECT fonte, palavra, pos, tam FROM e WHERE chave = ?', (k,)).fetchall()
        out = []
        # se a grafia exata existe em alguma fonte ("maçã"), as parecidas sem acento ("maca", "maça") ficam de fora;
        # se não existe ("maca" digitado sem acento), valem todas
        exata = any(r[1].lower() == palavra.strip().lower() for r in rows)
        for f in self.fontes:
            if fontes_ativas is not None and f['id'] not in fontes_ativas:
                continue
            if aba != 'todos' and f['aba'] != aba:
                continue
            achados = [r for r in rows if r[0] == f['id']]
            if exata:
                achados = [r for r in achados if r[1].lower() == palavra.strip().lower()]
            for _, w, pos, tam in achados:
                t = self._ler(f, pos, tam)
                if t:
                    out.append((f, w, t))
        return out

    def _ler(self, f, pos, tam):
        a = self._arquivo(f['id'])
        if f['tipo'] == 'dictd':
            return a.ler(pos, tam).decode('utf-8', 'replace')
        a.seek(pos)
        cab = a.readline().decode('utf-8', 'replace').rstrip('\n')
        try:
            n = int(cab.rsplit('|', 1)[1])
        except (IndexError, ValueError):
            return ''
        linhas = [cab] + [a.readline().decode('utf-8', 'replace').rstrip('\n') for _ in range(n)]
        return '\n'.join(linhas)

    def resumo(self, palavra, preferir=None):
        """Para o Consultar: o verbete mais útil (pt se a palavra for portuguesa; senão WordNet)."""
        vs = self.verbetes(palavra)
        if not vs:
            return None
        ordem = preferir or ['pt', 'wn', 'pt-en', 'en-pt', 'gcide']
        vs.sort(key=lambda v: ordem.index(v[0]['id']) if v[0]['id'] in ordem else 99)
        return vs


def _cache_usuario():
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    return os.path.join(base, 'macbook-dicionario', 'indice.sqlite')


def _assinatura_de(c):
    try:
        db = sqlite3.connect(c)
        r = db.execute("SELECT v FROM meta WHERE k='assinatura'").fetchone()
        db.close()
        return r[0] if r else None
    except sqlite3.Error:
        return None


def ranquear(consulta, palavras):
    """Exata (mesma grafia) > exata sem acento > prefixo mais curto > ordem alfabética; sem repetir."""
    k = chave(consulta)
    c = consulta.strip()
    grupos = {}
    for w in palavras:                         # "Casa" e "casa": fica a grafia digitada, ou a minúscula
        lw = w.lower()
        atual = grupos.get(lw)
        if atual is None or w == c or (atual != c and w == lw):
            grupos[lw] = w
    lista = []
    for lw, w in grupos.items():
        kw = chave(w)
        if not kw.startswith(k):
            continue
        nivel = 0 if w == c else 1 if lw == c.lower() else 2 if kw == k else 3
        lista.append((nivel, len(kw), ' ' in w, kw, w))
    lista.sort()
    return [x[-1] for x in lista]


# ---------------------------------------------------------------- formatação (HTML para o QTextBrowser)
def _link(w):
    return f'<a href="palavra:{html.escape(w, quote=True)}">{html.escape(w)}</a>'


def _refs(t):
    """{palavra} → link (texto já escapado)."""
    return re.sub(r'\{([^{}]+)\}', lambda m: _link(html.unescape(m.group(1)).replace('\n', ' ').strip()), t)


GCIDE_ACENTOS = {'ae': 'æ', 'AE': 'Æ', 'oe': 'œ', 'OE': 'Œ', 'cced': 'ç', 'root': '√', 'deg': '°', 'frac12': '½',
                 'frac14': '¼', 'frac34': '¾', 'eth': 'ð', 'thorn': 'þ', 'imac': 'ī', 'emac': 'ē', 'amac': 'ā',
                 'omac': 'ō', 'umac': 'ū', 'ymac': 'ȳ', 'asl': 'a', 'esl': 'e', 'isl': 'i', 'osl': 'o', 'usl': 'u',
                 'oomac': 'o͞o', 'oocr': 'o͝o', 'th': 'th', 'sec': 'ʺ', 'min': 'ʹ', 'sect': '§', 'ndash': '–',
                 'mdash': '—', 'pound': '£', 'times': '×', 'divide': '÷', 'dagger': '†', 'dot': '·', '.r': 'ṛ',
                 'cre': 'ĕ', '*u': 'ū', '-o': 'ō', '=e': 'ē', '=a': 'ā', '=i': 'ī', '=o': 'ō', '=u': 'ū'}
_DIAC = {'^': '\u0306', 'um': '\u0308', '=': '\u0304', '`': '\u0300', "'": '\u0301', '~': '\u0303', '.': '\u0323',
         'acute': '\u0301', 'grave': '\u0300', 'cir': '\u0302'}


def _gcide_simbolos(t):
    def troca(m):
        s = m.group(1)
        if s in GCIDE_ACENTOS:
            return GCIDE_ACENTOS[s]
        mm = re.fullmatch(r'([A-Za-z])(\^|um|acute|grave|cir|~|`|\.)', s) or re.fullmatch(r'(=|\.|~)([A-Za-z])', s)
        if mm:
            a, b = mm.groups()
            letra, d = (a, b) if len(a) == 1 and a.isalpha() else (b, a)
            return unicodedata.normalize('NFC', letra + _DIAC.get(d, ''))
        if s in ('1913 Webster', 'PJC', 'WordNet 1.5', 'Century Dict.', 'Webster 1913 Suppl.', 'Chambers 1881',
                 'RJP', 'Rees', 'Mead'):
            return ''
        return m.group(0)
    return re.sub(r'\[([^\[\]\n]{1,24})\]', troca, t)


def formatar(fonte, palavra, texto, tam=15):
    """Verbete de uma fonte em HTML, com a tipografia do Dicionário do Mac."""
    tipo = fonte['id']
    if fonte['tipo'] == 'mythes':
        return formatar_mythes(texto, palavra)
    if tipo == 'wn':
        return formatar_wordnet(palavra, texto)
    if tipo == 'gcide':
        return formatar_gcide(texto)
    if tipo in ('pt-en', 'en-pt'):
        return formatar_freedict(texto)
    corpo = html.escape(texto.strip())
    return f'<p style="white-space: pre-wrap">{_refs(corpo)}</p>'


def formatar_mythes(texto, palavra=''):
    linhas = texto.split('\n')[1:]
    out = []
    for ln in linhas:
        p = ln.split('|')
        if not p or not p[0]:
            continue
        cab = p[0]
        classe = ''
        m = re.match(r'\(([^)]*)\)(.*)', cab)
        if m:
            classe, cab = m.group(1), m.group(2)
        sin = [w for w in dict.fromkeys(p[1:]) if w and w != cab and w.lower() != palavra.lower()]
        if not sin:                            # sentido sem sinônimo além da própria palavra: não ajuda
            continue
        rotulo = f'<span class="classe">{html.escape(classe.lower())}</span> ' if classe and classe != 'Sinônimo' else ''
        out.append(f'<li>{rotulo}<b>{html.escape(cab)}</b>: ' + ', '.join(_link(w) for w in sin) + '</li>')
    return '<ol class="sentidos">' + ''.join(out) + '</ol>' if out else ''


POS_WN = {'n': 'substantivo', 'v': 'verbo', 'adj': 'adjetivo', 'adv': 'advérbio'}
POS_WN_EN = {'n': 'noun', 'v': 'verb', 'adj': 'adjective', 'adv': 'adverb'}


def formatar_wordnet(palavra, texto):
    """WordNet: classes (noun, verb…) com os sentidos numerados, exemplos em itálico e sinônimos como links."""
    corpo = texto.split('\n', 1)[1] if '\n' in texto else ''
    corpo = re.sub(r'\s*\n\s*', ' ', corpo).strip()
    partes = re.split(r'(?:^|\s)(n|v|adj|adv)\s+(?=1:)', ' ' + corpo)
    out = []
    i = 1
    while i < len(partes) - 1:
        pos, bloco = partes[i], partes[i + 1]
        i += 2
        sentidos = [s.strip() for s in re.split(r'(?:^|\s)\d+:\s', ' ' + bloco) if s.strip()]
        lis = []
        for s in sentidos:
            sin = ant = ''
            m = re.search(r'\[syn:\s*(.*?)\]', s)
            if m:
                sin = m.group(1)
                s = s.replace(m.group(0), '')
            m = re.search(r'\[ant:\s*(.*?)\]', s)
            if m:
                ant = m.group(1)
                s = s.replace(m.group(0), '')
            defin, _, exs = s.partition(';')
            d = _refs(html.escape(defin.strip()))
            ex = ''
            if exs.strip():
                exemplos = [e.strip() for e in re.findall(r'"([^"]+)"', exs) if e.strip()]
                if exemplos:
                    ex = ': ' + '; '.join(f'<span class="ex">{html.escape(e)}</span>' for e in exemplos)
            extra = ''
            ws = [w.strip() for w in re.findall(r'\{([^{}]+)\}', sin) if w.strip().lower() != palavra.lower()]
            if ws:
                extra += '<br><span class="rot">SINÔNIMOS</span> ' + ', '.join(_link(w) for w in ws)
            wa = [w.strip() for w in re.findall(r'\{([^{}]+)\}', ant)]
            if wa:
                extra += '<br><span class="rot">ANTÔNIMOS</span> ' + ', '.join(_link(w) for w in wa)
            lis.append(f'<li>{d}{ex}{extra}</li>')
        out.append(f'<p class="classe">{POS_WN_EN.get(pos, pos)}</p><ol class="sentidos">{"".join(lis)}</ol>')
    if not out:
        return f'<p>{_refs(html.escape(corpo))}</p>'
    return ''.join(out)


def formatar_gcide(texto):
    """GCIDE (Webster 1913): cabeçalho com a pronúncia, etimologia em cinza e sentidos numerados."""
    t = _gcide_simbolos(texto)
    t = re.sub(r'\s*\n\s*', ' ', t).strip()
    m = re.match(r'(.+?)\s*\\([^\\]+)\\\s*(.*)', t)
    cabeca, silabas, resto = (None, None, t)
    if m:
        cabeca, silabas, resto = m.group(1), m.group(2), m.group(3)
    partes = re.split(r'\s(?=\d{1,2}\.\s)', resto)
    intro = partes[0]
    sentidos = partes[1:]
    out = []
    if silabas:
        out.append(f'<p class="pron">{html.escape(silabas.replace(chr(34), "·").replace("*", "·"))}</p>')
    intro_html = _refs(html.escape(intro))
    intro_html = re.sub(r'(\[[^\]]{8,}\])', r'<span class="etim">\1</span>', intro_html)
    if intro.strip():
        out.append(f'<p>{intro_html}</p>')
    if sentidos:
        lis = []
        for s in sentidos:
            s = re.sub(r'^\d{1,2}\.\s*', '', s)
            nota = ''
            if ' Note: ' in s:
                s, _, nota = s.partition(' Note: ')
            s = _refs(html.escape(s.strip()))
            s = re.sub(r'^\((\w+\.)\)', r'<span class="classe">\1</span>', s)
            if nota:
                s += f'<br><span class="nota">Nota: {_refs(html.escape(nota.strip()))}</span>'
            lis.append(f'<li>{s}</li>')
        out.append(f'<ol class="sentidos">{"".join(lis)}</ol>')
    return ''.join(out)


def formatar_freedict(texto):
    linhas = [l for l in texto.strip().split('\n')]
    if not linhas:
        return ''
    cab = linhas[0]
    m = re.match(r'(.*?)\s*/([^/]+)/', cab)
    pron = f'<p class="pron">/{html.escape(m.group(2))}/</p>' if m else ''
    corpo = [re.sub(r'(?:^|(?<=\s))\d+\.\s+', '', l).strip() for l in linhas[1:] if l.strip()]
    trad = []
    for l in corpo:
        for w in re.split(r',\s*|;\s*', l):
            if w:
                trad.append(_link(w) if len(w) < 40 else html.escape(w))
    return pron + '<p class="trad">' + ', '.join(trad) + '</p>'


def primeira_definicao(fonte, palavra, texto, limite=3):
    """Um resumo curto (para o popover): as primeiras definições, em texto simples."""
    h = formatar(fonte, palavra, texto)
    if fonte['id'] in ('pt-en', 'en-pt'):
        h = re.sub(r'<p class="pron">.*?</p>', '', h)
    itens = re.findall(r'<li>(.*?)</li>', h, flags=re.S)
    if not itens:
        itens = [h]
    out = []
    for x in itens[:limite]:
        x = re.sub(r'<br>.*', '', x, flags=re.S)
        out.append(html.unescape(re.sub(r'<[^>]+>', '', x)).strip())
    return [x for x in out if x]


CSS = """
body { font-family: '{serif}'; }
h1 { font-family: '{serif}'; font-weight: 600; margin: 0 0 2px 0; }
.fonte { font-family: '{sans}'; font-weight: 600; letter-spacing: 1px; margin-top: 18px; }
.pron { font-family: '{sans}'; margin: 0 0 6px 0; }
.classe { font-style: italic; font-weight: 600; margin: 10px 0 2px 0; }
.ex { font-style: italic; }
.rot { font-family: '{sans}'; font-weight: 600; }
.etim { }
.nota { font-style: italic; }
a { text-decoration: none; }
"""
