#!/usr/bin/env python3
"""
API que devolve, em PDF, só as portarias de uma edição do Diário Oficial de Guapimirim.
Lê tudo direto do site da prefeitura — nada é baixado para o disco.

Instalação:
  pip install pymupdf beautifulsoup4 requests fastapi uvicorn

Executar (na mesma pasta do extrair_portarias.py):
  uvicorn api_portarias:app --host 0.0.0.0 --port 8000

Uso:
  http://localhost:8000/portarias?edicao=1997            -> PDF só com as portarias
  http://localhost:8000/portarias?data=24/11
  http://localhost:8000/portarias?ultimas=5&modo=paginas
  http://localhost:8000/edicoes                          -> lista de edições disponíveis
  http://localhost:8000/docs                             -> documentação interativa
"""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response

import extrair_portarias as ep


def _carregar_env(caminho: Path = Path(__file__).with_name(".env")) -> None:
    """Lê CHAVE=valor do .env (sem sobrescrever variáveis já definidas no ambiente)."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_env()

URL_LISTA_PADRAO = os.getenv("URL_LISTA_PADRAO", "https://guapimirim.rj.gov.br/novo-diario-2026/")

app = FastAPI(title="Portarias do Diário Oficial de Guapimirim")


@app.get("/edicoes")
def edicoes(url_lista: str = URL_LISTA_PADRAO):
    return ep.listar_edicoes(url_lista)


@app.get("/portarias", response_class=Response)
def portarias(
    edicao: list[int] | None = Query(None, description="nº da edição, ex.: 1997 (pode repetir)"),
    data: list[str] | None = Query(None, description="data dd/mm, ex.: 24/11 (pode repetir)"),
    ultimas: int | None = Query(None, ge=1, le=60, description="as N edições mais recentes"),
    mes: list[int] | None = Query(None, description="mês 1-12, ex.: 11 (pode repetir)"),
    modo: str = Query("recorte", pattern="^(recorte|paginas)$"),
    exigir: str | None = Query(None, description="termo obrigatório no texto da portaria"),
    url_lista: str = URL_LISTA_PADRAO,
):
    if not (edicao or data or ultimas or mes):
        raise HTTPException(400, "Informe edicao, data, mes ou ultimas.")
    if mes and any(not 1 <= m <= 12 for m in mes):
        raise HTTPException(422, "mes deve estar entre 1 e 12.")
    try:
        documentos = ep.pdfs_do_site(url_lista, edicao, data, ultimas, mes)
        pdf, total = ep.extrair(documentos, modo, exigir)
    except SystemExit as e:  # filtros sem resultado
        raise HTTPException(404, str(e))
    if total == 0:
        raise HTTPException(404, "Nenhuma portaria encontrada nessa(s) edição(ões).")

    nome = "portarias-" + "-".join(map(str, edicao or [])) or "portarias"
    return Response(
        content=pdf.tobytes(garbage=3, deflate=True),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nome.strip("-")}.pdf"',
                 "X-Total-Portarias": str(total)},
    )
