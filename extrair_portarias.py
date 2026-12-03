#!/usr/bin/env python3
"""
Extrai somente as PORTARIAS de Diários Oficiais em PDF e gera um novo PDF.

Entradas aceitas:
  - a URL da página de edições do site (ex.: https://guapimirim.rj.gov.br/novo-diario-2026/)
    -> o script entra na edição pedida, acha o PDF e lê direto da internet, sem salvar
  - um arquivo .html com links para os PDFs (locais ou URLs)
  - um arquivo .pdf
  - uma pasta com vários .pdf

Modos de saída:
  - recorte  (padrão): recorta apenas os blocos de texto das portarias,
                       mantendo a aparência original, e os empilha em páginas A4.
  - paginas          : copia as páginas inteiras que contêm portarias.

Exemplos:
  python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --edicao 1997
  python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --data 24/11
  python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --ultimas 5
  python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --mes 11
  python extrair_portarias.py https://guapimirim.rj.gov.br/novo-diario-2026/ --mes 11 --separar portaria
  python extrair_portarias.py diarios.html
  python extrair_portarias.py diarios.html --base-url https://site.da.prefeitura/
  python extrair_portarias.py pasta_pdfs/ --modo paginas
  python extrair_portarias.py diario.pdf --exigir Guapimirim --saida so_portarias.pdf

Dependências:
  pip install pymupdf beautifulsoup4 requests
"""

import argparse
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pymupdf  # PyMuPDF

# --------------------------------------------------------------------------
# Regras de detecção (ajuste conforme o layout do seu diário)
# --------------------------------------------------------------------------

# Início de uma portaria: bloco que começa com "PORTARIA" (ex.: "PORTARIA Nº 123/2026",
# "PORTARIA GP Nº 45", "PORTARIA SEMAD Nº 10"...)
# (o subtítulo de seção "PORTARIAS", no plural, não conta como início)
# Só MAIÚSCULAS e com número: evita citações no meio do texto ("Portaria N.°167 de 2024")
# e o cabeçalho de seção "PORTARIA" sozinho.
RE_INICIO = re.compile(r"^\s*PORTARIA\b(?!S).*\d")

# Cabeçalho de seção ("PORTARIA", "PORTARIAS") que às vezes vem no mesmo bloco do título
RE_CABECALHO_SECAO = re.compile(r"^\s*PORTARIAS?\s*$")

# Início de qualquer outro ato: encerra a portaria corrente.
OUTROS_ATOS = [
    r"DECRETOS?", r"LEIS?(\s+COMPLEMENTAR)?", r"EXTRATOS?", r"AVISOS?", r"EDITA(L|IS)",
    r"RESOLU[ÇC](ÃO|ÕES)", r"ATAS?\b", r"TERMOS?", r"CONTRATOS?", r"ERRATAS?",
    r"DELIBERA[ÇC](ÃO|ÕES)", r"INSTRU[ÇC](ÃO|ÕES)\s+NORMATIVAS?", r"CONVOCA[ÇC](ÃO|ÕES)",
    r"HOMOLOGA[ÇC](ÃO|ÕES)", r"RATIFICA[ÇC](ÃO|ÕES)", r"ADJUDICA[ÇC](ÃO|ÕES)",
    r"COMUNICADOS?", r"NOTIFICA[ÇC](ÃO|ÕES)", r"ATOS?\s+DO", r"DESPACHOS?",
    r"PODER\s+LEGISLATIVO", r"C[ÂA]MARA\s+MUNICIPAL", r"SECRETARIA\s+MUNICIPAL\s+DE",
    r"GABINETE\s+DO", r"ERRATA",
]
RE_FIM = re.compile(r"^\s*(" + "|".join(OUTROS_ATOS) + r")\b")  # só MAIÚSCULAS (títulos)

# Textos de cabeçalho/rodapé que nunca devem entrar no recorte
RE_LIXO = re.compile(r"(^\s*DI[ÁA]RIO\s+OFICIAL|^\s*P[áa]gina\s+\d+\s*$|^\s*\d+\s*$)",
                     re.IGNORECASE)

MARGEM_CABECALHO = 0.07  # fração do topo da página considerada cabeçalho
MARGEM_RODAPE = 0.11     # fração da base da página considerada rodapé


