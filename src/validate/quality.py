"""
Checagens de qualidade dos dados processados.

Verifica: municípios sem dado em alguma fonte, valores fora de faixa,
cobertura do pipeline, e emite relatório em texto/CSV.
"""
import logging
from pathlib import Path

import pandas as pd

from src.config import CFG
from src.transform import geo

log = logging.getLogger(__name__)

PROCESSED_DIR = Path(CFG["dados"]["processed_dir"])


def checar(gdf, uf: str | None = None) -> dict:
    """
    Executa checagens de qualidade no GeoDataFrame de escore.
    Retorna dict com resultados e salva relatório CSV em data/processed/.
    """
    uf = (uf or CFG["geo"]["uf"]).upper()
    total_muns = len(geo.municipios_ibge(uf))
    n_muns = len(gdf)

    resultados = {
        "total_municipios_uf": total_muns,
        "municipios_com_escore": n_muns,
        "cobertura_pct": round(n_muns / total_muns * 100, 1) if total_muns else 0,
    }

    alertas = []

    # Municípios sem I1 (sem assentamentos) — esperado, não é erro
    sem_i1 = gdf["familias_assentadas_total"].isna() | (gdf["familias_assentadas_total"] == 0)
    resultados["muns_sem_assentamento_sipra"] = int(sem_i1.sum())

    # Municípios sem I2 — falta de dado de área rural
    sem_i2 = gdf["area_rural_ha"].isna() | (gdf["area_rural_ha"] == 0)
    n_sem_i2 = int(sem_i2.sum())
    resultados["muns_sem_area_rural_ibge"] = n_sem_i2
    if n_sem_i2 > 0:
        alertas.append(f"ALERTA: {n_sem_i2} municípios sem área rural IBGE (I2 pode estar impreciso)")

    # Municípios sem I3 (sem processos)
    sem_i3 = gdf["n_processos"].isna() | (gdf["n_processos"] == 0)
    resultados["muns_sem_processo_datajud"] = int(sem_i3.sum())

    # Municípios sem população rural
    sem_pop = gdf["populacao_rural"].isna() | (gdf["populacao_rural"] == 0)
    n_sem_pop = int(sem_pop.sum())
    resultados["muns_sem_populacao_rural"] = n_sem_pop
    if n_sem_pop > 0:
        alertas.append(f"ALERTA: {n_sem_pop} municípios sem população rural (I3 comprometido)")

    # Valores fora de faixa
    fora_i1 = ((gdf["i1_pct_nao_tituladas"] < 0) | (gdf["i1_pct_nao_tituladas"] > 100)).sum()
    fora_i2 = ((gdf["i2_pct_nao_certificada"] < 0) | (gdf["i2_pct_nao_certificada"] > 100)).sum()
    if fora_i1:
        alertas.append(f"ERRO: {fora_i1} municípios com I1 fora de [0,100]")
    if fora_i2:
        alertas.append(f"ERRO: {fora_i2} municípios com I2 fora de [0,100]")

    resultados["alertas"] = alertas

    # Relatório detalhado
    cols_report = [
        "cod_ibge", "municipio", "ranking", "escore",
        "i1_pct_nao_tituladas", "i2_pct_nao_certificada", "i3_por_10k",
        "familias_assentadas_total", "area_rural_ha", "area_certificada_ha",
        "n_processos", "populacao_rural",
    ]
    cols_disponíveis = [c for c in cols_report if c in gdf.columns]
    df_report = gdf[cols_disponíveis].drop_duplicates("cod_ibge")
    report_path = PROCESSED_DIR / f"relatorio_qualidade_{uf}.csv"
    df_report.to_csv(report_path, index=False, encoding="utf-8")
    resultados["relatorio_csv"] = str(report_path)

    # Exibir resumo
    log.info("=== RELATÓRIO DE QUALIDADE (%s) ===", uf)
    for k, v in resultados.items():
        if k != "alertas":
            log.info("  %s: %s", k, v)
    for a in alertas:
        log.warning("  %s", a)
    if not alertas:
        log.info("  Sem alertas de qualidade.")

    return resultados
