# Integrar: Dicionário (e o Consultar, ⌃⌘D)

Tudo está em `scripts/remote/arquivos/dicionario/`. Fora desta pasta nada foi alterado.
"Dicionário" é o nome do próprio macOS em português: vale para as duas marcas (pomar e apple), sem chave no
pacote de marca.

## 1. Instalação (75-macos.sh)

Depois de instalar os apps do macOS (antes do bloco "7) Aplica agora na sessão aberta"):

```bash
# Dicionário (estilo macOS) com dados do Ubuntu (WordNet, GCIDE, FreeDict, MyThes) e o Consultar (⌃⌘D)
bash "$ARQ/dicionario/instalar.sh" "$DESKTOP_USER" || aviso "Dicionário não instalado"
```

No bloco `--remover`:

```bash
  bash "$ARQ/dicionario/instalar.sh" --remover "$DESKTOP_USER" || true
```

Pacotes (o `instalar.sh` instala): `mythes-pt-br dict-wn dict-gcide dict-freedict-por-eng dict-freedict-eng-por`
(~45 MB). O `dict-wn` puxa o daemon `dictd`; o `instalar.sh` o desliga (`systemctl disable` + `stop`, é SysV).
Se preferir instalar os pacotes junto dos outros (10-base/40-desktop), basta pôr a lista lá: o `instalar.sh`
só chama o apt se faltar algum.

## 2. Tecla ⌃⌘D (arquivos/keyd.conf)

Na seção `[cmd+control]`, depois de `space = C-M-space`:

```ini
# Ctrl+Cmd+D: Consultar no Dicionário (o residente macbook-dicionario atende Ctrl+Meta+D)
d = C-M-d
```

Testado na VM com uma cópia temporária do `/etc/keyd/default.conf` (restaurada depois, `diff` idêntico):
`keyd check` sem erros; Cmd+Ctrl+D físico (uinput) virou leftcontrol+leftmeta+d no teclado virtual do keyd, e o
residente abriu o balão. Ctrl+Meta+D não colide com nada no kglobalshortcutsrc (Meta+D, Mostrar Área de Trabalho,
é outro).

## 3. Dock e Colheita

Nada muda na Dock (o Mac não põe o Dicionário lá). Na Colheita (`macos/launchpad.py`) ele entra sozinho, em
ordem alfabética (categorias `Office;Dictionary`, fora de `CATS_OUTROS`). Nenhuma mudança necessária.

## 4. Testes (85-testes.sh)

```bash
teste_app "Dicionário"           dicionario/teste_dicionario.py /usr/local/share/pomar/dicionario/dicionario.py
```

Checagens:

```bash
chk "Dicionário: índice montado"      "test -s /var/cache/pomar/dicionario/indice.sqlite"
chk "Dicionário: residente no ar"     "pgrep -u $DESKTOP_USER -f 'dicionario.py --residente'"
chk "Dicionário: ⌃⌘D registrado"      "grep -q '^\[macbook-dicionario\]' $C/kglobalshortcutsrc"
chk "Dicionário: dictd desligado"     "! systemctl is-active -q dictd"
chk "keyd: ⌃⌘D"                        "grep -q '^d = C-M-d' /etc/keyd/default.conf"
```

(Ajuste o `chk` do kglobalaccel ao jeito como o 85-testes.sh já fala com a sessão.)

Capturas:

```bash
  app 50-dicionario              macbook-dicionario apple
  app 50b-dicionario-sinonimos   macbook-dicionario felicidade
```

## 5. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Dicionário próprio (`macbook-dicionario`, PyQt5) lendo os arquivos do dictd direto | Nenhum app do Ubuntu tem o visual nem o Consultar do Mac. Ler `.index` + `.dict.dz` (dictzip, acesso aleatório por bloco) dispensa o daemon `dictd`, que fica desligado |
| 2026-12-24 | Dados só de pacotes do Ubuntu: mythes-pt-br, dict-wn, dict-gcide, dict-freedict-por-eng/eng-por | Redistribuíveis e offline; nada de dados soltos da internet. Wikcionário e outros dictd do usuário entram na aba Outros, mas não vêm com o Pomar. `dict-moby-thesaurus` não existe no 24.04 |
| 2026-12-24 | Índice SQLite de todas as palavras (~26 MB em /var/cache/pomar/dicionario, ~5 s para montar) | Sugestões ao digitar instantâneas em ~600 mil entradas; refeito no cache do usuário se um dicionário mudar |
| 2026-12-24 | Consultar (⌃⌘D) com residente + lançador por socket UNIX | Sem residente o balão levava 980–1300 ms (meta: < 600 ms); com ele, 70–140 ms. Custo ~40 MB próprios (Private_Dirty). O residente registra Ctrl+Meta+D no kglobalaccel, como o do Emoji; o keyd traduz ⌃⌘D |
| 2026-12-24 | Wikipédia desligada por padrão e só ao clicar na aba | Privacidade: nenhuma palavra sai do computador sem o usuário ligar em Ajustes e pedir |

