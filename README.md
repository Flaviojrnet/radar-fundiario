# Radar Fundiário-PE

Painel de priorização territorial para regularização fundiária e prevenção de conflitos de terra em Pernambuco.

Desenvolvido para o **2º Concurso de Reúso de Dados Abertos da CGU** (Edital CGU nº 46/2026).

---

## O que é

O Radar Fundiário cruza três bases de dados abertos federais para calcular, para cada município de Pernambuco, um **Escore de Priorização Territorial** que combina:

| # | Indicador | Fonte |
|---|---|---|
| I1 | % de famílias não tituladas em assentamentos | SIPRA / INCRA |
| I2 | % de área rural sem certificação geoespacial | SIGEF / INCRA |
| I3 | Densidade de processos de conflito possessório por 10 mil hab. rurais | DataJud / CNJ |

O resultado é um ranking de municípios que orienta a alocação de recursos de regularização fundiária — seja de unidades como o NUREF/TJPE, da Ouvidoria Agrária Nacional ou de equipes do INCRA.

A metodologia é descrita em detalhes em [`docs/metodologia.md`](docs/metodologia.md).

---

## Demonstração rápida

```bash
python -m src.pipeline              # baixa dados e calcula o escore (~38 min 1ª vez)
streamlit run src/app/dashboard.py  # abre o painel em localhost:8501
```

O pipeline conclui em aproximadamente 38 minutos na primeira execução (dominado pelo DataJud). Execuções seguintes usam cache e levam menos de 1 minuto.

![Screenshot do painel](docs/screenshot_painel.png)

**Interação com o mapa:** clique em qualquer município do mapa coroplético para atualizar instantaneamente o painel lateral com os três indicadores, o escore e os dados fundiários daquele território. O município selecionado também pode ser escolhido via o filtro no menu lateral.

---

## Replicação para outro estado

> **Mudar de estado requer alterar apenas dois campos em `config.yaml`.**

```yaml
geo:
  uf: RJ        # sigla do estado
  tribunal: TJRJ  # sigla do tribunal estadual
```

Nenhuma linha de código precisa ser modificada. O guia completo está em [`docs/replicacao.md`](docs/replicacao.md).

---

## Instalação

### Pré-requisitos

- Python 3.11+
- Conexão com a internet (fontes são públicas, sem cadastro)

### Passos

```bash
# 1. Clonar
git clone https://github.com/Flaviojrnet/radar-fundiario.git
cd radar-fundiario

# 2. Instalar dependências
pip install -e ".[dev]"

# 3. Configurar a API key do DataJud
#    (chave pública disponível em datajud-wiki.cnj.jus.br/api-publica/acesso/)
cp .env.example .env
# edite .env e preencha DATAJUD_API_KEY

# 4. Executar o pipeline completo
python -m src.pipeline

# 5. Abrir o painel
streamlit run src/app/dashboard.py
```

---

## Estrutura do repositório

```
radar-fundiario/
├── README.md
├── config.yaml                  # UF, tribunal, pesos — único lugar para configurar
├── .env.example                 # modelo para variáveis de ambiente (API key DataJud)
├── pyproject.toml
├── src/
│   ├── config.py                # carrega config.yaml + .env em um ponto central
│   ├── pipeline.py              # orquestrador — roda tudo com um comando
│   ├── ingest/
│   │   ├── sipra.py             # ingestão SIPRA (INCRA)
│   │   ├── sigef.py             # ingestão SIGEF + área rural IBGE
│   │   └── datajud.py           # ingestão DataJud (CNJ) + pop rural IBGE
│   ├── transform/
│   │   ├── geo.py               # padronização por código IBGE, malha municipal
│   │   └── score.py             # cálculo dos indicadores e escore final
│   ├── validate/
│   │   ├── quality.py           # checagens de cobertura e valores fora de faixa
│   │   └── sensitivity.py       # análise de sensibilidade dos pesos
│   └── app/
│       └── dashboard.py         # painel Streamlit
├── data/
│   ├── raw/          (gitignored — baixado pelo pipeline)
│   ├── interim/      (gitignored — arquivos intermediários)
│   └── processed/    # CSV e GeoJSON finais — prontos para reúso
├── tests/
│   ├── test_ingest.py
│   ├── test_transform.py
│   └── test_validate.py
└── docs/
    ├── fontes.md                  # endpoints, schemas e limitações de cada fonte
    ├── metodologia.md             # fórmula do escore, pesos, análise de sensibilidade
    ├── replicacao.md              # guia passo a passo para rodar em outro estado
    ├── relatorio_execucao.md      # o que funcionou, adaptações e limitações encontradas
    ├── artigo_radar_fundiario_pe.md  # artigo de pesquisa completo
    └── screenshot_painel.png      # captura do painel interativo
```