# --------------------------------------------------------------------------
# Coleta dos PDFs
# --------------------------------------------------------------------------
def coletar_pdfs(entrada: Path, base_url: str | None, pasta_tmp: Path) -> list[Path]:
    if entrada.is_dir():
        return sorted(entrada.glob("*.pdf")) + sorted(entrada.glob("*.PDF"))
    if entrada.suffix.lower() == ".pdf":
        return [entrada]
    if entrada.suffix.lower() in (".html", ".htm"):
        return pdfs_do_html(entrada, base_url, pasta_tmp)
    sys.exit(f"Entrada não reconhecida: {entrada}")


def pdfs_do_html(html: Path, base_url: str | None, pasta_tmp: Path) -> list[Path]:
    from bs4 import BeautifulSoup

    sopa = BeautifulSoup(html.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    links = []
    for tag in sopa.find_all(["a", "iframe", "embed", "object"]):
        href = tag.get("href") or tag.get("src") or tag.get("data")
        if href and ".pdf" in href.lower() and href not in links:
            links.append(href)

    print(f"{len(links)} link(s) de PDF encontrado(s) no HTML.")
    arquivos = []
    for i, href in enumerate(links, 1):
        if base_url:
            href = urljoin(base_url, href)
        if href.startswith(("http://", "https://")):
            destino = pasta_tmp / f"{i:03d}_{Path(urlparse(href).path).name or 'diario.pdf'}"
            if baixar(href, destino):
                arquivos.append(destino)
        else:
            caminho = (html.parent / href).resolve()
            if caminho.exists():
                arquivos.append(caminho)
            else:
                print(f"  ! não encontrado: {caminho} (use --base-url se forem links do site)")
    return arquivos


def baixar(url: str, destino: Path) -> bool:
    import requests

    try:
        r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        destino.write_bytes(r.content)
        print(f"  baixado: {url}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  ! falha ao baixar {url}: {e}")
        return False


# --------------------------------------------------------------------------
# Leitura direto do site (sem baixar arquivos para o disco)
# --------------------------------------------------------------------------
CABECALHOS = {"User-Agent": "Mozilla/5.0 (extrator de portarias)"}
RE_EDICAO = re.compile(r"di[áa]rio[\s\-_]*(?:n[º°o.]*\s*)?(\d{3,5})\D+(\d{1,2})[/\-](\d{1,2})", re.IGNORECASE)


def _get(url: str):
    import requests

    r = requests.get(url, timeout=60, headers=CABECALHOS)
    r.raise_for_status()
    return r


def listar_edicoes(url_lista: str) -> list[dict]:
    """Lê a página de edições e retorna [{'numero', 'data', 'url'}], mais recente primeiro."""
    from bs4 import BeautifulSoup

    sopa = BeautifulSoup(_get(url_lista).text, "html.parser")
    edicoes, vistos = [], set()
    for a in sopa.find_all("a", href=True):
        texto = f"{a.get_text(' ', strip=True)} {a['href']}"
        m = RE_EDICAO.search(texto)
        if not m:
            continue
        url = urljoin(url_lista, a["href"])
        if url in vistos:
            continue
        vistos.add(url)
        edicoes.append({"numero": int(m.group(1)),
                        "data": f"{int(m.group(2)):02d}/{int(m.group(3)):02d}",
                        "url": url})
    edicoes.sort(key=lambda e: e["numero"], reverse=True)
    return edicoes


def url_pdf_da_edicao(url_edicao: str) -> str | None:
    """Abre a página da edição e devolve o link do PDF (botão 'Baixar', iframe, etc.)."""
    from bs4 import BeautifulSoup

    if url_edicao.lower().split("?")[0].endswith(".pdf"):
        return url_edicao
    sopa = BeautifulSoup(_get(url_edicao).text, "html.parser")
    for tag in sopa.find_all(["a", "iframe", "embed", "object", "source"]):
        href = tag.get("href") or tag.get("src") or tag.get("data") or ""
        if ".pdf" in href.lower():
            # visualizadores do tipo ...viewer?file=URL_DO_PDF
            m = re.search(r"[?&](?:file|url)=([^&]+\.pdf)", href, re.IGNORECASE)
            from urllib.parse import unquote
            return urljoin(url_edicao, unquote(m.group(1)) if m else href)
    return None


def pdfs_do_site(url_lista, edicao=None, data=None, ultimas=None, mes=None):
    """Gera (nome, documento PyMuPDF) lendo os PDFs direto da internet, em memória.
    `mes` é uma lista de meses (1-12); a página de edições já é de um único ano."""
    edicoes = listar_edicoes(url_lista)
    print(f"{len(edicoes)} edição(ões) encontrada(s) na página.")
    if edicao:
        edicoes = [e for e in edicoes if e["numero"] in edicao]
    if data:
        edicoes = [e for e in edicoes if e["data"] in data]
    if mes:
        meses = {f"{m:02d}" for m in mes}
        edicoes = [e for e in edicoes if e["data"][3:] in meses]
    if ultimas:
        edicoes = edicoes[:ultimas]
    if not edicoes:
        sys.exit("Nenhuma edição corresponde ao filtro pedido.")
    if mes:
        edicoes.reverse()  # mês inteiro: processa em ordem cronológica
        print(f"{len(edicoes)} edição(ões) no(s) mês(es) pedido(s).")
    for e in edicoes:
        # numa busca grande, falha em uma edição não deve derrubar as demais
        try:
            url_pdf = url_pdf_da_edicao(e["url"])
            if not url_pdf:
                print(f"- Diário {e['numero']} ({e['data']}): PDF não encontrado em {e['url']}")
                continue
            print(f"- Diário {e['numero']} ({e['data']}): lendo {url_pdf}")
            doc = pymupdf.open(stream=_get(url_pdf).content, filetype="pdf")
        except Exception as erro:  # noqa: BLE001
            print(f"- Diário {e['numero']} ({e['data']}): falha ao ler ({erro}), pulando.")
            continue
        yield f"Diário {e['numero']} - {e['data']}", doc


# --------------------------------------------------------------------------
# Leitura e detecção
# --------------------------------------------------------------------------
def blocos_em_ordem_de_leitura(pagina: pymupdf.Page):
    """Retorna blocos de texto na ordem de leitura, tratando layout em 2+ colunas.
    Blocos de largura total funcionam como 'divisores' entre faixas de colunas."""
    larg = pagina.rect.width
    alt = pagina.rect.height
    blocos = []
    for x0, y0, x1, y1, texto, *_resto, tipo in pagina.get_text("blocks"):
        if tipo != 0 or not texto.strip():
            continue
        r = pymupdf.Rect(x0, y0, x1, y1)
        # cabeçalho/rodapé (nº da página, nome do diário, slogan) nunca entra
        if y1 < alt * MARGEM_CABECALHO or y0 > alt * (1 - MARGEM_RODAPE) or RE_LIXO.search(texto):
            continue
        blocos.append((r, texto))

    largos = sorted([b for b in blocos if b[0].width > larg * 0.6], key=lambda b: b[0].y0)
    estreitos = [b for b in blocos if b[0].width <= larg * 0.6]

    ordem, topo = [], 0.0
    for divisor in largos + [(pymupdf.Rect(0, alt + 1, larg, alt + 2), None)]:
        faixa = [b for b in estreitos if topo <= b[0].y0 < divisor[0].y0]
        # coluna = metade da página onde fica o centro do bloco; depois, de cima para baixo
        faixa.sort(key=lambda b: ((b[0].x0 + b[0].x1) / 2 >= larg / 2, b[0].y0))
        ordem.extend(faixa)
        if divisor[1] is not None:
            ordem.append(divisor)
        topo = divisor[0].y0
    return ordem


def encontrar_portarias(doc: pymupdf.Document):
    """Lista de portarias; cada uma = {'titulo', 'texto', 'trechos': [(nº página, Rect)]}."""
    portarias, atual = [], None
    for pno, pagina in enumerate(doc):
        for rect, texto in blocos_em_ordem_de_leitura(pagina):
            linhas = texto.strip().splitlines()
            while len(linhas) > 1 and RE_CABECALHO_SECAO.match(linhas[0]):
                linhas.pop(0)  # pula o cabeçalho de seção e olha o título de fato
            primeira_linha = linhas[0]
            if RE_INICIO.match(primeira_linha):
                atual = {"titulo": primeira_linha.strip(), "texto": "", "trechos": []}
                portarias.append(atual)
            elif RE_FIM.match(primeira_linha):
                atual = None
            if atual is not None:
                atual["texto"] += texto
                atual["trechos"].append((pno, rect))
    return portarias


# --------------------------------------------------------------------------
# Geração do PDF
# --------------------------------------------------------------------------
def gerar_por_paginas(saida: pymupdf.Document, doc: pymupdf.Document, portarias):
    paginas = sorted({pno for p in portarias for pno, _ in p["trechos"]})
    for pno in paginas:
        saida.insert_pdf(doc, from_page=pno, to_page=pno)


class Empilhador:
    """Cola recortes do PDF original, um abaixo do outro, em páginas A4."""

    def __init__(self, saida: pymupdf.Document, margem=36):
        self.saida, self.m = saida, margem
        self.pagina = None
        self.y = 0
        self.w, self.h = pymupdf.paper_size("a4")

    def nova_pagina(self):
        self.pagina = self.saida.new_page(width=self.w, height=self.h)
        self.y = self.m

    def colar(self, origem: pymupdf.Document, pno: int, clip: pymupdf.Rect, espaco=4):
        clip = clip + (-2, -2, 2, 2)
        larg_util = self.w - 2 * self.m
        escala = min(1.0, larg_util / clip.width)
        largura, altura = clip.width * escala, clip.height * escala
        if self.pagina is None or self.y + altura > self.h - self.m:
            self.nova_pagina()
        alvo = pymupdf.Rect(self.m, self.y, self.m + largura, self.y + altura)
        self.pagina.show_pdf_page(alvo, origem, pno, clip=clip)
        self.y += altura + espaco

    def rotulo(self, texto: str):
        if self.pagina is None or self.y + 20 > self.h - self.m:
            self.nova_pagina()
        self.pagina.insert_text((self.m, self.y + 10), texto, fontsize=8, color=(0.4, 0.4, 0.4))
        self.y += 16


def unir_trechos(trechos, folga=25):
    """Junta blocos seguidos da mesma página e mesma coluna num único retângulo."""
    unidos = []
    for pno, r in trechos:
        if unidos:
            pno_ant, ant = unidos[-1]
            mesma_coluna = r.x0 < ant.x1 and r.x1 > ant.x0
            if pno == pno_ant and mesma_coluna and -5 <= r.y0 - ant.y1 <= folga:
                unidos[-1] = (pno, ant | r)
                continue
        unidos.append((pno, pymupdf.Rect(r)))
    return unidos


def gerar_por_recorte(emp: Empilhador, doc: pymupdf.Document, nome: str, portarias):
    emp.rotulo(f"Fonte: {nome}")
    for p in portarias:
        for pno, rect in unir_trechos(p["trechos"]):
            emp.colar(doc, pno, rect)
        emp.y += 12  # espaço entre portarias


# --------------------------------------------------------------------------
def portarias_do_documento(nome: str, doc: pymupdf.Document, exigir=None) -> list[dict]:
    """Detecta as portarias de um diário, aplica o filtro `exigir` e imprime o resumo."""
    if not any(pg.get_text().strip() for pg in doc):
        print(f"  {nome}: sem texto (PDF escaneado) — precisa de OCR, pulando.")
        return []
    portarias = encontrar_portarias(doc)
    if exigir:
        portarias = [p for p in portarias if exigir.lower() in p["texto"].lower()]
    print(f"  {nome}: {len(portarias)} portaria(s)")
    for p in portarias:
        print(f"    • {p['titulo'][:90]}")
    return portarias


def adicionar_ao_pdf(saida, emp, doc, nome, portarias, modo):
    if modo == "paginas":
        gerar_por_paginas(saida, doc, portarias)
    else:
        gerar_por_recorte(emp, doc, nome, portarias)


def extrair(documentos, modo="recorte", exigir=None) -> tuple[pymupdf.Document, int]:
    """Recebe [(nome, documento)] e devolve (PDF só com portarias, quantidade)."""
    saida = pymupdf.open()
    emp = Empilhador(saida)
    total = 0
    for nome, doc in documentos:
        portarias = portarias_do_documento(nome, doc, exigir)
        if portarias:
            total += len(portarias)
            adicionar_ao_pdf(saida, emp, doc, nome, portarias, modo)
    return saida, total


def nome_de_arquivo(texto: str, limite=80) -> str:
    """'Diário 1999 - 27/11' -> 'Diario_1999_27-11' (seguro para Windows)."""
    import unicodedata

    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"[/\\]", "-", texto)
    texto = re.sub(r"[^\w\-]+", "_", texto).strip("_-")
    return re.sub(r"_?-_?", "-", texto)[:limite] or "sem_nome"


