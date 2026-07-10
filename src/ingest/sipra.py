"""
Ingestão SIPRA — assentamentos de reforma agrária (INCRA).

Fonte: CSV direto publicado pelo INCRA em gov.br
URL: https://www.gov.br/incra/pt-br/assuntos/reforma-agraria/assentamentosgeral.csv/@@download/file

Formato do arquivo (verificado em 2026-07):
  - Relatório por Superintendência Regional; 3 linhas de cabeçalho antes dos dados.
  - Linha de seção: "Superintendência Regional: ... - SR (XX);"
  - Linhas de dados: COD_SIPRA;NOME_PA;MUNICIPIO;AREA_HA;CAPACIDADE;FAMILIAS_ASSENTADAS;
                     FASE;TIPO;NUMERO;DATA_CRIACAO;FORMA_OBTENCAO;DATA_OBTENCAO
  - A UF é extraída dos dois primeiros caracteres do COD_SIPRA (ex: PE0005000 → PE).

Nota sobre titulação (I1):
  O CSV não disponibiliza campo 'FAMILIAS_TITULADAS' diretamente.
  Usa-se a FASE como proxy:
    FASE 07 → assentamento reconhecido fundiariamente (100% titulado)
    FASE 05-06 → consolidado / reconhecido parcialmente (proxy: 50% titulado)
    FASE 01-04 → implantação / estruturação / consolidação (proxy: 0% titulado)
  Esta limitação é documentada em docs/fontes.md e no relatório de qualidade.
"""
import logging
import re
from pathlib import Path

import pandas as pd
import requests

from src.config import CFG

log = logging.getLogger(__name__)

RAW_DIR = Path(CFG["dados"]["raw_dir"])
RAW_DIR.mkdir(parents=True, exist_ok=True)

# URL direta do CSV (não requer autenticação)
_URL_CSV = (
    "https://www.gov.br/incra/pt-br/assuntos/reforma-agraria/"
    "assentamentosgeral.csv/@@download/file"
)
_RAW_CSV = RAW_DIR / "sipra_brasil.csv"

# Proxy de titulação por fase SIPRA
_FASE_PCT_TITULADO = {
    "01": 0.00, "1": 0.00,
    "02": 0.00, "2": 0.00,
    "03": 0.00, "3": 0.00,
    "04": 0.00, "4": 0.00,
    "05": 0.50, "5": 0.50,
    "06": 0.80, "6": 0.80,
    "07": 1.00, "7": 1.00,
}


# ── mantido para os testes de unidade existentes ─────────────────────────────
_COL_MAP = {
    "uf": ["uf", "UF", "estado", "ESTADO"],
    "municipio": ["municipio", "MUNICIPIO", "município", "MUNICÍPIO", "nm_municipio"],
    "cod_ibge": ["cod_ibge", "COD_IBGE", "municipio_codigo", "cd_municipio", "codigo_ibge"],
    "nome_pa": ["nome_pa", "NOME_PA", "nome", "NOME", "nome_projeto"],
    "cod_sipra": ["cod_sipra", "COD_SIPRA", "codigo_sipra", "cd_sipra"],
    "familias_assentadas": [
        "familias_assentadas", "FAMILIAS_ASSENTADAS",
        "num_familias_assentadas", "familias", "FAMILIAS",
    ],
    "familias_tituladas": [
        "familias_tituladas", "FAMILIAS_TITULADAS",
        "num_familias_tituladas", "tituladas", "TITULADAS",
    ],
    "fase": ["fase", "FASE", "fase_projeto"],
    "capacidade": ["capacidade", "CAPACIDADE", "cap_familias"],
}


def _resolve_col(df: pd.DataFrame, key: str) -> str | None:
    for candidate in _COL_MAP[key]:
        if candidate in df.columns:
            return candidate
    return None


