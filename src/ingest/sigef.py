"""
Ingestão SIGEF / Acervo Fundiário — parcelas certificadas e área rural.

Fonte principal (verificada em 2026-07):
  WFS público i3geo/INCRA — não requer autenticação.
  Endpoint: https://acervofundiario.incra.gov.br/i3geo/ogc.php
  Temas disponíveis:
    certificada_sigef_particular_{uf_lower}  (imóveis privados)
    certificada_sigef_publico_{uf_lower}     (terras públicas/quilombolas)
  Formato de saída: GML 2.x (default WFS 1.0.0)
  Leitura: geopandas + pyogrio (sem fiona/GDAL manual necessário)

Campo-chave: codigo_municipio (7 dígitos IBGE, confirmado em PE).
Área é calculada a partir da geometria (reprojeção UTM SIRGAS 2000).

Área rural total por município vem de IBGE SIDRA.
"""
import io
import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from src.config import CFG

log = logging.getLogger(__name__)

RAW_DIR = Path(CFG["dados"]["raw_dir"])
RAW_DIR.mkdir(parents=True, exist_ok=True)

_WFS_BASE = "https://acervofundiario.incra.gov.br/i3geo/ogc.php"

# Projeção UTM para cálculo de área em hectares (zona 25S cobre PE)
_UTM_EPSG = {
    "PE": 31984, "AL": 31984, "PB": 31985, "RN": 31984, "CE": 31984,
    "PI": 31984, "MA": 31983, "PA": 31980, "AM": 31978, "BA": 31984,
    "SE": 31984, "MG": 31983, "SP": 31983, "RJ": 31983, "ES": 31984,
    "GO": 31983, "MT": 31981, "MS": 31982, "RS": 31982, "SC": 31982,
    "PR": 31982, "AC": 31977, "RO": 31979, "TO": 31982, "DF": 31983,
    "AP": 31980, "RR": 31977,
}


def _wfs_url(tema: str) -> str:
    return (
        f"{_WFS_BASE}?tema={tema}"
        "&service=WFS&version=1.0.0&request=GetFeature"
    )


