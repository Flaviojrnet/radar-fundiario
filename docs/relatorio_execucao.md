# Relatório de execução — Radar Fundiário-PE

Documento elaborado ao final da implementação conforme solicitado no passo 10 do plano de execução. Registra o que funcionou conforme esperado, o que precisou de adaptação e as limitações de dados encontradas.

Data de execução: 10 de julho de 2026.

---

## O que funcionou conforme esperado

### SIPRA
- Download direto via URL pública do gov.br (`@@download/file`) sem autenticação, conforme documentado.
- Arquivo CSV com 10.059 linhas, cobrindo todos os estados. Filtro por prefixo de código SIPRA (ex: `PE0005000`) funcionou de forma confiável para isolar Pernambuco.
- 369 projetos de assentamento identificados em PE.

### SIGEF / WFS i3geo
- O WFS público do i3geo (`acervofundiario.incra.gov.br/i3geo/ogc.php`) respondeu sem autenticação, devolvendo GML em padrão OGC WFS 1.0.
- O campo `codigo_municipio` presente nas features já vem com o código IBGE de 7 dígitos — nenhum spatial join foi necessário.
- geopandas + pyogrio leu o GML diretamente sem precisar de fiona/GDAL manual.
- 24.061 parcelas certificadas baixadas para PE (1.807.207 ha).

### DataJud
- API pública respondeu com a chave documentada na wiki do CNJ.
- Paginação com `search_after` + `dataAjuizamento`/`dataHoraUltimaAtualizacao` funcionou corretamente para coletas parciais.
- 15.876 processos únicos coletados para o TJPE.

### Pipeline e escore
- Arquitetura com cache por etapa em `data/raw/*.parquet` funcionou perfeitamente: após a primeira execução (35 min), reexecuções levam menos de 5 segundos.
- Normalização min-max, ponderação e ranking calculados corretamente para os 185 municípios de PE com 100% de cobertura.
- Análise de sensibilidade com tau de Kendall gerou resultados interpretáveis e distintos entre cenários.

### Testes automatizados
- 48 testes passaram sem necessidade de ajuste após o pipeline real revelar o formato dos dados.

---

## O que precisou de adaptação

### 1. SIPRA — ausência de campo `familias_tituladas`

**Premissa do prompt:** o CSV SIPRA conteria campo direto de famílias tituladas.

**Realidade encontrada:** o arquivo `assentamentosgeral.csv` publicado pelo INCRA não possui essa coluna. Contém apenas o número de famílias assentadas (capacidade) e a fase do projeto.

**Adaptação:** uso da fase SIPRA como proxy de titulação:
- Fase 07 → 100% titulado
- Fase 05-06 → 50-80% titulado
- Fases 01-04 → 0% titulado

Impacto: o indicador I1 é uma estimativa, não uma contagem direta. Documentado em `docs/fontes.md` e `docs/metodologia.md`.

### 2. SIGEF — geodownload retornou HTML em vez de shapefile

**Premissa:** `acervofundiario.incra.gov.br/geodownload/geodados.php` devolveria ZIP com shapefile.

**Realidade:** retornou uma página HTML (provavelmente redirecionamento de autenticação).

**Adaptação:** substituído pelo WFS público do i3geo com tema `certificada_sigef_particular_{uf}` e `certificada_sigef_publico_{uf}`. Resultado equivalente com geometrias e campo `codigo_municipio` diretamente acessíveis.

### 3. DataJud — nested query e códigos TPU

**Premissa:** o campo `assuntos` seria nested no Elasticsearch, e os códigos TPU informados no prompt seriam os vigentes.

**Realidades encontradas:**
1. O campo `assuntos` *não* é nested — usar `{"nested": ...}` causa HTTP 400. A query correta usa `{"term": {"assuntos.codigo": X}}`.
2. O código 97 no TJPE corresponde a "Dissolução e Liquidação de Sociedade", não a "Reintegração de Posse". O código correto para Reintegração/Manutenção de Posse é **1707**.
3. Ordenação por `_id` é proibida (fielddata desabilitado). Tiebreaker correto: `dataHoraUltimaAtualizacao`.
4. Queries com 9 cláusulas `should` simultâneas causam HTTP 504 (gateway timeout). Solução: queries separadas por filtro, com deduplicação pelo `numeroProcesso`.

