# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Ferramenta que extrai somente as **PORTARIAS** do Diário Oficial (PDF) da Prefeitura de Guapimirim e gera um novo PDF. Dois pontos de entrada compartilham a mesma lógica:

- [extrair_portarias.py](extrair_portarias.py) — CLI e núcleo (detecção + geração do PDF).
- [api_portarias.py](api_portarias.py) — API FastAPI fina que importa `extrair_portarias as ep` e reutiliza `ep.listar_edicoes`, `ep.pdfs_do_site` e `ep.extrair`. Precisa estar na mesma pasta do script.

Código, mensagens e identificadores estão em português — mantenha esse padrão.

## Comandos

```bash
pip install pymupdf beautifulsoup4 requests          # CLI
pip install fastapi uvicorn                          # + API

# CLI (entrada: URL da página de edições, .html com links, .pdf ou pasta de PDFs)
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --edicao 1997
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --data 24/11
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --ultimas 5
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --mes 11 [--separar portaria] [--pasta DIR]
python extrair_portarias.py diario.pdf --modo paginas --exigir Guapimirim --saida so_portarias.pdf

# API
uvicorn api_portarias:app --host 0.0.0.0 --port 8000
# GET /portarias?edicao=1997 | ?data=24/11 | ?ultimas=5&modo=paginas&exigir=...
# GET /edicoes   GET /docs
```

Não há testes, linter nem build configurados. Para validar mudanças na detecção, rode a CLI contra um PDF local de um diário real e confira a lista de títulos impressa e o PDF gerado.

Requer Python 3.10+ (usa `str | None`).

## Arquitetura (pipeline)

1. **Coleta** — duas rotas que produzem um iterável de `(nome, pymupdf.Document)`:
   - Site: `listar_edicoes` raspa a página de edições com `RE_EDICAO` (extrai nº e data dd/mm do texto/href dos links, ordena do mais recente) → `url_pdf_da_edicao` acha o PDF na página da edição (inclusive `viewer?file=...`) → `pdfs_do_site` filtra por `edicao`/`data`/`mes`/`ultimas` e abre o PDF **em memória** (nada vai para o disco). É um *generator*; falhas de download de uma edição são registradas e puladas. A página de edições é de um único ano (`novo-diario-AAAA`), e `mes` compara com o `dd/mm` extraído do link.
   - Local: `coletar_pdfs` (pasta, .pdf, ou .html via `pdfs_do_html`, que baixa URLs para um diretório temporário).
2. **Ordem de leitura** — `blocos_em_ordem_de_leitura` pega os blocos de texto da página, descarta cabeçalho/rodapé (`MARGEM_CABECALHO`, `MARGEM_RODAPE`, `RE_LIXO`) e trata layout em colunas: blocos com largura > 60% da página são "divisores" de faixa; dentro de cada faixa, ordena coluna esquerda e depois direita.
3. **Detecção** — `encontrar_portarias` é uma máquina de estados sobre a primeira linha de cada bloco (depois de pular cabeçalhos de seção `RE_CABECALHO_SECAO`): `RE_INICIO` (`PORTARIA` em maiúsculas seguido de número; case-sensitive de propósito, para não pegar citações como "Portaria N.°167 de 2024" dentro de acórdãos) abre uma portaria; `RE_FIM` (títulos de outros atos em MAIÚSCULAS, lista `OUTROS_ATOS`) fecha. Blocos intermediários são anexados, inclusive atravessando páginas. Resultado: `{'titulo', 'texto', 'trechos': [(nº página, Rect)]}`.
4. **Geração** — `portarias_do_documento` detecta, aplica `exigir` e pula PDFs sem texto (escaneados). Duas saídas: `extrair` junta tudo num único PDF (usado pela API), e `extrair_separado` salva um PDF por diário ou por portaria numa pasta (usado pela CLI com `--mes`/`--separar`). Esta salva cada arquivo e fecha o diário antes de ler o próximo, para não acumular memória. Modos:
   - `recorte` (padrão): `unir_trechos` funde blocos contíguos da mesma coluna; `Empilhador` cola os recortes vetoriais (`show_pdf_page` com `clip`) empilhados em páginas A4, com rótulo "Fonte: ..." por diário.
   - `paginas`: copia as páginas inteiras que contêm portarias.

Ajustes de detecção para outros layouts de diário ficam concentrados nas constantes regex/margens no topo de [extrair_portarias.py](extrair_portarias.py).

## Pontos de atenção

- O núcleo sinaliza "nada encontrado" com `sys.exit(...)`; a API depende disso capturando `SystemExit` e convertendo em HTTP 404. Como `pdfs_do_site` é generator, o `SystemExit` só ocorre ao ser consumido dentro de `ep.extrair` — mantenha ambas as chamadas dentro do `try` em [api_portarias.py](api_portarias.py). Se trocar `sys.exit` por exceções, atualize a API.
- A API lê `URL_LISTA_PADRAO` do `.env` (parser próprio em `_carregar_env`, sem `python-dotenv`; não sobrescreve variáveis de ambiente já definidas).
- A CLI com URL exige `--edicao`, `--data` ou `--ultimas`; a API exige `edicao`, `data` ou `ultimas` (`ultimas` limitado a 1–60).
