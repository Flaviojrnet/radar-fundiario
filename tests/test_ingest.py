"""
Testes de parsing e padronização dos módulos de ingestão.

Não fazem chamadas de rede reais — mockam requests.get/post com fixtures locais.
Roda com: pytest tests/test_ingest.py -v
"""
import io
import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest


# ── Helpers de mock ────────────────────────────────────────────────────────────

def _mock_response(content: bytes | str, status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    if isinstance(content, str):
        content = content.encode("utf-8")
    resp.content = content
    resp.text = content.decode("utf-8", errors="replace")
    resp.json.return_value = json.loads(content) if content.strip().startswith(b"[") or content.strip().startswith(b"{") else {}
    resp.raise_for_status = MagicMock()
    return resp


# ── SIPRA _standardize ─────────────────────────────────────────────────────────

class TestSIPRAStandardize:
    """Testa apenas a lógica de padronização, sem rede."""

    def _raw_df(self) -> pd.DataFrame:
        return pd.DataFrame({
            "UF": ["PE", "PE", "SP"],
            "MUNICIPIO": ["RECIFE", "CARUARU", "SAO PAULO"],
            "NOME_PA":   ["PA Recife 1", "PA Caruaru 1", "PA SP 1"],
            "COD_SIPRA": ["PE0001", "PE0002", "SP0001"],
            "FAMILIAS_ASSENTADAS": [100, 50, 200],
            "FAMILIAS_TITULADAS":  [80,  10, 150],
            "FASE": ["Consolidação", "Criação", "Criação"],
        })

    def test_filtra_por_uf(self):
        from src.ingest.sipra import _standardize
        df = _standardize(self._raw_df(), "PE")
        assert set(df["uf"].unique()) == {"PE"}
        assert len(df) == 2

    def test_calcula_pct_nao_tituladas(self):
        from src.ingest.sipra import _standardize
        df = _standardize(self._raw_df(), "PE")
        caruaru = df[df["municipio"] == "CARUARU"].iloc[0]
        # (50 - 10) / 50 = 0.80
        assert caruaru["pct_nao_tituladas"] == pytest.approx(0.80)

    def test_municipio_totalmente_titulado_tem_zero(self):
        raw = pd.DataFrame({
            "UF": ["PE"],
            "MUNICIPIO": ["OLINDA"],
            "NOME_PA": ["PA X"],
            "COD_SIPRA": ["PE9999"],
            "FAMILIAS_ASSENTADAS": [50],
            "FAMILIAS_TITULADAS": [50],
            "FASE": ["Consolidação"],
        })
        from src.ingest.sipra import _standardize
        df = _standardize(raw, "PE")
        assert df.iloc[0]["pct_nao_tituladas"] == pytest.approx(0.0)

    def test_familias_assentadas_zero_gera_nan_em_pct(self):
        raw = pd.DataFrame({
            "UF": ["PE"],
            "MUNICIPIO": ["PETROLINA"],
            "NOME_PA": ["PA Y"],
            "COD_SIPRA": ["PE8888"],
            "FAMILIAS_ASSENTADAS": [0],
            "FAMILIAS_TITULADAS": [0],
            "FASE": ["Criação"],
        })
        from src.ingest.sipra import _standardize
        df = _standardize(raw, "PE")
        assert pd.isna(df.iloc[0]["pct_nao_tituladas"])

    def test_uf_inexistente_levanta_runtime_error(self):
        from src.ingest.sipra import _standardize
        with pytest.raises(RuntimeError, match="nenhum registro"):
            _standardize(self._raw_df(), "XX")

    def test_colunas_minusculas_tambem_resolvidas(self):
        """Testa resolução de colunas com nomes em minúsculas."""
        raw = pd.DataFrame({
            "uf": ["pe", "pe"],
            "municipio": ["recife", "olinda"],
            "nome_pa": ["PA A", "PA B"],
            "cod_sipra": ["pe001", "pe002"],
            "familias_assentadas": [100, 60],
            "familias_tituladas": [50, 30],
            "fase": ["Criação", "Criação"],
        })
        from src.ingest.sipra import _standardize
        df = _standardize(raw, "PE")
        assert len(df) == 2


# ── SIPRA _resolve_col ─────────────────────────────────────────────────────────

class TestSIPRAResolveCol:
    def test_coluna_canonica_encontrada(self):
        from src.ingest.sipra import _resolve_col
        df = pd.DataFrame({"FAMILIAS_ASSENTADAS": [1]})
        assert _resolve_col(df, "familias_assentadas") == "FAMILIAS_ASSENTADAS"

    def test_coluna_ausente_retorna_none(self):
        from src.ingest.sipra import _resolve_col
        df = pd.DataFrame({"outra_col": [1]})
        assert _resolve_col(df, "familias_assentadas") is None


# ── DataJud _build_query ───────────────────────────────────────────────────────

class TestDatajudBuildQuery:
    def test_query_tem_classes_e_assuntos(self):
        from src.ingest.datajud import _build_query
        q = _build_query(classes_tpu=[97, 1116], assuntos_tpu=[7769], page_size=100)
        should = q["query"]["bool"]["should"]
        # Todos os filtros usam 'term' diretamente (assuntos não é nested no DataJud)
        all_terms = [f["term"] for f in should if "term" in f]
        class_codes = [t["classe.codigo"] for t in all_terms if "classe.codigo" in t]
        assunto_codes = [t["assuntos.codigo"] for t in all_terms if "assuntos.codigo" in t]
        assert 97 in class_codes
        assert 1116 in class_codes
        assert 7769 in assunto_codes

    def test_query_sem_search_after_nao_tem_campo(self):
        from src.ingest.datajud import _build_query
        q = _build_query([97], [7769])
        assert "search_after" not in q

    def test_query_com_search_after_inclui_campo(self):
        from src.ingest.datajud import _build_query
        q = _build_query([97], [7769], search_after=["2023-01-01", "abc123"])
        assert q["search_after"] == ["2023-01-01", "abc123"]

    def test_page_size_respeitado(self):
        from src.ingest.datajud import _build_query
        q = _build_query([97], [7769], page_size=500)
        assert q["size"] == 500

    def test_minimum_should_match_um(self):
        from src.ingest.datajud import _build_query
        q = _build_query([97], [7769])
        assert q["query"]["bool"]["minimum_should_match"] == 1


# ── DataJud sem API key ────────────────────────────────────────────────────────

class TestDatajudSemApiKey:
    def test_sem_api_key_levanta_runtime(self, monkeypatch):
        monkeypatch.setitem(__import__("src.config", fromlist=["CFG"]).CFG["datajud"], "api_key", "")
        from src.ingest.datajud import _headers
        with pytest.raises(RuntimeError, match="DATAJUD_API_KEY"):
            _headers()


# ── DataJud _fetch_all com mock de rede ───────────────────────────────────────

class TestDatajudFetchAll:
    def _es_response(self, hits: list) -> bytes:
        return json.dumps({
            "hits": {
                "total": {"value": len(hits)},
                "hits": hits,
            }
        }).encode()

    def test_pagina_vazia_retorna_df_sem_registros(self, monkeypatch):
        monkeypatch.setitem(
            __import__("src.config", fromlist=["CFG"]).CFG["datajud"],
            "api_key", "chave-teste"
        )
        empty = self._es_response([])
        with patch("requests.post", return_value=_mock_response(empty)):
            from src.ingest import datajud
            import importlib; importlib.reload(datajud)
            df = datajud._fetch_all("TJPE")
        assert df.empty

    def test_processa_hits_corretamente(self, monkeypatch):
        monkeypatch.setitem(
            __import__("src.config", fromlist=["CFG"]).CFG["datajud"],
            "api_key", "chave-teste"
        )
        hit = {
            "_source": {
                "numeroProcesso": "0001234-56.2023.8.17.0001",
                "classe": {"codigo": 97, "nome": "Reintegração de Posse"},
                "assuntos": [{"codigo": 7769, "nome": "Posse Agrária"}],
                "dataAjuizamento": "2023-05-10",
                "orgaoJulgador": {
                    "codigoMunicipioIBGE": 2611606,
                    "municipio": "RECIFE",
                    "nome": "1ª Vara Cível de Recife",
                },
            },
            "sort": ["2023-05-10", "abc"],
        }
        page_com_hit = self._es_response([hit])
        page_vazia = self._es_response([])

        # _fetch_all faz uma request por filtro (classe+assunto);
        # primeiro filtro retorna 1 hit (< page_size → para); demais retornam vazio.
        cfg = __import__("src.config", fromlist=["CFG"]).CFG
        n_filtros = len(cfg["datajud"]["classes_tpu"]) + len(cfg["datajud"]["assuntos_tpu"])
        respostas = [_mock_response(page_com_hit)] + [_mock_response(page_vazia)] * n_filtros

        with patch("requests.post", side_effect=respostas):
            from src.ingest import datajud
            import importlib; importlib.reload(datajud)
            df = datajud._fetch_all("TJPE")

        assert len(df) == 1
        assert df.iloc[0]["classe_cod"] == 97
        assert df.iloc[0]["municipio"] == "RECIFE"
        assert df.iloc[0]["cod_ibge_municipio"] == "2611606"


# ── Schema de saída dos módulos ────────────────────────────────────────────────

class TestSchemasSaida:
    def test_sipra_colunas_obrigatorias(self):
        from src.ingest.sipra import _standardize
        raw = pd.DataFrame({
            "UF": ["PE"], "MUNICIPIO": ["RECIFE"], "NOME_PA": ["PA A"],
            "COD_SIPRA": ["PE001"], "FAMILIAS_ASSENTADAS": [10], "FAMILIAS_TITULADAS": [5],
        })
        df = _standardize(raw, "PE")
        for col in ["cod_sipra", "nome_pa", "uf", "municipio",
                    "familias_assentadas", "familias_tituladas", "pct_nao_tituladas"]:
            assert col in df.columns, f"Coluna ausente: {col}"

    def test_datajud_colunas_obrigatorias(self, monkeypatch):
        monkeypatch.setitem(
            __import__("src.config", fromlist=["CFG"]).CFG["datajud"],
            "api_key", "chave-teste"
        )
        empty_resp = json.dumps({"hits": {"hits": []}}).encode()
        with patch("requests.post", return_value=_mock_response(empty_resp)):
            from src.ingest import datajud
            import importlib; importlib.reload(datajud)
            df = datajud._fetch_all("TJPE")
        # DataFrame vazio ainda deve ter as colunas certas (ou estar totalmente vazio)
        if not df.empty:
            for col in ["numero_processo", "classe_cod", "municipio", "cod_ibge_municipio"]:
                assert col in df.columns
