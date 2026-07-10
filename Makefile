.PHONY: install run ingest score dashboard test clean help

# Padrão: exibir ajuda
help:
	@echo "Radar Fundiário-PE — comandos disponíveis:"
	@echo ""
	@echo "  make install     Instala as dependências Python"
	@echo "  make run         Executa o pipeline completo + abre o painel"
	@echo "  make pipeline    Executa apenas o pipeline de dados"
	@echo "  make ingest      Executa apenas a ingestão (etapa 1)"
	@echo "  make score       Executa apenas o cálculo de escore (etapa 2)"
	@echo "  make dashboard   Abre o painel interativo (requer pipeline já rodado)"
	@echo "  make test        Roda os testes automatizados"
	@echo "  make clean       Remove caches de dados (mantém data/processed)"
	@echo "  make clean-all   Remove todos os dados gerados"
	@echo ""
	@echo "  Configuração: edite config.yaml para trocar UF e tribunal."

install:
	pip install -e ".[dev]"

pipeline:
	python3 -m src.pipeline

ingest:
	python3 -c "from src.ingest import sipra, sigef, datajud; uf='$${UF:-PE}'; sipra.ingest(uf); sigef.ingest(uf); sigef.ingest_area_rural_ibge(uf); datajud.ingest(); datajud.ingest_populacao_rural(uf)"

score:
	python3 -c "\
from src.ingest import sipra, sigef, datajud; \
from src.transform import score; \
uf='$${UF:-PE}'; \
df_i1 = score.calcular_indicador1_sipra(sipra.ingest(uf), uf=uf); \
df_i2 = score.calcular_indicador2_sigef(sigef.ingest(uf), sigef.ingest_area_rural_ibge(uf), uf=uf); \
df_i3 = score.calcular_indicador3_datajud(datajud.ingest(), datajud.ingest_populacao_rural(uf), uf=uf); \
gdf = score.calcular_escore(df_i1, df_i2, df_i3, uf=uf); \
gdf.to_csv(f'data/processed/radar_fundiario_{uf}.csv', index=False); \
print(f'Escore calculado para {len(gdf)} municípios')"

dashboard:
	python3 -m streamlit run src/app/dashboard.py

run: pipeline dashboard

test:
	python3 -m pytest tests/ -v

clean:
	rm -f data/raw/*.parquet data/raw/*.zip data/interim/*.parquet
	@echo "Cache limpo. Execute 'make pipeline' para reprocessar."

clean-all: clean
	rm -f data/processed/*.csv data/processed/*.geojson data/processed/*.parquet
	@echo "Todos os dados removidos."
