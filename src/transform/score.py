"""
Cálculo do Escore de Priorização Territorial (Radar Fundiário-PE).

Metodologia completa em docs/metodologia.md.

Indicadores (por município):
    I1 = % famílias não tituladas em assentamentos (SIPRA)
    I2 = % área rural não certificada pelo SIGEF (malha vazia)
    I3 = processos de conflito de posse por 10 mil hab. rurais (DataJud + IBGE)

Escore final:
    E = w1*norm(I1) + w2*norm(I2) + w3*norm(I3)
    onde norm() é normalização min-max em [0, 100].
    Pesos w1, w2, w3 configurados em config.yaml (padrão: 0.40, 0.35, 0.25).
"""
import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd

from src.config import CFG
from src.transform import geo

log = logging.getLogger(__name__)

INTERIM_DIR = Path(CFG["dados"]["interim_dir"])
PROCESSED_DIR = Path(CFG["dados"]["processed_dir"])
INTERIM_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


def _minmax(s: pd.Series) -> pd.Series:
    mn, mx = s.min(), s.max()
    if mx == mn:
        return pd.Series(50.0, index=s.index)
    return (s - mn) / (mx - mn) * 100


def calcular_indicador1_sipra(df_sipra: pd.DataFrame, uf: str | None = None) -> pd.DataFrame:
    """
    Agrega dados SIPRA por município e calcula I1 = % famílias não tituladas.

    Retorna: cod_ibge, municipio, i1_familias_nao_tituladas (0–100%),
             familias_assentadas_total, familias_tituladas_total
    """
    uf = (uf or CFG["geo"]["uf"]).upper()

    # Garantir que temos cod_ibge
    if "cod_ibge" not in df_sipra.columns or df_sipra["cod_ibge"].isna().all():
        df_sipra = geo.join_por_nome(df_sipra, "municipio", uf=uf)

    agg = (
        df_sipra.groupby("cod_ibge", as_index=False)
        .agg(
            familias_assentadas_total=("familias_assentadas", "sum"),
            familias_tituladas_total=("familias_tituladas", "sum"),
            municipio=("municipio", "first"),
        )
    )
    agg["i1_pct_nao_tituladas"] = (
        (agg["familias_assentadas_total"] - agg["familias_tituladas_total"])
        / agg["familias_assentadas_total"].replace(0, float("nan"))
        * 100
    )
    return agg


def calcular_indicador2_sigef(
    gdf_sigef: gpd.GeoDataFrame,
    df_area_rural: pd.DataFrame,
    uf: str | None = None,
) -> pd.DataFrame:
    """
    Calcula I2 = % área rural não certificada por município.

    I2 = (área_rural_total - área_certificada_sigef) / área_rural_total * 100

    Retorna: cod_ibge, municipio, area_rural_ha, area_certificada_ha, i2_pct_nao_certificada
    """
    uf = (uf or CFG["geo"]["uf"]).upper()

    # Agregar área certificada SIGEF por município
    if "cod_ibge" not in gdf_sigef.columns or gdf_sigef["cod_ibge"].isna().all():
        if "municipio" in gdf_sigef.columns:
            gdf_sigef = geo.join_por_nome(gdf_sigef, "municipio", uf=uf)

    if "cod_ibge" in gdf_sigef.columns:
        sigef_agg = (
            gdf_sigef.groupby("cod_ibge", as_index=False)
            .agg(area_certificada_ha=("area_ha", "sum"))
        )
    else:
        # Spatial join com malha IBGE
        malha = geo.malha_municipios(uf)
        gdf_sigef = gpd.sjoin(gdf_sigef.to_crs("EPSG:4326"), malha[["cod_ibge", "geometry"]], how="left")
        sigef_agg = (
            gdf_sigef.groupby("cod_ibge", as_index=False)
            .agg(area_certificada_ha=("area_ha", "sum"))
        )

    df = df_area_rural.merge(sigef_agg, on="cod_ibge", how="left")
    df["area_certificada_ha"] = df["area_certificada_ha"].fillna(0)
    df["i2_pct_nao_certificada"] = (
        (df["area_rural_ha"] - df["area_certificada_ha"])
        / df["area_rural_ha"].replace(0, float("nan"))
        * 100
    ).clip(0, 100)
    return df


