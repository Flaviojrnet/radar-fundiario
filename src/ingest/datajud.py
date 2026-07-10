"""
Ingestão DataJud — processos de conflito fundiário/possessório (CNJ).

Fonte: API Pública DataJud — https://api-publica.datajud.cnj.jus.br/
Documentação: https://datajud-wiki.cnj.jus.br/api-publica/

Autenticação: chave pública fornecida pelo CNJ na wiki.
Header: Authorization: APIKey <chave>

A chave pode ser alterada pelo CNJ a qualquer momento — consulte a wiki para
a versão vigente e atualize DATAJUD_API_KEY no .env.

Endpoint por tribunal: api_publica_{tribunal_lower}/_search
Ex TJPE: https://api-publica.datajud.cnj.jus.br/api_publica_tjpe/_search

Query: ElasticSearch DSL (POST com body JSON).
Paginação: search_after com campo dataAjuizamento ou _id.
"""
import json
import logging
import time
from pathlib import Path

import pandas as pd
import requests

from src.config import CFG

log = logging.getLogger(__name__)

RAW_DIR = Path(CFG["dados"]["raw_dir"])
RAW_DIR.mkdir(parents=True, exist_ok=True)

_BASE_URL = "https://api-publica.datajud.cnj.jus.br"


def _endpoint(tribunal: str) -> str:
    return f"{_BASE_URL}/api_publica_{tribunal.lower()}/_search"


def _headers() -> dict:
    key = CFG["datajud"]["api_key"]
    if not key:
        raise RuntimeError(
            "DATAJUD_API_KEY não configurada. "
            "Copie .env.example para .env e preencha a chave da wiki do CNJ."
        )
    return {
        "Authorization": f"APIKey {key}",
        "Content-Type": "application/json",
    }


def _build_query(
    classes_tpu: list[int],
    assuntos_tpu: list[int],
    page_size: int = 10000,
    search_after: list | None = None,
) -> dict:
    """
    Constrói query ElasticSearch para filtrar processos por classe ou assunto TPU.
    Usa bool/should para aceitar qualquer das classes OU qualquer dos assuntos.

    Nota: o campo 'assuntos' no DataJud NÃO é um tipo nested no ES —
    usar 'term' direto (não 'nested') para evitar HTTP 400.
    """
    class_filters = [{"term": {"classe.codigo": c}} for c in classes_tpu]
    assunto_filters = [{"term": {"assuntos.codigo": a}} for a in assuntos_tpu]

    query = {
        "size": page_size,
        "query": {
            "bool": {
                "should": class_filters + assunto_filters,
                "minimum_should_match": 1,
            }
        },
        "sort": [{"dataAjuizamento": "asc"}, {"dataHoraUltimaAtualizacao": "asc"}],
        "_source": [
            "numeroProcesso",
            "classe.codigo",
            "classe.nome",
            "assuntos",
            "dataAjuizamento",
            "orgaoJulgador.codigoMunicipioIBGE",
            "orgaoJulgador.municipio",
            "orgaoJulgador.nome",
            "movimentos",
        ],
    }
    if search_after:
        query["search_after"] = search_after

    return query


def ingest(tribunal: str | None = None) -> pd.DataFrame:
    """
    Baixa todos os processos fundiários/possessórios do tribunal e retorna DataFrame.

    Colunas: numero_processo, classe_cod, classe_nome, assuntos,
             data_ajuizamento, cod_ibge_municipio, municipio, orgao_julgador

    Cache em data/raw/datajud_{TRIBUNAL}.parquet.
    """
    tribunal = (tribunal or CFG["geo"]["tribunal"]).upper()
    cache_file = RAW_DIR / f"datajud_{tribunal}.parquet"

    if cache_file.exists():
        log.info("DataJud: usando cache %s", cache_file)
        return pd.read_parquet(cache_file)

    df = _fetch_all(tribunal)
    df.to_parquet(cache_file, index=False)
    log.info("DataJud: %d processos salvos em %s", len(df), cache_file)
    return df


