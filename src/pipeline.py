"""
Pipeline principal do Radar Fundiário.

Executa sequencialmente:
  1. Ingestão (SIPRA, SIGEF, DataJud + populacao rural IBGE)
  2. Cálculo dos indicadores e escore
  3. Validação de qualidade
  4. Análise de sensibilidade
  5. Exportação dos dados finais (CSV + GeoJSON)

Uso:
    python -m src.pipeline           # usa UF e tribunal do config.yaml
    python -m src.pipeline --uf RJ   # sobrescreve UF

Para reexecutar uma etapa isolada, apague o cache correspondente em data/raw/.
"""
import argparse
import logging
import sys
from pathlib import Path

import pandas as pd
import geopandas as gpd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("pipeline")


def run(uf: str | None = None, tribunal: str | None = None, skip_sensitivity: bool = False):
    from src.config import CFG, load
    import yaml, os
    from pathlib import Path as P

    if uf:
        CFG["geo"]["uf"] = uf.upper()
    if tribunal:
        CFG["geo"]["tribunal"] = tribunal.upper()

    uf = CFG["geo"]["uf"]
    tribunal = CFG["geo"]["tribunal"]
    processed_dir = Path(CFG["dados"]["processed_dir"])
    processed_dir.mkdir(parents=True, exist_ok=True)

    log.info("=== RADAR FUNDIÁRIO — UF=%s TRIBUNAL=%s ===", uf, tribunal)

    # ── Etapa 1: Ingestão ─────────────────────────────────────────────────
    log.info("[1/5] Ingestão SIPRA")
    from src.ingest import sipra as sipra_mod
    df_sipra = sipra_mod.ingest(uf=uf)
    log.info("  SIPRA: %d assentamentos carregados", len(df_sipra))

    log.info("[1/5] Ingestão SIGEF")
    from src.ingest import sigef as sigef_mod
    gdf_sigef = sigef_mod.ingest(uf=uf)
    df_area_rural = sigef_mod.ingest_area_rural_ibge(uf=uf)
    log.info("  SIGEF: %d parcelas | %d municípios com área rural", len(gdf_sigef), len(df_area_rural))

    log.info("[1/5] Ingestão DataJud")
    from src.ingest import datajud as datajud_mod
    df_datajud = datajud_mod.ingest(tribunal=tribunal)
    df_pop_rural = datajud_mod.ingest_populacao_rural(uf=uf)
    log.info("  DataJud: %d processos | %d municípios com pop rural", len(df_datajud), len(df_pop_rural))

    # ── Etapa 2: Indicadores e Escore ─────────────────────────────────────
    log.info("[2/5] Calculando indicadores")
    from src.transform import score as score_mod

    df_i1 = score_mod.calcular_indicador1_sipra(df_sipra, uf=uf)
    df_i2 = score_mod.calcular_indicador2_sigef(gdf_sigef, df_area_rural, uf=uf)
    df_i3 = score_mod.calcular_indicador3_datajud(df_datajud, df_pop_rural, uf=uf)

    log.info("[2/5] Calculando escore final")
    gdf_escore = score_mod.calcular_escore(df_i1, df_i2, df_i3, uf=uf)
    log.info("  Escore calculado para %d municípios", len(gdf_escore))

    # ── Etapa 3: Validação ────────────────────────────────────────────────
    log.info("[3/5] Validação de qualidade")
    from src.validate import quality
    relatorio = quality.checar(gdf_escore, uf=uf)

    # ── Etapa 4: Sensibilidade ────────────────────────────────────────────
    if not skip_sensitivity:
        log.info("[4/5] Análise de sensibilidade")
        from src.validate import sensitivity
        df_sens = sensitivity.analisar(gdf_escore, uf=uf)
    else:
        log.info("[4/5] Análise de sensibilidade ignorada (--skip-sensitivity)")

    # ── Etapa 5: Exportação ───────────────────────────────────────────────
    log.info("[5/5] Exportando dados finais")

    cols_export = [
        "cod_ibge", "municipio", "ranking", "escore",
        "i1_pct_nao_tituladas", "i2_pct_nao_certificada", "i3_por_10k",
        "i1_norm", "i2_norm", "i3_norm",
        "familias_assentadas_total", "familias_tituladas_total",
        "area_rural_ha", "area_certificada_ha",
        "n_processos", "populacao_rural",
    ]

    csv_path = processed_dir / f"radar_fundiario_{uf}.csv"
    geojson_path = processed_dir / f"radar_fundiario_{uf}.geojson"

    df_out = pd.DataFrame(
        {c: gdf_escore[c] for c in cols_export if c in gdf_escore.columns}
    )
    df_out.to_csv(csv_path, index=False, encoding="utf-8")
    log.info("  CSV: %s", csv_path)

    if "geometry" in gdf_escore.columns and not gdf_escore["geometry"].isna().all():
        gdf_escore[[c for c in cols_export if c in gdf_escore.columns] + ["geometry"]].to_file(
            geojson_path, driver="GeoJSON"
        )
        log.info("  GeoJSON: %s", geojson_path)
    else:
        log.warning("  GeoJSON não gerado: geometrias indisponíveis")

    log.info("=== PIPELINE CONCLUÍDO ===")
    log.info("  Arquivo principal: %s", csv_path)
    if relatorio.get("alertas"):
        log.warning("  Alertas de qualidade: %s", relatorio["alertas"])

    return gdf_escore


def main():
    parser = argparse.ArgumentParser(description="Radar Fundiário — pipeline de dados")
    parser.add_argument("--uf", default=None, help="Unidade Federativa (ex: PE, RJ)")
    parser.add_argument("--tribunal", default=None, help="Sigla do tribunal (ex: TJPE)")
    parser.add_argument("--skip-sensitivity", action="store_true")
    args = parser.parse_args()
    run(uf=args.uf, tribunal=args.tribunal, skip_sensitivity=args.skip_sensitivity)


if __name__ == "__main__":
    main()
