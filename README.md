🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Dicionário

Definições, sinônimos e traduções sem internet, e o Consultar (⌃⌘D) para a palavra escolhida em qualquer app.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Dicionário](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/dicionario.webp)

## O que faz

- Sugestões enquanto você digita, com acentos e maiúsculas tratados como no Mac
- Abas Todos, Português (sinônimos), Inglês, Português–Inglês e Inglês–Português; dicionários dictd extras em Outros
- Dados livres do Ubuntu: WordNet, GCIDE (Webster 1913), FreeDict e o tesauro MyThes pt-BR
- Consultar (⌃⌘D): balão perto do ponteiro com a definição e "Abrir no Dicionário", em ~0,1 s
- Wikipédia só se você ligar em Ajustes e clicar na aba; desligada por padrão
- Voltar e avançar (⌘[ ⌘]), tamanho do texto (⌘+ ⌘−) e palavras clicáveis

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌃⌘D | consultar a palavra escolhida |
| ⌘[ / ⌘] | voltar / avançar |
| ⌘+ / ⌘− | tamanho do texto |
| ⌘1…⌘7 | trocar de aba |
| ⌘, | ajustes |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

