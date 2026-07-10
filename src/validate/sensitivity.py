"""
Análise de sensibilidade dos pesos do escore.

Recalcula o ranking para combinações alternativas de pesos e reporta:
- quanto a ordenação muda (Kendall's tau vs pesos padrão)
- quais municípios sobem/descem mais de posição
- tabela resumo para cada cenário de peso
"""
import itertools
import logging
from pathlib import Path

import pandas as pd
from scipy.stats import kendalltau

from src.config import CFG
from src.transform.score import _minmax

log = logging.getLogger(__name__)

PROCESSED_DIR = Path(CFG["dados"]["processed_dir"])


# Cenários de pesos alternativos para análise de sensibilidade
CENARIOS = {
    "padrao":       {"sipra": 0.40, "sigef": 0.35, "datajud": 0.25},
    "so_sipra":     {"sipra": 0.80, "sigef": 0.10, "datajud": 0.10},
    "so_sigef":     {"sipra": 0.10, "sigef": 0.80, "datajud": 0.10},
    "so_datajud":   {"sipra": 0.10, "sigef": 0.10, "datajud": 0.80},
    "igualitario":  {"sipra": 1/3, "sigef": 1/3, "datajud": 1/3},
    "sem_datajud":  {"sipra": 0.50, "sigef": 0.50, "datajud": 0.00},
    "sem_sipra":    {"sipra": 0.00, "sigef": 0.60, "datajud": 0.40},
}


def analisar(gdf, uf: str | None = None) -> pd.DataFrame:
    """
    Recalcula o escore para cada cenário de pesos e retorna tabela de sensibilidade.

    Retorna DataFrame com colunas:
        cenario, kendall_tau, kendall_pvalue, n_municipios_top10_mudam,
        maior_subida, maior_queda
    """
    uf = (uf or CFG["geo"]["uf"]).upper()

    i1 = gdf["i1_pct_nao_tituladas"].fillna(0)
    i2 = gdf["i2_pct_nao_certificada"].fillna(0)
    i3 = gdf["i3_por_10k"].fillna(0)

    i1_norm = _minmax(i1)
    i2_norm = _minmax(i2)
    i3_norm = _minmax(i3)

    ranking_padrao = gdf["ranking"].values
    resultados = []
    detalhe_rows = []

    for nome, pesos in CENARIOS.items():
        escore_alt = pesos["sipra"] * i1_norm + pesos["sigef"] * i2_norm + pesos["datajud"] * i3_norm
        ranking_alt = (-escore_alt).rank(method="min").astype(int)

        tau, pval = kendalltau(ranking_padrao, ranking_alt.values)

        diff = ranking_padrao - ranking_alt.values
        gdf_temp = gdf[["cod_ibge", "municipio", "ranking"]].copy()
        gdf_temp["ranking_alt"] = ranking_alt.values
        gdf_temp["diff"] = diff

        top10_padrao = set(gdf_temp.nsmallest(10, "ranking")["cod_ibge"])
        top10_alt = set(gdf_temp.nsmallest(10, "ranking_alt")["cod_ibge"])
        n_muda_top10 = len(top10_padrao.symmetric_difference(top10_alt))

        maior_subida = gdf_temp.loc[gdf_temp["diff"].idxmax(), "municipio"]
        maior_queda = gdf_temp.loc[gdf_temp["diff"].idxmin(), "municipio"]

        resultados.append({
            "cenario": nome,
            "w_sipra": pesos["sipra"],
            "w_sigef": pesos["sigef"],
            "w_datajud": pesos["datajud"],
            "kendall_tau": round(tau, 4),
            "kendall_pvalue": round(pval, 6),
            "n_municipios_top10_mudam": n_muda_top10,
            "maior_subida": maior_subida,
            "maior_queda": maior_queda,
        })

        # Detalhes por município para o cenário
        for _, row in gdf_temp.iterrows():
            detalhe_rows.append({
                "cenario": nome,
                "cod_ibge": row["cod_ibge"],
                "municipio": row["municipio"],
                "ranking_padrao": row["ranking"],
                "ranking_alternativo": row["ranking_alt"],
                "variacao": row["ranking_alt"] - row["ranking"],
            })

    df_result = pd.DataFrame(resultados)
    df_detalhe = pd.DataFrame(detalhe_rows)

    # Salvar
    df_result.to_csv(PROCESSED_DIR / f"sensibilidade_{uf}.csv", index=False, encoding="utf-8")
    df_detalhe.to_csv(PROCESSED_DIR / f"sensibilidade_detalhe_{uf}.csv", index=False, encoding="utf-8")

    log.info("=== ANÁLISE DE SENSIBILIDADE (%s) ===", uf)
    log.info("\n%s", df_result[["cenario", "kendall_tau", "n_municipios_top10_mudam"]].to_string(index=False))

    return df_result
