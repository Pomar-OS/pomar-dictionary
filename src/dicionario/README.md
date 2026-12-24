# Dicionário

O Dicionário do macOS, feito aqui em PyQt5: definições, sinônimos e traduções **sem internet**, e o
**Consultar** (⌃⌘D) que mostra o verbete da palavra escolhida em qualquer app, num balão perto do ponteiro.

## Arquivos

| Arquivo | O que é |
|---|---|
| `dicionario.py` | a janela, o balão do Consultar, o residente (socket + atalho global) |
| `fontes.py` | leitura dos dicionários (dictd `.index` + `.dict.dz`, MyThes `.idx`/`.dat`), índice SQLite, ranking das sugestões e formatação dos verbetes |
| `macbook-dicionario` | lançador leve (só biblioteca padrão): fala com o residente pelo socket; sem residente, abre o app |
| `macbook-dicionario.desktop` | entrada na Colheita (Dicionário / Dictionary) |
| `macbook-dicionario-residente.desktop` | início automático do residente |
| `instalar.sh` | instala tudo (root; `instalar.sh [usuário]`, `--remover`) |
| `teste_dicionario.py` | testes sem tela, com dicionários pequenos gerados na hora |

## Uso

- Digite: as sugestões aparecem à esquerda enquanto digita (↑ ↓ trocam, ↩ fixa no histórico).
- Abas: Todos, Português (sinônimos), Inglês, Português–Inglês, Inglês–Português, Outros (dicionários dictd que
  você instalar, por exemplo um Wikcionário) e Wikipédia.
- A **Wikipédia** só é consultada quando você clica na aba **e** ligou a opção em Dicionário ▸ Ajustes (⌘,).
  Vem desligada: nenhuma palavra sai do computador sem você pedir.
- ⌘[ e ⌘] voltam e avançam; ⌘+ e ⌘− mudam o tamanho do texto (⌘0 volta ao normal); ⌘1…⌘7 trocam de aba.
- Palavras azuis (sinônimos, traduções) são links.
- **⌃⌘D** em qualquer app: consulta o texto escolhido (a seleção PRIMARY do X11, a mesma do clique do meio).
  "Abrir no Dicionário" leva à janela; Esc fecha.

## Por que um residente

Sem ele, o balão levava 980–1300 ms para aparecer (carregar o PyQt5 e abrir o índice). Com o residente, o
lançador manda a palavra pelo socket `$XDG_RUNTIME_DIR/macbook-dicionario-<uid>.sock` e o balão aparece em
70–140 ms (VM, i5-8265U). Custo: ~40 MB de memória própria (Private_Dirty). O residente também registra o
atalho Ctrl+Meta+D no kglobalaccel (o keyd transforma ⌃⌘D nisso).

## Dados e créditos

Só pacotes do Ubuntu, redistribuíveis; nada baixado de outro lugar.

| Fonte | Pacote | Licença |
|---|---|---|
| Sinônimos em português (MyThes pt-BR, Raimundo Santos Moura, 2006–2013) | `mythes-pt-br` | LGPL-3 ou MPL |
| WordNet 3.0 (Princeton University) | `dict-wn` | Licença do WordNet 3.0 (livre, com aviso de copyright) |
| GCIDE (Webster 1913 revisado, projeto GNU) | `dict-gcide` | GPL-2+ |
| FreeDict Português–Inglês | `dict-freedict-por-eng` | GPL-2+ |
| FreeDict Inglês–Português | `dict-freedict-eng-por` | GPL-2+ |

O daemon `dictd` vem como dependência dos `dict-*`, mas fica desligado: os arquivos são lidos direto.

Outros dicionários dictd (`/usr/share/dictd/*.index` + `.dict.dz`) aparecem sozinhos na aba **Outros**, com o nome
de `00-database-short`; não vêm com o Pomar.

## Índice

O `instalar.sh` monta `/var/cache/pomar/dicionario/indice.sqlite` (~26 MB, ~5 s). Se algum dicionário mudar
(tamanho ou data), o app refaz o índice em `~/.cache/macbook-dicionario/`.

## Testes

```bash
python3 teste_dicionario.py                # 16 casos
SO=balao python3 teste_dicionario.py       # só os que têm "balao" no nome
```