def ingest(uf: str | None = None) -> gpd.GeoDataFrame:
    """
    Baixa as parcelas certificadas SIGEF para a UF e retorna GeoDataFrame com:
        codigo_municipio (7 dígitos IBGE), area_certificada_ha (soma)
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache_file = RAW_DIR / f"sigef_{uf}.parquet"

    if cache_file.exists():
        log.info("SIGEF: usando cache %s", cache_file)
        return gpd.read_parquet(cache_file)

    gdf = _fetch_all_parcelas(uf)
    gdf.to_parquet(cache_file, index=False)
    log.info("SIGEF: %d parcelas salvas em %s", len(gdf), cache_file)
    return gdf


def _fetch_all_parcelas(uf: str) -> gpd.GeoDataFrame:
    uf_lower = uf.lower()
    epsg_utm = _UTM_EPSG.get(uf, 31984)
    gdfs = []

    for tipo in ("particular", "publico"):
        tema = f"certificada_sigef_{tipo}_{uf_lower}"
        url = _wfs_url(tema)
        log.info("SIGEF WFS %s: %s", tipo, url)
        try:
            gdf = gpd.read_file(url, engine="pyogrio")
            if gdf.empty:
                log.warning("SIGEF WFS %s: sem features", tipo)
                continue
            # Calcular área em hectares a partir da geometria
            gdf["area_ha"] = gdf.to_crs(f"EPSG:{epsg_utm}").geometry.area / 10_000
            gdfs.append(gdf)
            log.info("SIGEF WFS %s: %d parcelas (%s ha)", tipo, len(gdf),
                     f"{gdf['area_ha'].sum():,.1f}")
        except Exception as exc:
            log.warning("SIGEF WFS %s falhou: %s", tipo, exc)

    if not gdfs:
        raise RuntimeError(
            f"SIGEF: não foi possível obter dados para UF={uf}. "
            "Verifique se o WFS i3geo está disponível e se a UF é válida."
        )

    gdf_all = pd.concat(gdfs, ignore_index=True)
    gdf_all = gpd.GeoDataFrame(gdf_all, crs="EPSG:4326")

    # Padronizar codigo_municipio para 7 dígitos
    if "codigo_municipio" in gdf_all.columns:
        gdf_all["cod_ibge"] = gdf_all["codigo_municipio"].astype(str).str.zfill(7)
    else:
        log.warning("SIGEF: campo codigo_municipio ausente — área não será agregada por município")
        gdf_all["cod_ibge"] = ""

    cols = [c for c in ["cod_ibge", "area_ha", "status", "nome_area", "geometry"]
            if c in gdf_all.columns]
    return gdf_all[cols].copy()


def ingest_area_rural_ibge(uf: str | None = None) -> pd.DataFrame:
    """
    Baixa a área rural total por município via IBGE SIDRA (Censo Agropecuário 2017).

    Tabela 6616 — Área dos estabelecimentos (ha), nível município.
    Retorna DataFrame: cod_ibge (7 dígitos), municipio, area_rural_ha
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    cache_file = RAW_DIR / f"area_rural_{uf}.parquet"

    if cache_file.exists():
        log.info("IBGE área rural: usando cache %s", cache_file)
        return pd.read_parquet(cache_file)

    _uf_codes = {
        "AC": 12, "AL": 27, "AM": 13, "AP": 16, "BA": 29, "CE": 23,
        "DF": 53, "ES": 32, "GO": 52, "MA": 21, "MG": 31, "MS": 50,
        "MT": 51, "PA": 15, "PB": 25, "PE": 26, "PI": 22, "PR": 41,
        "RJ": 33, "RN": 24, "RO": 11, "RR": 14, "RS": 43, "SC": 42,
        "SE": 28, "SP": 35, "TO": 17,
    }
    uf_code = _uf_codes.get(uf)
    if uf_code is None:
        raise ValueError(f"UF desconhecida: {uf}")

    # Área rural via API de malha municipal IBGE (área total do município como proxy).
    # O Censo Agropecuário 2017 está disponível no SIDRA, mas as tabelas com área
    # por município no nível N6 retornaram erros nas consultas de 2026-07.
    # Usar área total territorial é a melhor alternativa pública disponível;
    # a limitação é documentada em docs/fontes.md.
    log.info("IBGE: baixando área dos municípios de %s via API de malhas", uf)
    df = _area_via_malha_ibge(uf)
    df.to_parquet(cache_file, index=False)
    return df


def _area_via_malha_ibge(uf: str) -> pd.DataFrame:
    """
    Calcula área dos municípios em hectares a partir da malha IBGE (GeoJSON).
    Usada como proxy de área rural total quando o Censo Agropecuário não está acessível.
    """
    from src.transform.geo import malha_municipios
    try:
        malha = malha_municipios(uf)
        malha_proj = malha.to_crs("EPSG:31984")
        malha_proj["area_rural_ha"] = malha_proj.geometry.area / 10_000
        col_nome = "nome" if "nome" in malha_proj.columns else (
            "NM_MUN" if "NM_MUN" in malha_proj.columns else "cod_ibge"
        )
        df = malha_proj[["cod_ibge", col_nome, "area_rural_ha"]].copy()
        df = df.rename(columns={col_nome: "municipio"})
        log.info(
            "IBGE malha: área territorial de %d municípios calculada (proxy para área rural)",
            len(df)
        )
        return df
    except Exception as exc:
        log.warning("Malha IBGE falhou (%s) — sem denominador para I2", exc)
        return _area_territorial_ibge(uf)


def _area_territorial_ibge(uf: str) -> pd.DataFrame:
    url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    municipios = r.json()
    rows = [{"cod_ibge": str(m["id"]).zfill(7), "municipio": m["nome"], "area_rural_ha": None}
            for m in municipios]
    df = pd.DataFrame(rows)
    log.warning("SIGEF: área territorial também indisponível — I2 ficará sem denominador")
    return df