def ingest(uf: str | None = None) -> pd.DataFrame:
    """
    Baixa e padroniza os dados SIPRA.

    Retorna DataFrame com colunas:
        cod_sipra, nome_pa, uf, municipio,
        familias_assentadas, familias_tituladas (estimado via fase),
        pct_nao_tituladas, fase
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache_file = RAW_DIR / f"sipra_{uf}.parquet"

    if cache_file.exists():
        log.info("SIPRA: usando cache %s", cache_file)
        return pd.read_parquet(cache_file)

    df = _fetch_and_load(uf)
    df.to_parquet(cache_file, index=False)
    log.info("SIPRA: %d assentamentos salvos em %s", len(df), cache_file)
    return df


def _fetch_and_load(uf: str) -> pd.DataFrame:
    if not _RAW_CSV.exists():
        log.info("SIPRA: baixando CSV nacional de %s", _URL_CSV)
        r = requests.get(_URL_CSV, timeout=120)
        r.raise_for_status()
        _RAW_CSV.write_bytes(r.content)
        log.info("SIPRA: CSV salvo (%d bytes)", _RAW_CSV.stat().st_size)

    df = _parse_csv(_RAW_CSV)

    df_uf = df[df["uf"] == uf].copy()
    if len(df_uf) == 0:
        raise RuntimeError(f"SIPRA: nenhum registro encontrado para UF={uf}")

    return _standardize(df_uf, uf)


def _parse_csv(path: Path) -> pd.DataFrame:
    """
    Lê o relatório CSV do SIPRA (formato INCRA/gov.br).

    O arquivo não tem cabeçalho fixo de colunas por linha — os dados de cada
    assentamento começam na quarta linha em diante, identificados pelo código
    SIPRA no primeiro campo (ex: PE0005000). A UF é extraída desse código.
    """
    colunas = [
        "cod_sipra", "nome_pa", "municipio", "area_ha",
        "capacidade", "familias_assentadas",
        "fase", "tipo", "numero", "data_criacao",
        "forma_obtencao", "data_obtencao",
    ]
    rows = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            line = line.rstrip("\n\r")
            m = re.match(r'^([A-Z]{2}\d{7});(.+)', line)
            if not m:
                continue
            fields = line.split(";")
            # Padeia ou trunca para o número exato de colunas
            fields = (fields + [""] * len(colunas))[:len(colunas)]
            row = dict(zip(colunas, fields))
            row["uf"] = row["cod_sipra"][:2]
            rows.append(row)

    df = pd.DataFrame(rows)
    # Limpar espaços extras no município
    df["municipio"] = df["municipio"].str.strip()
    return df


def _standardize(df: pd.DataFrame, uf: str) -> pd.DataFrame:
    """
    Testa se o DataFrame já vem no formato do relatório INCRA (colunas fixas)
    ou em um formato tabular alternativo (para compatibilidade com os testes).
    """
    # Detecção: se vier com colunas canônicas do relatório INCRA → fluxo real
    if "familias_assentadas" in df.columns and "fase" in df.columns:
        return _standardize_relatorio(df, uf)
    # Fallback: formato tabular com colunas variáveis (versões antigas de CSV)
    return _standardize_tabular(df, uf)


def _standardize_relatorio(df: pd.DataFrame, uf: str) -> pd.DataFrame:
    out = pd.DataFrame()
    out["cod_sipra"] = df["cod_sipra"].astype(str)
    out["nome_pa"] = df["nome_pa"].str.strip()
    out["uf"] = uf
    out["municipio"] = df["municipio"].str.upper()
    out["fase"] = df["fase"].astype(str).str.strip().str.zfill(2)

    # Famílias assentadas (col 5 do relatório = FAMILIAS ASSENT.)
    out["familias_assentadas"] = pd.to_numeric(
        df["familias_assentadas"], errors="coerce"
    ).fillna(0)

    # Titulação estimada via proxy de fase
    out["familias_tituladas"] = out.apply(
        lambda r: r["familias_assentadas"] * _FASE_PCT_TITULADO.get(r["fase"].lstrip("0") or "0", 0.0),
        axis=1,
    )

    out["pct_nao_tituladas"] = (
        (out["familias_assentadas"] - out["familias_tituladas"])
        / out["familias_assentadas"].replace(0, float("nan"))
    )

    return out.reset_index(drop=True)


def _standardize_tabular(df: pd.DataFrame, uf: str) -> pd.DataFrame:
    """Compatibilidade com DataFrames tabulares usados nos testes de unidade."""
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]

    col_uf = _resolve_col(df, "uf")
    col_mun = _resolve_col(df, "municipio")
    col_nome = _resolve_col(df, "nome_pa")
    col_cod = _resolve_col(df, "cod_sipra")
    col_ibge = _resolve_col(df, "cod_ibge")
    col_assentadas = _resolve_col(df, "familias_assentadas")
    col_tituladas = _resolve_col(df, "familias_tituladas")
    col_fase = _resolve_col(df, "fase")

    if col_uf:
        df = df[df[col_uf].str.upper().str.strip() == uf].copy()
    if len(df) == 0:
        raise RuntimeError(f"SIPRA: nenhum registro encontrado para UF={uf}")

    out = pd.DataFrame()
    out["cod_sipra"] = df[col_cod].astype(str) if col_cod else pd.NA
    out["nome_pa"] = df[col_nome].str.strip() if col_nome else pd.NA
    out["uf"] = uf
    out["municipio"] = df[col_mun].str.strip().str.upper() if col_mun else pd.NA
    out["cod_ibge"] = df[col_ibge].astype(str).str.zfill(7) if col_ibge else pd.NA
    out["familias_assentadas"] = (
        pd.to_numeric(df[col_assentadas], errors="coerce").fillna(0)
        if col_assentadas else pd.Series(0, index=df.index)
    )
    out["familias_tituladas"] = (
        pd.to_numeric(df[col_tituladas], errors="coerce").fillna(0)
        if col_tituladas else pd.Series(0, index=df.index)
    )
    out["fase"] = df[col_fase].astype(str) if col_fase else pd.NA
    out["pct_nao_tituladas"] = (
        (out["familias_assentadas"] - out["familias_tituladas"])
        / out["familias_assentadas"].replace(0, float("nan"))
    )
    return out.reset_index(drop=True)