**Adaptação:** refatoração completa de `_build_query` e `_fetch_all`; códigos TPU pesquisados e confirmados via API exploratória.

### 4. IBGE SIDRA — URLs e filtros

**Premissa:** tabela SIDRA 6616 (Censo Agropecuário 2017) forneceria área rural por município via URL parametrizada.

**Realidade:** a tabela 6616 retornou "Tabela inválida". A tabela 9514 (Censo Demográfico 2022) retornou dados válidos mas sem o filtro de situação de domicílio rural (`c2/3` incompatível).

**Adaptação:**
- Denominador de I2 (área rural): substituído pela área territorial dos municípios calculada a partir da malha IBGE GeoJSON.
- Denominador de I3 (população rural): substituído pela população total do Censo 2022, filtrando corretamente pelas dimensões `D4C=6794 & D5C=113635 & D6C=100362` da tabela 9514.

Impacto: I2 está ligeiramente inflado para municípios com alta urbanização; I3 subestima municípios essencialmente rurais. Ambas as limitações estão documentadas.

### 5. Malha IBGE — parâmetro de URL inválido

**Premissa:** URL com `qualidade=1` retornaria a malha.

**Realidade:** retornou HTTP 400. O parâmetro correto não inclui `qualidade`.

**Adaptação:** remoção do parâmetro. GeoJSON/TopoJSON retornado não declara CRS explicitamente — necessário `set_crs("EPSG:4674")` (SIRGAS 2000) antes da reprojeção.

---

## Limitações de dados encontradas

| Fonte | Limitação | Impacto no escore |
|---|---|---|
| SIPRA | Sem campo de titulação direta; proxy via fase | I1 é estimativa; subestima ou superestima em PAs com situações mistas |
| SIGEF | Denominador de I2 é área total, não área rural | I2 inflado para municípios urbanos (Recife, Olinda, Caruaru) |
| DataJud | Classe 1707 retornou max ~10.000 processos por timeout; dataset truncado | I3 pode estar subestimado para municípios com muitos processos de Reintegração de Posse |
| DataJud | Código do município = comarca, não local do conflito | I3 concentrado nos sedes de comarca, subestima municípios não-sede |
| DataJud | Apenas TJPE; Justiça Federal (TRF5) excluída | I3 não captura conflitos em terras da União |
| IBGE | População total usada no lugar de população rural | I3 subestima municípios rurais de baixa população total |

### Municípios mais afetados pelas limitações

- **Recife, Olinda, Caruaru**: I2 inflado por alta urbanização (área territorial grande, área rural pequena).
- **Municípios com PA fase 05-06**: I1 usa estimativa de 50-80% titulado, que pode diferir significativamente da realidade local.
- **Municípios sede de comarca com jurisdição ampla** (ex: Garanhuns, Caruaru, Petrolina): I3 possivelmente inclui processos de municípios vizinhos.

---

## Resultado final

```
=== RADAR FUNDIÁRIO — UF=PE TRIBUNAL=TJPE ===
[1/5] Ingestão SIPRA         369 assentamentos carregados
[1/5] Ingestão SIGEF         24.061 parcelas | 185 municípios com área rural
[1/5] Ingestão DataJud       15.876 processos | 185 municípios com população
[2/5] Calculando indicadores
[2/5] Calculando escore final 185 municípios
[3/5] Validação de qualidade  cobertura: 100,0% | Sem alertas de qualidade
[4/5] Análise de sensibilidade Kendall τ padrão=1,00 | τ igualitário=0,955
[5/5] Exportando dados finais
      CSV:    data/processed/radar_fundiario_PE.csv     (31 KB)
      GeoJSON: data/processed/radar_fundiario_PE.geojson (1,7 MB)
=== PIPELINE CONCLUÍDO ===
```

**Top 5 municípios prioritários:** Camaragibe (78,4) · Maraial (75,7) · Altinho (75,2) · Cabrobó (75,0) · Panelas (74,9).

**Tempo de execução:** ~38 minutos na primeira execução (dominado pelo DataJud); < 5 segundos com cache.

O painel Streamlit (`make dashboard`) abre em `http://localhost:8501` e exibe os dados reais de Pernambuco.
