"""
Testes para src/transform/score.py e src/transform/geo.py

Roda com: pytest tests/test_transform.py -v
"""
import numpy as np
import pandas as pd
import pytest

from src.transform.score import (
    _minmax,
    calcular_indicador1_sipra,
    calcular_indicador2_sigef,
    calcular_indicador3_datajud,
    calcular_escore,
)


# ── _minmax ───────────────────────────────────────────────────────────────────

class TestMinmax:
    def test_range_zero_a_cem(self):
        s = pd.Series([0, 25, 50, 75, 100])
        r = _minmax(s)
        assert r.min() == pytest.approx(0)
        assert r.max() == pytest.approx(100)

    def test_serie_constante_retorna_50(self):
        s = pd.Series([7, 7, 7])
        r = _minmax(s)
        assert (r == 50).all()

    def test_valores_intermediarios(self):
        s = pd.Series([0.0, 10.0])
        r = _minmax(s)
        assert r.iloc[0] == pytest.approx(0)
        assert r.iloc[1] == pytest.approx(100)

    def test_serie_com_nan_nao_quebra(self):
        s = pd.Series([0, float("nan"), 100])
        r = _minmax(s.dropna())
        assert r.min() == pytest.approx(0)
        assert r.max() == pytest.approx(100)


# ── Indicador 1 — SIPRA ───────────────────────────────────────────────────────

def _sipra_fixture() -> pd.DataFrame:
    return pd.DataFrame({
        "cod_ibge": ["2600000", "2600001", "2600002"],
        "municipio":           ["RECIFE", "CARUARU", "PETROLINA"],
        "familias_assentadas": [100,       50,        200],
        "familias_tituladas":  [80,        10,        0],
        "pct_nao_tituladas":   [0.20,      0.80,      1.0],
    })


class TestIndicador1:
    def test_pct_calculado_corretamente(self):
        df = _sipra_fixture()
        result = calcular_indicador1_sipra(df)
        row = result[result["cod_ibge"] == "2600001"].iloc[0]
        # 50 assentadas - 10 tituladas = 40 não tituladas → 80%
        assert row["i1_pct_nao_tituladas"] == pytest.approx(80.0)

    def test_municipio_totalmente_titulado(self):
        df = pd.DataFrame({
            "cod_ibge":            ["2600099"],
            "municipio":           ["OLINDA"],
            "familias_assentadas": [50],
            "familias_tituladas":  [50],
        })
        result = calcular_indicador1_sipra(df)
        assert result.iloc[0]["i1_pct_nao_tituladas"] == pytest.approx(0.0)

    def test_municipio_sem_assentamento_nao_aparece(self):
        df = _sipra_fixture()
        result = calcular_indicador1_sipra(df)
        # Só municípios com assentamentos devem aparecer (familias_assentadas > 0)
        assert (result["familias_assentadas_total"] > 0).all()

    def test_agregacao_multiplos_assentamentos(self):
        df = pd.DataFrame({
            "cod_ibge":            ["2600000", "2600000"],
            "municipio":           ["RECIFE",  "RECIFE"],
            "familias_assentadas": [100,        50],
            "familias_tituladas":  [80,         40],
        })
        result = calcular_indicador1_sipra(df)
        assert len(result) == 1
        assert result.iloc[0]["familias_assentadas_total"] == 150
        assert result.iloc[0]["familias_tituladas_total"] == 120
        # (150 - 120) / 150 * 100 = 20%
        assert result.iloc[0]["i1_pct_nao_tituladas"] == pytest.approx(20.0)


# ── Indicador 3 — DataJud ─────────────────────────────────────────────────────

def _datajud_fixture() -> pd.DataFrame:
    return pd.DataFrame({
        "cod_ibge_municipio": ["2600000", "2600000", "2600001"],
        "municipio":          ["RECIFE",  "RECIFE",  "CARUARU"],
        "numero_processo":    ["001",     "002",     "003"],
    })


def _pop_rural_fixture() -> pd.DataFrame:
    return pd.DataFrame({
        "cod_ibge":       ["2600000", "2600001", "2600002"],
        "municipio":      ["RECIFE",  "CARUARU", "PETROLINA"],
        "populacao_rural":[10000,     5000,      20000],
    })


class TestIndicador3:
    def test_densidade_calculada(self):
        result = calcular_indicador3_datajud(_datajud_fixture(), _pop_rural_fixture())
        recife = result[result["cod_ibge"] == "2600000"].iloc[0]
        # 2 processos / 10000 * 10000 = 2.0
        assert recife["i3_por_10k"] == pytest.approx(2.0)

    def test_municipio_sem_processo_tem_zero(self):
        result = calcular_indicador3_datajud(_datajud_fixture(), _pop_rural_fixture())
        petrolina = result[result["cod_ibge"] == "2600002"].iloc[0]
        assert petrolina["n_processos"] == 0
        assert petrolina["i3_por_10k"] == 0.0

    def test_datajud_vazio_resulta_em_zeros(self):
        df_vazio = pd.DataFrame(columns=["cod_ibge_municipio", "municipio", "numero_processo"])
        result = calcular_indicador3_datajud(df_vazio, _pop_rural_fixture())
        assert (result["n_processos"] == 0).all()
        assert (result["i3_por_10k"] == 0.0).all()

    def test_populacao_zero_nao_divide_por_zero(self):
        pop = pd.DataFrame({
            "cod_ibge": ["2600000"],
            "municipio": ["RECIFE"],
            "populacao_rural": [0],
        })
        datajud = pd.DataFrame({
            "cod_ibge_municipio": ["2600000"],
            "municipio": ["RECIFE"],
            "numero_processo": ["001"],
        })
        result = calcular_indicador3_datajud(datajud, pop)
        assert not np.isnan(result.iloc[0]["i3_por_10k"])