def extrair_separado(documentos, pasta: Path, separar="diario", modo="recorte", exigir=None):
    """Salva um PDF por diário (separar='diario') ou um por portaria (separar='portaria')
    dentro de `pasta`. Devolve (lista de arquivos gerados, total de portarias, diários sem portaria)."""
    pasta.mkdir(parents=True, exist_ok=True)
    gerados, total, sem_portaria = [], 0, []

    def salvar(pdf: pymupdf.Document, arquivo: Path):
        pdf.save(arquivo, garbage=3, deflate=True)
        pdf.close()
        gerados.append(arquivo)

    for nome, doc in documentos:
        portarias = portarias_do_documento(nome, doc, exigir)
        if not portarias:
            sem_portaria.append(nome)
            doc.close()
            continue
        total += len(portarias)
        base = nome_de_arquivo(nome)
        if separar == "portaria":
            for i, p in enumerate(portarias, 1):
                pdf = pymupdf.open()
                adicionar_ao_pdf(pdf, Empilhador(pdf), doc, nome, [p], modo)
                salvar(pdf, pasta / f"{base}_{i:02d}_{nome_de_arquivo(p['titulo'], 60)}.pdf")
        else:
            pdf = pymupdf.open()
            adicionar_ao_pdf(pdf, Empilhador(pdf), doc, nome, portarias, modo)
            salvar(pdf, pasta / f"{base}.pdf")
        doc.close()  # libera a memória antes do próximo diário
    return gerados, total, sem_portaria