def calcular_indicador3_datajud(
    df_datajud: pd.DataFrame,
    df_pop_rural: pd.DataFrame,
    uf: str | None = None,
) -> pd.DataFrame:
    """
    Calcula I3 = processos de conflito de posse por 10 mil habitantes rurais.

    Retorna: cod_ibge, municipio, n_processos, populacao_rural, i3_por_10k
    """
    uf = (uf or CFG["geo"]["uf"]).upper()

    if df_datajud.empty:
        log.warning("DataJud: sem processos — I3 será zero para todos os municípios")
        df = df_pop_rural.copy()
        df["n_processos"] = 0
        df["i3_por_10k"] = 0.0
        return df

    col_ibge = "cod_ibge_municipio"
    if col_ibge not in df_datajud.columns:
        if "municipio" in df_datajud.columns:
            df_datajud = geo.join_por_nome(df_datajud, "municipio", uf=uf)
            col_ibge = "cod_ibge"
        else:
            log.error("DataJud: sem coluna de município")
            df = df_pop_rural.copy()
            df["n_processos"] = 0
            df["i3_por_10k"] = 0.0
            return df

    proc_agg = (
        df_datajud.groupby(col_ibge, as_index=False)
        .size()
        .rename(columns={"size": "n_processos", col_ibge: "cod_ibge"})
    )
    df = df_pop_rural.merge(proc_agg, on="cod_ibge", how="left")
    df["n_processos"] = df["n_processos"].fillna(0)
    df["i3_por_10k"] = (
        df["n_processos"]
        / df["populacao_rural"].replace(0, float("nan"))
        * 10_000
    ).fillna(0)
    return df


def calcular_escore(
    df_i1: pd.DataFrame,
    df_i2: pd.DataFrame,
    df_i3: pd.DataFrame,
    pesos: dict | None = None,
    uf: str | None = None,
) -> pd.DataFrame:
    """
    Combina os três indicadores em um escore final por município.

    Retorna GeoDataFrame com: cod_ibge, municipio, i1, i2, i3,
        i1_norm, i2_norm, i3_norm, escore, geometry
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    if pesos is None:
        pesos = {
            "sipra": CFG["pesos"]["sipra"],
            "sigef": CFG["pesos"]["sigef"],
            "datajud": CFG["pesos"]["datajud"],
        }

    # Base: todos os municípios da UF
    base = geo.municipios_ibge(uf)[["cod_ibge", "nome"]].rename(columns={"nome": "municipio"})

    df = base.merge(
        df_i1[["cod_ibge", "i1_pct_nao_tituladas", "familias_assentadas_total", "familias_tituladas_total"]],
        on="cod_ibge", how="left",
    )
    df = df.merge(
        df_i2[["cod_ibge", "area_rural_ha", "area_certificada_ha", "i2_pct_nao_certificada"]],
        on="cod_ibge", how="left",
    )
    df = df.merge(
        df_i3[["cod_ibge", "n_processos", "populacao_rural", "i3_por_10k"]],
        on="cod_ibge", how="left",
    )

    # Municípios sem assentamentos têm I1=0 (não há famílias não tituladas)
    df["i1_pct_nao_tituladas"] = df["i1_pct_nao_tituladas"].fillna(0)
    df["i2_pct_nao_certificada"] = df["i2_pct_nao_certificada"].fillna(
        df["i2_pct_nao_certificada"].median()
    )
    df["i3_por_10k"] = df["i3_por_10k"].fillna(0)

    # Normalização min-max
    df["i1_norm"] = _minmax(df["i1_pct_nao_tituladas"])
    df["i2_norm"] = _minmax(df["i2_pct_nao_certificada"])
    df["i3_norm"] = _minmax(df["i3_por_10k"])

    w1 = pesos["sipra"]
    w2 = pesos["sigef"]
    w3 = pesos["datajud"]
    df["escore"] = w1 * df["i1_norm"] + w2 * df["i2_norm"] + w3 * df["i3_norm"]
    df["ranking"] = df["escore"].fillna(0).rank(ascending=False, method="min").astype(int)

    # Salvar interim
    df.to_parquet(INTERIM_DIR / f"escore_{uf}.parquet", index=False)

    # Join com geometria
    malha = geo.malha_municipios(uf)
    gdf = malha[["cod_ibge", "geometry"]].merge(df, on="cod_ibge", how="right")

    return gdf.sort_values("ranking")
