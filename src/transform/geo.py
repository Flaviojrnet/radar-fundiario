"""
Padronização geográfica — mapeia dados de cada fonte para código IBGE de município.

Estratégia:
1. Baixa malha de municípios da UF via API IBGE (GeoJSON).
2. Faz join por nome quando o código IBGE não está disponível na fonte.
3. Usa fuzzy matching (distância de Levenshtein via difflib) para tolerar variações.
"""
import logging
import unicodedata
from difflib import get_close_matches
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from src.config import CFG

log = logging.getLogger(__name__)

RAW_DIR = Path(CFG["dados"]["raw_dir"])
RAW_DIR.mkdir(parents=True, exist_ok=True)

_IBGE_MALHA_URL = (
    "https://servicodados.ibge.gov.br/api/v3/malhas/estados/{uf}"
    "?formato=application/json&resolucao=5&intrarregiao=municipio"
)
_IBGE_MUNICIPIOS_URL = (
    "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
)


def _normalize(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.upper().strip()


def municipios_ibge(uf: str | None = None) -> pd.DataFrame:
    """
    Retorna DataFrame com: cod_ibge (7 dígitos), nome, nome_norm
    para todos os municípios da UF.
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache = RAW_DIR / f"municipios_{uf}.parquet"
    if cache.exists():
        return pd.read_parquet(cache)

    url = _IBGE_MUNICIPIOS_URL.format(uf=uf)
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()
    df = pd.DataFrame([{
        "cod_ibge": str(m["id"]).zfill(7),
        "nome": m["nome"],
        "nome_norm": _normalize(m["nome"]),
    } for m in data])
    df.to_parquet(cache, index=False)
    log.info("IBGE: %d municípios de %s carregados", len(df), uf)
    return df


def malha_municipios(uf: str | None = None) -> gpd.GeoDataFrame:
    """
    Retorna GeoDataFrame com polígonos municipais da UF (IBGE).
    Colunas: cod_ibge, nome, geometry
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache = RAW_DIR / f"malha_{uf}.parquet"
    if cache.exists():
        return gpd.read_parquet(cache)

    url = _IBGE_MALHA_URL.format(uf=uf)
    log.info("IBGE malha: %s", url)
    r = requests.get(url, timeout=60)
    r.raise_for_status()

    import io as _io
    content = r.content
    gdf = gpd.read_file(_io.BytesIO(content))

    # Garantir que a CRS esteja definida (IBGE TopoJSON/GeoJSON é sempre SIRGAS 2000 = EPSG:4674)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4674")

    muns = municipios_ibge(uf)
    # A malha IBGE traz o codarea (7 dígitos) como identificador
    for col in ["codarea", "GEOCODIGO", "CD_GEOCMU", "CD_MUN"]:
        if col in gdf.columns:
            gdf = gdf.rename(columns={col: "cod_ibge"})
            break

    if "cod_ibge" not in gdf.columns:
        gdf["nome_norm"] = gdf.get("NM_MUN", gdf.get("name", "")).apply(_normalize)
        gdf = gdf.merge(muns[["cod_ibge", "nome_norm"]], on="nome_norm", how="left")
    else:
        gdf["cod_ibge"] = gdf["cod_ibge"].astype(str).str.zfill(7)
        gdf = gdf.merge(muns[["cod_ibge", "nome"]], on="cod_ibge", how="left")

    gdf = gdf.to_crs("EPSG:4326")
    gdf.to_parquet(cache, index=False)
    return gdf


def join_por_nome(
    df: pd.DataFrame,
    col_nome: str,
    uf: str | None = None,
    cutoff: float = 0.80,
) -> pd.DataFrame:
    """
    Adiciona coluna 'cod_ibge' ao df fazendo match por nome de município.
    Usa fuzzy matching para tolerar variações de grafia.
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    muns = municipios_ibge(uf)
    lookup = dict(zip(muns["nome_norm"], muns["cod_ibge"]))
    nomes_ref = list(lookup.keys())

    def resolve(nome: str) -> str:
        key = _normalize(str(nome))
        if key in lookup:
            return lookup[key]
        matches = get_close_matches(key, nomes_ref, n=1, cutoff=cutoff)
        if matches:
            return lookup[matches[0]]
        return ""

    df = df.copy()
    df["cod_ibge"] = df[col_nome].map(resolve)
    unmatched = df["cod_ibge"].eq("").sum()
    if unmatched:
        log.warning(
            "geo: %d registros sem match de município (cutoff=%.2f). "
            "Amostras: %s",
            unmatched, cutoff,
            df.loc[df["cod_ibge"] == "", col_nome].head(5).tolist(),
        )
    return df