def _fetch_all(tribunal: str) -> pd.DataFrame:
    """
    Executa uma query por código TPU (classe ou assunto) para evitar timeout
    em queries com muitos should-clauses simultâneos.
    Os resultados são desduplicados pelo número do processo.
    """
    url = _endpoint(tribunal)
    headers = _headers()
    classes = CFG["datajud"]["classes_tpu"]
    assuntos = CFG["datajud"]["assuntos_tpu"]
    page_size = 1000  # tamanho menor por página para evitar timeout

    all_records: dict[str, dict] = {}  # chave = numero_processo para deduplicação

    filtros = (
        [("classe.codigo", c) for c in classes]
        + [("assuntos.codigo", a) for a in assuntos]
    )

    for campo, valor in filtros:
        log.info("DataJud %s: buscando %s=%s", tribunal, campo, valor)
        search_after = None
        page = 0

        while True:
            query = {
                "size": page_size,
                "query": {"term": {campo: valor}},
                "sort": [{"dataAjuizamento": "asc"}, {"dataHoraUltimaAtualizacao": "asc"}],
                "_source": [
                    "numeroProcesso", "classe.codigo", "classe.nome", "assuntos",
                    "dataAjuizamento", "orgaoJulgador.codigoMunicipioIBGE",
                    "orgaoJulgador.municipio", "orgaoJulgador.nome",
                ],
            }
            if search_after:
                query["search_after"] = search_after

            try:
                r = requests.post(url, headers=headers, json=query, timeout=120)
                r.raise_for_status()
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status == 429:
                    log.warning("DataJud: rate limit — aguardando 10s")
                    time.sleep(10)
                    continue
                if status in (504, 502):
                    log.warning("DataJud: gateway timeout em %s=%s, página %d — abortando este filtro", campo, valor, page)
                    break
                raise

            hits = r.json().get("hits", {}).get("hits", [])
            if not hits:
                break

            for hit in hits:
                src = hit["_source"]
                num = src.get("numeroProcesso", "")
                if num not in all_records:
                    all_records[num] = {
                        "numero_processo": num,
                        "classe_cod": src.get("classe", {}).get("codigo"),
                        "classe_nome": src.get("classe", {}).get("nome"),
                        "assuntos": json.dumps(src.get("assuntos", []), ensure_ascii=False),
                        "data_ajuizamento": src.get("dataAjuizamento"),
                        "cod_ibge_municipio": str(
                            src.get("orgaoJulgador", {}).get("codigoMunicipioIBGE", "") or ""
                        ).zfill(7),
                        "municipio": src.get("orgaoJulgador", {}).get("municipio"),
                        "orgao_julgador": src.get("orgaoJulgador", {}).get("nome"),
                    }

            sort_vals = hits[-1].get("sort")
            if sort_vals and len(hits) == page_size:
                search_after = sort_vals
                page += 1
                time.sleep(1)
            else:
                break

        log.info("DataJud %s=%s: %d processos únicos acumulados", campo, valor, len(all_records))
        time.sleep(2)

    records = list(all_records.values())
    if not records:
        log.warning(
            "DataJud: nenhum processo retornado para %s. "
            "Verifique os códigos TPU em config.yaml e a chave da API.",
            tribunal,
        )

    return pd.DataFrame(records)


def ingest_populacao_rural(uf: str | None = None) -> pd.DataFrame:
    """
    Baixa população rural por município via IBGE SIDRA (Censo Demográfico 2022).

    Retorna DataFrame: cod_ibge, municipio, populacao_rural
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache_file = RAW_DIR / f"pop_rural_{uf}.parquet"

    if cache_file.exists():
        log.info("IBGE pop rural: usando cache %s", cache_file)
        return pd.read_parquet(cache_file)

    _uf_codes = {
        "AC": 12, "AL": 27, "AM": 13, "AP": 16, "BA": 29, "CE": 23,
        "DF": 53, "ES": 32, "GO": 52, "MA": 21, "MG": 31, "MS": 50,
        "MT": 51, "PA": 15, "PB": 25, "PE": 26, "PI": 22, "PR": 41,
        "RJ": 33, "RN": 24, "RS": 43, "SC": 42, "SE": 28, "SP": 35,
        "TO": 17, "RO": 11, "RR": 14,
    }
    uf_code = _uf_codes.get(uf)

    # SIDRA tabela 9514 — Censo 2022 — população total por município.
    # Nota: o filtro de situação de domicílio rural (c2/3) é incompatível com esta
    # tabela no formato API testado em 2026-07. Usa-se população total como proxy,
    # o que é documentado em docs/fontes.md e no relatório de qualidade.
    url = (
        f"https://apisidra.ibge.gov.br/values/t/9514/n6/in%20n3%20{uf_code}"
        "/v/93/p/2022"
    )
    log.info("IBGE SIDRA população: %s", url)
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
        rows = r.json()
        # Filtrar total: sexo=Total (D4C=6794), forma=Total (D5C=113635), idade=Total (D6C=100362)
        data_rows = [
            row for row in rows[1:]
            if row.get("D4C") == "6794"
            and row.get("D5C") == "113635"
            and row.get("D6C") == "100362"
        ]
        df = pd.DataFrame(data_rows)
        df = df.rename(columns={"D1C": "cod_ibge", "D1N": "municipio", "V": "populacao_rural"})
        df["cod_ibge"] = df["cod_ibge"].astype(str).str.zfill(7)
        df["populacao_rural"] = pd.to_numeric(df["populacao_rural"], errors="coerce").fillna(0)
        df = df[["cod_ibge", "municipio", "populacao_rural"]].drop_duplicates("cod_ibge")
        log.info("IBGE população: %d municípios carregados", len(df))
    except Exception as exc:
        log.warning("IBGE pop falhou: %s — usando API de localidades", exc)
        df = _pop_total_ibge(uf)

    df.to_parquet(cache_file, index=False)
    return df


def _pop_total_ibge(uf: str) -> pd.DataFrame:
    """Fallback: população total municipal do IBGE."""
    url = f"https://servicodados.ibge.gov.br/api/v3/agregados/4709/periodos/2022/variaveis/93?localidades=N6[in N3[{uf}]]"
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
        rows = []
        for item in data[0]["resultados"][0]["series"]:
            rows.append({
                "cod_ibge": str(item["localidade"]["id"]).zfill(7),
                "municipio": item["localidade"]["nome"],
                "populacao_rural": int(item["serie"].get("2022", 0) or 0),
            })
        return pd.DataFrame(rows)
    except Exception as exc:
        log.error("IBGE fallback também falhou: %s", exc)
        return pd.DataFrame(columns=["cod_ibge", "municipio", "populacao_rural"])