def main():
    ap = argparse.ArgumentParser(description="Extrai só as portarias de Diários Oficiais em PDF.")
    ap.add_argument("entrada", help="URL da página de edições, arquivo .html, .pdf ou pasta com PDFs")
    ap.add_argument("--saida", type=Path, default=Path("portarias.pdf"))
    ap.add_argument("--modo", choices=["recorte", "paginas"], default="recorte")
    ap.add_argument("--base-url", help="URL base para links relativos do HTML")
    ap.add_argument("--exigir", help='mantém só portarias cujo texto contém este termo (ex.: "Guapimirim")')
    ap.add_argument("--edicao", type=int, nargs="+", help="nº da(s) edição(ões), ex.: --edicao 1997 1996")
    ap.add_argument("--data", nargs="+", help="data(s) dd/mm, ex.: --data 24/11")
    ap.add_argument("--ultimas", type=int, help="processa as N edições mais recentes")
    ap.add_argument("--mes", type=int, nargs="+", choices=range(1, 13), metavar="MES",
                    help="mês(es) 1-12, ex.: --mes 11 (gera um PDF por diário com portaria)")
    ap.add_argument("--separar", choices=["diario", "portaria"],
                    help="gera PDFs individuais: um por diário ou um por portaria "
                         "(padrão com --mes: diario)")
    ap.add_argument("--pasta", type=Path,
                    help="pasta dos PDFs individuais (padrão: portarias_mes_MM ou portarias_separadas)")
    args = ap.parse_args()

    separar = args.separar or ("diario" if args.mes else None)

    with tempfile.TemporaryDirectory() as tmp:
        if args.entrada.startswith(("http://", "https://")):
            if not (args.edicao or args.data or args.ultimas or args.mes):
                sys.exit("Informe qual edição: --edicao 1997, --data 24/11, --mes 11 ou --ultimas N")
            documentos = pdfs_do_site(args.entrada, args.edicao, args.data, args.ultimas, args.mes)
        else:
            if args.mes:
                sys.exit("--mes só funciona com a URL da página de edições do site.")
            pdfs = coletar_pdfs(Path(args.entrada), args.base_url, Path(tmp))
            if not pdfs:
                sys.exit("Nenhum PDF encontrado.")
            documentos = ((p.name, pymupdf.open(p)) for p in pdfs)

        if separar:
            pasta = args.pasta or Path(
                "portarias_mes_" + "_".join(f"{m:02d}" for m in args.mes) if args.mes
                else "portarias_separadas")
            gerados, total, sem_portaria = extrair_separado(
                documentos, pasta, separar, args.modo, args.exigir)
            print(f"\nResumo: {total} portaria(s) em {len(gerados)} PDF(s); "
                  f"{len(sem_portaria)} diário(s) sem portaria.")
            if sem_portaria:
                print("  Sem portaria: " + ", ".join(sem_portaria))
            if total == 0:
                sys.exit("Nenhuma portaria encontrada.")
            print(f"PDFs salvos em {pasta.resolve()}")
            return

        saida, total = extrair(documentos, args.modo, args.exigir)
        if total == 0:
            sys.exit("Nenhuma portaria encontrada.")
        saida.save(args.saida, garbage=3, deflate=True)
        print(f"\n{total} portaria(s) salvas em {args.saida.resolve()}")


if __name__ == "__main__":
    main()
