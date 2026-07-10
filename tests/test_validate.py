"""
Testes para src/validate/quality.py e src/validate/sensitivity.py

Roda com: pytest tests/test_validate.py -v
"""
import pandas as pd
import pytest
import geopandas as gpd
from shapely.geometry import Point
from unittest.mock import patch

from src.validate.quality import checar
from src.validate.sensitivity import analisar, CENARIOS
from src.transform.score import _minmax


# ── Fixtures compartilhadas ────────────────────────────────────────────────────

def _gdf_completo() -> gpd.GeoDataFrame:
    """GeoDataFrame com 3 municípios fictícios e todos os campos necessários."""
    return gpd.GeoDataFrame({
        "cod_ibge": ["2600001", "2600002", "2600003"],
        "municipio": ["ALFA", "BETA", "GAMMA"],
        "ranking": [1, 2, 3],
        "escore": [80.0, 50.0, 20.0],
        "i1_pct_nao_tituladas": [90.0, 50.0, 10.0],
        "i2_pct_nao_certificada": [70.0, 40.0, 20.0],
        "i3_por_10k": [5.0, 2.0, 0.5],
        "i1_norm": [100.0, 50.0, 0.0],
        "i2_norm": [100.0, 40.0, 0.0],
        "i3_norm": [100.0, 33.0, 0.0],
        "familias_assentadas_total": [200, 100, 50],
        "familias_tituladas_total": [20, 50, 45],
        "area_rural_ha": [10000.0, 5000.0, 2000.0],
        "area_certificada_ha": [3000.0, 3000.0, 1600.0],
        "n_processos": [50, 10, 1],
        "populacao_rural": [10000, 5000, 2000],
        "geometry": [
            Point(0, 0).buffer(0.1),
            Point(1, 0).buffer(0.1),
            Point(2, 0).buffer(0.1),
        ],
    }, crs="EPSG:4326")


def _gdf_com_faltantes() -> gpd.GeoDataFrame:
    """GeoDataFrame com dados ausentes em alguns campos."""
    gdf = _gdf_completo().copy()
    gdf.loc[1, "area_rural_ha"] = None
    gdf.loc[2, "populacao_rural"] = 0
    return gdf


# ── quality.checar ─────────────────────────────────────────────────────────────