## 6. scripts/publicar/apps.py

```python
    dict(repo='pomar-dictionary', nome='Dicionário', en='Dictionary', pagina='dicionario',
         papel='Dicionário', papel_en='Dictionary',
         fontes=['dicionario'], bin='macbook-dicionario', imagens=['dicionario', 'dicionario-consultar'],
         resumo='Definições, sinônimos e traduções sem internet, e o Consultar (⌃⌘D) para a palavra escolhida em qualquer app.',
         resumo_en='Definitions, synonyms and translations offline, plus Look Up (⌃⌘D) for the selected word in any app.',
         itens=['Sugestões enquanto você digita, com acentos e maiúsculas tratados como no Mac',
                'Abas Todos, Português (sinônimos), Inglês, Português–Inglês e Inglês–Português; dicionários dictd extras em Outros',
                'Dados livres do Ubuntu: WordNet, GCIDE (Webster 1913), FreeDict e o tesauro MyThes pt-BR',
                'Consultar (⌃⌘D): balão perto do ponteiro com a definição e "Abrir no Dicionário", em ~0,1 s',
                'Wikipédia só se você ligar em Ajustes e clicar na aba; desligada por padrão',
                'Voltar e avançar (⌘[ ⌘]), tamanho do texto (⌘+ ⌘−) e palavras clicáveis'],
         itens_en=['Suggestions as you type, with accents and capitals handled as on a Mac',
                   'All, Portuguese (synonyms), English, Portuguese–English and English–Portuguese tabs; extra dictd dictionaries under Others',
                   'Free data from Ubuntu: WordNet, GCIDE (Webster 1913), FreeDict and the MyThes pt-BR thesaurus',
                   'Look Up (⌃⌘D): a popover near the pointer with the definition and "Open in Dictionary", in ~0.1 s',
                   'Wikipedia only if you turn it on in Settings and click its tab; off by default',
                   'Back and forward (⌘[ ⌘]), text size (⌘+ ⌘−) and clickable words'],
         atalhos=[('⌃⌘D', 'consultar a palavra escolhida', 'look up the selected word'),
                  ('⌘[ / ⌘]', 'voltar / avançar', 'back / forward'),
                  ('⌘+ / ⌘−', 'tamanho do texto', 'text size'),
                  ('⌘1…⌘7', 'trocar de aba', 'switch tab'), ('⌘,', 'ajustes', 'settings')]),
```

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Dicionário → Dicionário (`macbook-dicionario`) | Dictionary → Dicionário (`macbook-dicionario`) |
| Consultar (⌃⌘D ou toque com três dedos) → Consultar (⌃⌘D) | Look Up (⌃⌘D or three-finger tap) → Consultar (⌃⌘D) |
| Dicionário ▸ Ajustes ▸ fontes → Ajustes (⌘,): ligar/desligar cada dicionário e a Wikipédia | Dictionary ▸ Settings ▸ sources → Ajustes (⌘,): turn each dictionary and Wikipedia on/off |

O toque com três dedos não foi ligado (o touchegg já usa três dedos para outros gestos); se quiser, um `TAP`
de 3 dedos no touchegg.conf com `macbook-dicionario --consultar`.

Créditos para a página (pt/en):

| Dados | Licença |
|---|---|
| WordNet 3.0, Princeton University | WordNet 3.0 license |
| GCIDE, GNU Collaborative International Dictionary of English | GPL-2+ |
| FreeDict por-eng / eng-por | GPL-2+ |
| MyThes pt-BR (Raimundo Santos Moura) | LGPL-3 / MPL |

Capturas para a página: `docs/imagens/dicionario.png` (janela) e `dicionario-consultar.png` (balão) — ver as
capturas da VM no relatório.
