# Extrair Portarias

Extrai somente as **portarias** do Diário Oficial de Guapimirim (PDF) e gera um novo PDF só com elas.

Funciona de duas formas:

- **Linha de comando** — `extrair_portarias.py`
- **API web** — `api_portarias.py` (devolve o PDF pelo navegador)

Os PDFs do site são lidos direto da internet, em memória, sem salvar arquivos no disco.

## Instalação

Requer Python 3.10 ou superior.

```bash
pip install pymupdf beautifulsoup4 requests
```

Para usar a API, instale também:

```bash
pip install fastapi uvicorn
```

## Uso pela linha de comando

```bash
python extrair_portarias.py ENTRADA [opções]
```

A `ENTRADA` pode ser:

| Entrada | Exemplo |
|---|---|
| URL da página de edições do site | `https://guapimirim.rj.gov.br/novo-diario-2026/` |
| Arquivo `.pdf` | `diario.pdf` |
| Pasta com vários PDFs | `pasta_pdfs/` |
| Arquivo `.html` com links para PDFs | `diarios.html` |

### Exemplos

```bash
# Uma edição específica pelo número
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --edicao 1997

# Pela data (dd/mm)
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --data 24/11

# As 5 edições mais recentes
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --ultimas 5

# Mês inteiro: um PDF por diário que tenha portaria (pasta portarias_mes_11/)
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --mes 11

# Mês inteiro: um PDF por portaria
python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --mes 11 --separar portaria

# Um PDF local, copiando as páginas inteiras
python extrair_portarias.py diario.pdf --modo paginas

# Só portarias que mencionam um termo, com nome de saída personalizado
python extrair_portarias.py diario.pdf --exigir Guapimirim --saida so_portarias.pdf

# HTML com links relativos para os PDFs do site
python extrair_portarias.py diarios.html --base-url https://site.da.prefeitura/
```

### Opções

| Opção | Descrição |
|---|---|
| `--edicao N [N ...]` | Número(s) da(s) edição(ões). Ex.: `--edicao 1997 1996` |
| `--data DD/MM [...]` | Data(s) da(s) edição(ões). Ex.: `--data 24/11` |
| `--ultimas N` | Processa as N edições mais recentes |
| `--mes M [M ...]` | Todas as edições do(s) mês(es) (1–12) do ano da página de edições. Gera PDFs individuais |
| `--separar diario\|portaria` | Gera PDFs individuais: um por diário ou um por portaria (padrão com `--mes`: `diario`) |
| `--pasta PASTA` | Pasta dos PDFs individuais (padrão: `portarias_mes_MM` ou `portarias_separadas`) |
| `--modo recorte\|paginas` | `recorte` (padrão) ou `paginas` — veja abaixo |
| `--exigir TERMO` | Mantém só as portarias cujo texto contém o termo |
| `--saida ARQUIVO` | Nome do PDF gerado (padrão: `portarias.pdf`) |
| `--base-url URL` | URL base para links relativos de um arquivo `.html` |

Ao usar a URL do site, é obrigatório informar `--edicao`, `--data`, `--mes` ou `--ultimas`.

Na busca por mês, os diários são lidos em ordem cronológica. Os que não têm portaria não geram arquivo e aparecem no resumo final. Se um diário falhar ao baixar, ele é pulado e os demais continuam. Os arquivos recebem nomes como `Diario_1997-24-11.pdf` ou, com `--separar portaria`, `Diario_1997-24-11_01_PORTARIA_No_553_DE_24_DE_NOVEMBRO_DE_2026.pdf`.

### Modos de saída

- **`recorte`** (padrão): recorta apenas os trechos de cada portaria, mantendo a aparência original, e os organiza em páginas A4. Cada diário recebe um rótulo "Fonte: ...".
- **`paginas`**: copia as páginas inteiras do diário que contêm portarias.

## Uso pela API

Na mesma pasta do `extrair_portarias.py`:

```bash
uvicorn api_portarias:app --host 0.0.0.0 --port 8000
```

| Endereço | Resultado |
|---|---|
| `http://localhost:8000/portarias?edicao=1997` | PDF com as portarias da edição 1997 |
| `http://localhost:8000/portarias?data=24/11` | PDF com as portarias de 24/11 |
| `http://localhost:8000/portarias?ultimas=5&modo=paginas` | Páginas com portarias das 5 últimas edições |
| `http://localhost:8000/portarias?edicao=1997&exigir=nomeação` | Só portarias que contêm o termo |
| `http://localhost:8000/edicoes` | Lista das edições disponíveis (JSON) |
| `http://localhost:8000/docs` | Documentação interativa |

Parâmetros de `/portarias`: `edicao`, `data` e `mes` (podem ser repetidos), `ultimas` (1 a 60), `modo` (`recorte` ou `paginas`), `exigir` e `url_lista`. É obrigatório informar `edicao`, `data`, `mes` ou `ultimas`. Pela API, `mes` devolve **um único PDF** com todas as portarias do mês. Os PDFs individuais só estão disponíveis pela linha de comando.

O total de portarias encontradas é devolvido no cabeçalho `X-Total-Portarias`.

### Configuração

A página de edições usada por padrão fica no arquivo `.env`:

```
URL_LISTA_PADRAO=https://guapimirim.rj.gov.br/novo-diario-2026/
```

Uma variável de ambiente com o mesmo nome tem prioridade sobre o `.env`. Quando o site publicar a página de outro ano, basta atualizar esse endereço.

## Como as portarias são identificadas

- Uma portaria começa num bloco cujo título inicia com **PORTARIA**, em maiúsculas e seguido de número (ex.: "PORTARIA Nº 123/2026", "PORTARIA GP Nº 45"). Cabeçalhos de seção ("PORTARIA" ou "PORTARIAS" sozinhos) e citações no meio do texto ("Portaria N.°167 de 2024") não contam.
- Ela termina quando aparece o título de outro ato em maiúsculas (DECRETO, LEI, EXTRATO, AVISO, EDITAL etc.).
- Cabeçalhos, rodapés e números de página são ignorados, e páginas em duas colunas são lidas na ordem correta.

Se o layout do diário mudar, as regras de detecção podem ser ajustadas nas constantes no início de `extrair_portarias.py` (`RE_INICIO`, `OUTROS_ATOS`, `MARGEM_CABECALHO`, `MARGEM_RODAPE`).

## Limitações

- PDFs escaneados (sem texto selecionável) são pulados, pois precisariam de OCR.
- A busca de edições depende de os links do site terem o formato "Diário nº 1997 ... 24/11". Se o site mudar, pode ser preciso ajustar `RE_EDICAO`.