class TestQualidadeChecar:
    def test_cobertura_cem_porcento_sem_alertas_de_falta(self, monkeypatch, tmp_path):
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2600001", "2600002", "2600003"],
            "nome": ["Alfa", "Beta", "Gamma"],
            "nome_norm": ["ALFA", "BETA", "GAMMA"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(
            __import__("src.validate.quality", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )

        result = checar(_gdf_completo(), uf="PE")
        assert result["cobertura_pct"] == pytest.approx(100.0)
        assert result["total_municipios_uf"] == 3
        assert result["municipios_com_escore"] == 3

    def test_detecta_municipio_sem_area_rural(self, monkeypatch, tmp_path):
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2600001", "2600002", "2600003"],
            "nome": ["Alfa", "Beta", "Gamma"],
            "nome_norm": ["ALFA", "BETA", "GAMMA"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(
            __import__("src.validate.quality", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )

        result = checar(_gdf_com_faltantes(), uf="PE")
        assert result["muns_sem_area_rural_ibge"] >= 1
        alertas_texto = " ".join(result["alertas"])
        assert "área rural" in alertas_texto.lower() or "I2" in alertas_texto

    def test_detecta_municipio_sem_populacao_rural(self, monkeypatch, tmp_path):
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2600001", "2600002", "2600003"],
            "nome": ["Alfa", "Beta", "Gamma"],
            "nome_norm": ["ALFA", "BETA", "GAMMA"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(
            __import__("src.validate.quality", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )

        result = checar(_gdf_com_faltantes(), uf="PE")
        assert result["muns_sem_populacao_rural"] >= 1

    def test_gera_csv_relatorio(self, monkeypatch, tmp_path):
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2600001", "2600002", "2600003"],
            "nome": ["Alfa", "Beta", "Gamma"],
            "nome_norm": ["ALFA", "BETA", "GAMMA"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(
            __import__("src.validate.quality", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )

        checar(_gdf_completo(), uf="PE")
        csvs = list(tmp_path.glob("relatorio_qualidade_*.csv"))
        assert len(csvs) == 1
        df_csv = pd.read_csv(csvs[0])
        assert "municipio" in df_csv.columns
        assert "escore" in df_csv.columns

    def test_i1_fora_de_faixa_gera_alerta(self, monkeypatch, tmp_path):
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2600001"],
            "nome": ["Alfa"],
            "nome_norm": ["ALFA"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(
            __import__("src.validate.quality", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        gdf = _gdf_completo().head(1).copy()
        gdf["i1_pct_nao_tituladas"] = -5.0  # valor inválido

        result = checar(gdf, uf="PE")
        alertas = " ".join(result["alertas"])
        assert "I1" in alertas or "fora" in alertas.lower()


# ── sensitivity.analisar ───────────────────────────────────────────────────────

class TestSensitividadeAnalisar:
    def test_retorna_todos_cenarios(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        df = analisar(_gdf_completo(), uf="PE")
        for nome in CENARIOS:
            assert nome in df["cenario"].values

    def test_kendall_tau_entre_menos_um_e_um(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        df = analisar(_gdf_completo(), uf="PE")
        assert (df["kendall_tau"] >= -1).all()
        assert (df["kendall_tau"] <= 1).all()

    def test_cenario_padrao_tau_igual_a_um(self, tmp_path, monkeypatch):
        """O cenário 'padrao' deve ter tau=1 pois usa os mesmos pesos do escore base."""
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        df = analisar(_gdf_completo(), uf="PE")
        padrao = df[df["cenario"] == "padrao"].iloc[0]
        assert padrao["kendall_tau"] == pytest.approx(1.0, abs=0.01)

    def test_gera_csvs_de_saida(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        analisar(_gdf_completo(), uf="PE")
        assert (tmp_path / "sensibilidade_PE.csv").exists()
        assert (tmp_path / "sensibilidade_detalhe_PE.csv").exists()

    def test_n_municipios_top10_mudam_nao_negativo(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        df = analisar(_gdf_completo(), uf="PE")
        assert (df["n_municipios_top10_mudam"] >= 0).all()

    def test_colunas_obrigatorias_no_resultado(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            __import__("src.validate.sensitivity", fromlist=["PROCESSED_DIR"]),
            "PROCESSED_DIR", tmp_path,
        )
        df = analisar(_gdf_completo(), uf="PE")
        for col in ["cenario", "kendall_tau", "kendall_pvalue",
                    "n_municipios_top10_mudam", "maior_subida", "maior_queda"]:
            assert col in df.columns, f"Coluna ausente: {col}"

    def test_pesos_somam_um_em_todos_cenarios(self):
        for nome, pesos in CENARIOS.items():
            total = sum(pesos.values())
            assert total == pytest.approx(1.0, abs=1e-9), (
                f"Cenário '{nome}': pesos somam {total}, esperado 1.0"
            )


# ── Propriedades de invariante do escore normalizado ──────────────────────────

class TestInvariantesEscore:
    def test_municipio_com_todos_indicadores_maximos_tem_escore_cem(self):
        s = pd.Series([0.0, 100.0])
        r = _minmax(s)
        assert r.iloc[1] == pytest.approx(100.0)

    def test_municipio_com_todos_indicadores_minimos_tem_escore_zero(self):
        s = pd.Series([0.0, 100.0])
        r = _minmax(s)
        assert r.iloc[0] == pytest.approx(0.0)

    def test_escore_monotono_com_indicadores(self):
        """Municípios com indicadores piores devem ter escore maior."""
        s = pd.Series([10.0, 50.0, 90.0])
        r = _minmax(s)
        assert r.iloc[0] < r.iloc[1] < r.iloc[2]
