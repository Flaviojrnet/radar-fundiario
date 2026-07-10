# Guia de Replicação — Como rodar o Radar Fundiário em outro estado

O Radar Fundiário foi projetado desde a concepção para ser replicável em qualquer Unidade da Federação sem redesenho de código. O recorte em Pernambuco reflete uma decisão de capacidade de processamento e contexto institucional (NUREF/TJPE), não uma limitação da metodologia.

Este guia descreve o que muda, o que não muda e o passo a passo completo para rodar o pipeline em outro estado.

---

## O que muda ao trocar de estado

### O que você precisa alterar (apenas dois campos)

Abra `config.yaml` e edite:

```yaml
geo:
  uf: RJ          # ← sigla do novo estado (ex: RJ, MG, PA, RS...)
  tribunal: TJRJ  # ← sigla do tribunal estadual (ex: TJRJ, TJMG, TJPA...)
```

É só isso. O pipeline usa esses dois parâmetros para filtrar todas as fontes de dados.

### O que o código faz automaticamente ao trocar de UF

| Etapa | Comportamento automático |
|---|---|
| SIPRA | Filtra o CSV nacional pela coluna `UF` |
| SIGEF | Baixa o shapefile filtrado por estado no geodownload |
| DataJud | Usa o endpoint `api_publica_{tribunal_lower}` |
| IBGE municípios | Baixa a lista de municípios da UF via API de localidades |
| IBGE malha | Baixa o GeoJSON da malha municipal do estado |
| IBGE pop rural | Filtra a tabela SIDRA pelo código numérico do estado |
| IBGE área rural | Filtra a tabela SIDRA pelo código numérico do estado |
| Arquivos de saída | Nomeados com a sigla da UF (ex: `radar_fundiario_RJ.csv`) |

### O que pode precisar de atenção manual

**1. Tribunal sem dados no DataJud**