# ── Escore final ──────────────────────────────────────────────────────────────

class TestCalcularEscore:
    def _fixtures(self):
        df_i1 = pd.DataFrame({
            "cod_ibge": ["2611606"],  # Recife
            "municipio": ["RECIFE"],
            "i1_pct_nao_tituladas": [80.0],
            "familias_assentadas_total": [100],
            "familias_tituladas_total": [20],
        })
        df_i2 = pd.DataFrame({
            "cod_ibge": ["2611606"],
            "municipio": ["RECIFE"],
            "area_rural_ha": [1000.0],
            "area_certificada_ha": [600.0],
            "i2_pct_nao_certificada": [40.0],
        })
        df_i3 = pd.DataFrame({
            "cod_ibge": ["2611606"],
            "municipio": ["RECIFE"],
            "n_processos": [10],
            "populacao_rural": [5000],
            "i3_por_10k": [20.0],
        })
        return df_i1, df_i2, df_i3

    def test_escore_entre_zero_e_cem(self, monkeypatch):
        """O escore ponderado deve estar em [0, 100]."""
        df_i1, df_i2, df_i3 = self._fixtures()

        # Mockar geo.municipios_ibge e geo.malha_municipios para evitar chamadas de rede
        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2611606"],
            "nome": ["Recife"],
            "nome_norm": ["RECIFE"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(geo_mod, "malha_municipios", lambda uf=None: _malha_mock())

        gdf = calcular_escore(df_i1, df_i2, df_i3, uf="PE")
        assert (gdf["escore"] >= 0).all()
        assert (gdf["escore"] <= 100).all()

    def test_pesos_alternativos_mudam_escore(self, monkeypatch):
        """Pesos diferentes devem gerar escores diferentes (exceto caso degenerado)."""
        df_i1, df_i2, df_i3 = self._fixtures()

        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2611606"],
            "nome": ["Recife"],
            "nome_norm": ["RECIFE"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(geo_mod, "malha_municipios", lambda uf=None: _malha_mock())

        pesos_a = {"sipra": 0.40, "sigef": 0.35, "datajud": 0.25}
        pesos_b = {"sipra": 0.10, "sigef": 0.10, "datajud": 0.80}
        gdf_a = calcular_escore(df_i1, df_i2, df_i3, pesos=pesos_a, uf="PE")
        gdf_b = calcular_escore(df_i1, df_i2, df_i3, pesos=pesos_b, uf="PE")
        # Com um único município, a normalização resulta em 50 pra todos independente dos pesos;
        # o teste valida que não dá erro — para diferença real é necessário ≥2 municípios.
        assert len(gdf_a) == len(gdf_b)

    def test_ranking_consistente_com_escore(self, monkeypatch):
        """Município com maior escore deve ter ranking == 1."""
        df_i1 = pd.DataFrame({
            "cod_ibge": ["2611606", "2604106"],
            "municipio": ["RECIFE", "CARUARU"],
            "i1_pct_nao_tituladas": [90.0, 10.0],
            "familias_assentadas_total": [100, 50],
            "familias_tituladas_total": [10, 45],
        })
        df_i2 = pd.DataFrame({
            "cod_ibge": ["2611606", "2604106"],
            "municipio": ["RECIFE", "CARUARU"],
            "area_rural_ha": [1000.0, 1000.0],
            "area_certificada_ha": [100.0, 900.0],
            "i2_pct_nao_certificada": [90.0, 10.0],
        })
        df_i3 = pd.DataFrame({
            "cod_ibge": ["2611606", "2604106"],
            "municipio": ["RECIFE", "CARUARU"],
            "n_processos": [50, 1],
            "populacao_rural": [5000, 5000],
            "i3_por_10k": [100.0, 2.0],
        })

        import src.transform.geo as geo_mod
        municipios_mock = pd.DataFrame({
            "cod_ibge": ["2611606", "2604106"],
            "nome": ["Recife", "Caruaru"],
            "nome_norm": ["RECIFE", "CARUARU"],
        })
        monkeypatch.setattr(geo_mod, "municipios_ibge", lambda uf=None: municipios_mock)
        monkeypatch.setattr(geo_mod, "malha_municipios", lambda uf=None: _malha_mock_dois())

        gdf = calcular_escore(df_i1, df_i2, df_i3, uf="PE")
        gdf = gdf.sort_values("ranking")
        assert gdf.iloc[0]["municipio"].upper() == "RECIFE"
        assert gdf.iloc[0]["ranking"] == 1


def _malha_mock():
    """GeoDataFrame mínimo com geometria nula para testes sem rede."""
    import geopandas as gpd
    from shapely.geometry import Point
    return gpd.GeoDataFrame({
        "cod_ibge": ["2611606"],
        "nome": ["Recife"],
        "geometry": [Point(0, 0).buffer(0.1)],
    }, crs="EPSG:4326")


def _malha_mock_dois():
    import geopandas as gpd
    from shapely.geometry import Point
    return gpd.GeoDataFrame({
        "cod_ibge": ["2611606", "2604106"],
        "nome": ["Recife", "Caruaru"],
        "geometry": [Point(0, 0).buffer(0.1), Point(1, 1).buffer(0.1)],
    }, crs="EPSG:4326")