---

## Pipeline em etapas

O pipeline pode ser executado de uma vez (`python -m src.pipeline`) ou etapa a etapa, apagando o cache da etapa desejada:

```
Ingestão          Transformação        Validação            Exportação
─────────         ─────────────        ─────────            ──────────
sipra.py   ──┐
sigef.py   ──┼──► score.py ──► quality.py ──────────────► radar_PE.csv
datajud.py ──┘         └──► sensitivity.py ──────────────► radar_PE.geojson
                                                      └──► sensibilidade_PE.csv
```

Cache por etapa em `data/raw/*.parquet`. Apague o arquivo correspondente para forçar re-execução de uma etapa específica sem repetir as demais.

---

## Dados de saída

Os arquivos em `data/processed/` são publicados sob licença aberta para reúso por terceiros:

| Arquivo | Descrição |
|---|---|
| `radar_fundiario_PE.csv` | Escore e indicadores por município — formato tabular |
| `radar_fundiario_PE.geojson` | Mesmo dado com geometrias municipais |
| `relatorio_qualidade_PE.csv` | Cobertura de dados e alertas por município |
| `sensibilidade_PE.csv` | Estabilidade do ranking sob 7 cenários de pesos |

---

## Testes

```bash
pytest tests/ -v
```

48 testes automatizados, sem chamadas de rede (todas as fontes externas são mockadas). Cobrem:

- Parsing e padronização dos dados SIPRA (variantes de schema, filtragem por UF)
- Construção e validação das queries ElasticSearch para o DataJud
- Cálculo dos indicadores I1, I2 e I3 com casos-limite documentados
- Escore final: intervalo, monotonicidade e consistência com ranking
- Checagens de qualidade: detecção de dados ausentes e valores inválidos
- Análise de sensibilidade: Kendall τ, cenário padrão com τ = 1, invariantes dos pesos

---

## Fontes de dados

Todas as fontes são de acesso público, sem cadastro necessário, exceto a API key do DataJud (fornecida pelo próprio CNJ na documentação).

| Fonte | URL | Acesso |
|---|---|---|
| SIPRA (INCRA) | dados.gov.br | Público — sem autenticação |
| SIGEF / Acervo Fundiário (INCRA) | acervofundiario.incra.gov.br | Público — sem autenticação para download bulk |
| DataJud (CNJ) | api-publica.datajud.cnj.jus.br | Chave pública da wiki — sem cadastro pessoal |
| IBGE Censo 2022 / Agro 2017 | apisidra.ibge.gov.br | Público — sem autenticação |
| Malha municipal IBGE | servicodados.ibge.gov.br | Público — sem autenticação |

Documentação detalhada de cada fonte, incluindo schemas, limitações e histórico de mudanças: [`docs/fontes.md`](docs/fontes.md).

---

## Painel interativo

O painel Streamlit (`make dashboard`) oferece:

- **Mapa coroplético interativo** de Pernambuco colorido pelo escore (amarelo → vermelho)
- **Clique no município** para atualizar o painel lateral com indicadores individuais, gráfico de barras, métricas de famílias, área e processos
- **Filtro por município** via selectbox no menu lateral (sincronizado com o mapa)
- **Tabela Top N** configurável com download em CSV
- Campos sem dado exibem `—` em vez de `0` (municípios sem assentamento, sem parcela SIGEF ou sem processos judiciais)

---

## Citação

Se utilizar este projeto em pesquisa ou relatório:

```
Radar Fundiário-PE: Priorização Territorial para Regularização Fundiária a partir de Dados Abertos Federais.
2º Concurso de Reúso de Dados Abertos da CGU, Edital nº 46/2026.
https://github.com/Flaviojrnet/radar-fundiario
```

---

## Contexto e motivação

O projeto nasce da experiência prática no **Núcleo de Regularização Fundiária (NUREF) do Tribunal de Justiça de Pernambuco**. A ausência de um painel integrado que cruzasse a visão fundiária (INCRA) com a visão judicial (CNJ) obrigava os técnicos a consultar múltiplos sistemas sem uma síntese de priorização.

O Radar Fundiário preenche essa lacuna com dados públicos já disponíveis, organizados em uma metodologia transparente e replicável.

---

## Licença

MIT — veja [LICENSE](LICENSE).

Os dados de saída em `data/processed/` são derivados de bases do governo federal e seguem as licenças originais das respectivas fontes (dados abertos — [Open Data Commons](https://opendatacommons.org/licenses/odbl/)).

---

## Créditos

Desenvolvido para o 2º Concurso de Reúso de Dados Abertos da CGU (Edital nº 46/2026).

Fontes oficiais: INCRA, CNJ, IBGE.