Alguns tribunais menores têm cobertura incompleta no DataJud. Se o módulo retornar zero processos, verifique:
- Se a sigla do tribunal está correta (consulte https://datajud-wiki.cnj.jus.br/api-publica/endpoints para a lista completa)
- Se os códigos TPU em `config.yaml` cobrem as classes usadas pelo tribunal em questão
- Se a API key está atualizada (https://datajud-wiki.cnj.jus.br/api-publica/acesso/)

O pipeline não para em caso de zero processos DataJud — o indicador I3 assume valor zero para todos os municípios, e o relatório de qualidade registra o aviso.

**2. SIGEF — estados grandes**

Para estados com grande extensão territorial (AM, PA, MT, MG), o shapefile do SIGEF pode ter vários GB. O download inicial pode levar de 10 a 30 minutos. O arquivo fica cacheado em `data/raw/sigef_{UF}.zip` — execuções subsequentes não re-baixam.

Se o download via geodownload travar, o pipeline tenta automaticamente o WFS público:
```
https://sigef.incra.gov.br/geo/wfs/?...&CQL_FILTER=uf='{UF}'
```

**3. Comarcas e municípios (DataJud)**

Em estados com comarcas muito abrangentes (um juízo para vários municípios), o indicador I3 concentrará processos no município sede da comarca. Isso é uma limitação conhecida da fonte, registrada em `docs/metodologia.md`. Para mitigar, futuras versões podem usar a localização das partes processuais como proxy geográfico.

**4. Área rural IBGE 2017**

O Censo Agropecuário 2017 é a referência mais atualizada disponível via API. Para estados com dinâmica fundiária muito intensa (PA, MT, RO), a área rural pode ter variado significativamente. O relatório de qualidade sinalizará se muitos municípios ficarem sem esse dado.

---

## Passo a passo completo

### Pré-requisitos

- Python 3.11 ou superior
- Git
- Conexão com a internet (para download das fontes na primeira execução)

### 1. Clonar e instalar

```bash
git clone <url-do-repositorio>
cd radar-fundiario
pip install -e ".[dev]"
```

### 2. Configurar variáveis de ambiente

```bash
cp .env.example .env
```

Edite `.env` e preencha a chave da API DataJud. A chave pública vigente está sempre em:
https://datajud-wiki.cnj.jus.br/api-publica/acesso/

### 3. Trocar o estado

Edite `config.yaml`:

```yaml
geo:
  uf: RJ       # substitua pela sigla do seu estado
  tribunal: TJRJ  # substitua pela sigla do tribunal estadual
```

Para referência, as siglas dos tribunais estaduais seguem o padrão `TJ{UF}`:
TJAC, TJAL, TJAM, TJAP, TJBA, TJCE, TJDF, TJES, TJGO, TJMA, TJMG, TJMS, TJMT,
TJPA, TJPB, TJPE, TJPI, TJPR, TJRJ, TJRN, TJRO, TJRR, TJRS, TJSC, TJSE, TJSP, TJTO.

### 4. Executar o pipeline

```bash
python -m src.pipeline
```

O pipeline executa cinco etapas sequenciais e exibe o progresso no terminal:

```
[1/5] Ingestão SIPRA
[1/5] Ingestão SIGEF
[1/5] Ingestão DataJud
[2/5] Calculando indicadores
[3/5] Validação de qualidade
[4/5] Análise de sensibilidade
[5/5] Exportando dados finais
=== PIPELINE CONCLUÍDO ===
```

Na primeira execução, o pipeline baixa todos os dados (pode levar de 5 a 30 minutos dependendo do estado e da velocidade da conexão). Nas execuções seguintes, os dados brutos são lidos do cache em `data/raw/`.

### 5. Abrir o painel

```bash
streamlit run src/app/dashboard.py
# ou simplesmente:
make dashboard
```

O painel abrirá em `http://localhost:8501`. **Clique em qualquer município no mapa** para atualizar o painel lateral com os dados daquele território. O mesmo efeito pode ser obtido usando o selectbox "Selecionar município" no menu lateral.

O painel abrirá em http://localhost:8501 com o mapa coroplético do estado escolhido.

### 6. Reexecutar etapas isoladas

Cada etapa pode ser reexecutada de forma independente apagando o arquivo de cache correspondente:

| Etapa | Cache para apagar |
|---|---|
| SIPRA | `data/raw/sipra_{UF}.parquet` |
| SIGEF parcelas | `data/raw/sigef_{UF}.parquet` |
| SIGEF área rural | `data/raw/area_rural_{UF}.parquet` |
| DataJud processos | `data/raw/datajud_{TRIBUNAL}.parquet` |
| DataJud pop rural | `data/raw/pop_rural_{UF}.parquet` |
| Municípios IBGE | `data/raw/municipios_{UF}.parquet` |
| Malha IBGE | `data/raw/malha_{UF}.parquet` |
| Escore calculado | `data/interim/escore_{UF}.parquet` |

Para reexecutar tudo do zero:
```bash
rm -f data/raw/*.parquet data/raw/*.zip data/interim/*.parquet
python -m src.pipeline
```

---

## Rodando via linha de comando com parâmetros

É possível sobrescrever UF e tribunal sem editar o `config.yaml`:

```bash
# Rodar para o Rio de Janeiro
python -m src.pipeline --uf RJ --tribunal TJRJ

# Rodar para Minas Gerais pulando análise de sensibilidade
python -m src.pipeline --uf MG --tribunal TJMG --skip-sensitivity

# Rodar para o Pará
python -m src.pipeline --uf PA --tribunal TJPA
```

---

## Rodando os testes

```bash
pytest tests/ -v
```

Os testes não fazem chamadas de rede — usam mocks para todas as fontes externas. Devem passar em qualquer ambiente com as dependências instaladas.

---

## Arquivos gerados

Após a execução, os seguintes arquivos estarão em `data/processed/`:

| Arquivo | Descrição |
|---|---|
| `radar_fundiario_{UF}.csv` | Tabela completa com escore e indicadores por município |
| `radar_fundiario_{UF}.geojson` | Mesmo dado com geometrias municipais para visualização |
| `relatorio_qualidade_{UF}.csv` | Relatório de cobertura e alertas de qualidade |
| `sensibilidade_{UF}.csv` | Resumo da análise de sensibilidade por cenário |
| `sensibilidade_detalhe_{UF}.csv` | Variação de ranking por município e cenário |

---

## Perguntas frequentes

**P: O painel vai funcionar automaticamente para o novo estado?**
R: Sim. O painel lê o arquivo de configuração e carrega os dados da UF configurada em `config.yaml`.

**P: Preciso de acesso especial a alguma das fontes?**
R: Não. SIPRA, SIGEF e IBGE são completamente públicos e sem autenticação. O DataJud usa uma chave pública fornecida pelo próprio CNJ na documentação oficial — não é uma chave pessoal.

**P: O que acontece se uma das fontes estiver indisponível?**
R: O pipeline registra o erro no log, usa dados do cache se disponíveis, e continua as etapas seguintes. O indicador afetado receberá valor zero para todos os municípios. O relatório de qualidade documenta os dados ausentes.

**P: Posso ajustar os pesos dos indicadores?**
R: Sim. Edite os campos `pesos.sipra`, `pesos.sigef` e `pesos.datajud` em `config.yaml`. Os valores devem somar 1.0. A análise de sensibilidade (`data/processed/sensibilidade_{UF}.csv`) mostra o impacto de diferentes escolhas de pesos no ranking final.
