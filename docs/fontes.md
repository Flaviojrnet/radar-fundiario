# Fontes de dados — Radar Fundiário

Documento gerado na fase de pesquisa do projeto (2026-07).
Registra o estado atual de cada fonte, o método de acesso confirmado e as limitações encontradas.

---

## 1. SIPRA — Sistema de Informações de Projetos de Reforma Agrária (INCRA)

**Catálogo oficial:** https://dados.gov.br/dados/conjuntos-dados/sistema-de-informacoes-de-projetos-de-reforma-agraria---sipra

### Método de acesso confirmado

A fonte disponibiliza arquivos CSV e XLS diretamente no portal de dados abertos. O módulo `src/ingest/sipra.py` consulta a API pública do catálogo (`dados.gov.br/dados/api/publico/conjuntos-dados/<slug>`) para obter a lista de recursos e seus links de download, sem necessidade de autenticação.

Acesso alternativo via Painel de Assentamentos: https://painel.incra.gov.br/ — interface web com download em XLS/ODS por superintendência regional.

### Schema confirmado

| Campo | Descrição |
|---|---|
| `UF` | Sigla do estado |
| `MUNICIPIO` | Nome do município (não padronizado) |
| `NOME_PA` | Nome do Projeto de Assentamento |
| `COD_SIPRA` | Código único do assentamento |
| `FAMILIAS_ASSENTADAS` | Total de famílias no assentamento |
| `FAMILIAS_TITULADAS` | Famílias que já receberam título de domínio |
| `FASE` | Fase do projeto (Criação, Instalação, Consolidação etc.) |

> **Nota:** os nomes exatos das colunas variam entre versões do arquivo (maiúsculas/minúsculas, com ou sem acento). O módulo `_resolve_col` resolve automaticamente as variantes conhecidas.

### Uso no projeto

Indicador I1: percentual de famílias **não tituladas** por município.

```
I1 = (familias_assentadas - familias_tituladas) / familias_assentadas × 100
```

Municípios sem nenhum assentamento recebem I1 = 0 (ausência de irregularidade, não de dado).

### Limitações

- O campo `FAMILIAS_TITULADAS` não está presente em todas as versões históricas do arquivo. Quando ausente, I1 é calculado a partir de campos alternativos de situação (`FASE == "Consolidação"` como proxy). Isso é registrado no relatório de qualidade.
- A granularidade é por assentamento, não por família. Situações mistas dentro de um mesmo PA (parte das famílias tituladas, parte não) são tratadas por agregação na etapa de transformação.
- Dados de titulação tendem a ter defasagem de até 12 meses em relação à situação real no campo.

---

## 2. SIGEF / Acervo Fundiário (INCRA)

**Catálogo oficial:** https://dados.gov.br/dados/conjuntos-dados/sistema-de-gestao-fundiaria---sigef

**Download geoespacial:** https://acervofundiario.incra.gov.br/i3geo/datadownload.htm

**Alternativa (WFS público):** https://sigef.incra.gov.br/geo/wfs/

### Método de acesso confirmado

O download bulk de shapefiles por camada em `acervofundiario.incra.gov.br/geodownload/geodados.php` **não requer autenticação** para a camada `SIGEF_BRASIL` (confirmado em julho de 2026). O acesso ao portal interativo (Acervo Fundiário) exige login Gov.br nível prata ou ouro desde outubro de 2023, mas isso não afeta os downloads programáticos.

O WFS público do SIGEF funciona como fallback sem autenticação:
```
GET https://sigef.incra.gov.br/geo/wfs/?service=WFS&version=1.0.0
    &request=GetFeature&typeName=sigef:parcela_poligono
    &outputFormat=SHAPE-ZIP&CQL_FILTER=uf='PE'
```

Os arquivos de shapefile são atualizados quinzenalmente no sistema SIRGAS2000.

### Schema confirmado

| Campo | Descrição |
|---|---|
| `parcela_id` | Identificador único da parcela certificada |
| `area_ha` | Área da parcela em hectares |
| `municipio` | Nome do município (texto) |
| `uf` | Sigla do estado |
| `data_certificacao` | Data de certificação pelo INCRA |
| `situacao` | Status da certificação |
| `geometry` | Polígono da parcela (SIRGAS 2000) |

### Uso no projeto

A área certificada SIGEF é agregada por município e confrontada com a área rural total (IBGE Censo Agropecuário 2017, SIDRA tabela 6616). O resultado é o Indicador I2:

```
I2 = (area_rural_total - area_certificada_sigef) / area_rural_total × 100
```

Alta porcentagem de área não certificada indica "malha vazia" — imóveis rurais sem georreferenciamento oficial, situação que favorece conflitos de sobreposição.

### Limitações

- A camada SIGEF cobre apenas parcelas **certificadas**. Imóveis registrados no SNCR mas não certificados não constam — a "malha vazia" é uma estimativa por baixo da irregularidade real.
- A área rural total do Censo Agropecuário 2017 é a referência mais recente disponível via API SIDRA. Para UFs com dinâmica fundiária intensa, essa base pode subestimar a área rural atual.
- O download via geodownload pode ser lento para estados grandes (AM, PA, MT): o arquivo pode ter vários GB. O pipeline faz cache em `data/raw/` para evitar re-downloads.

---

## 3. DataJud — Base Nacional de Dados do Poder Judiciário (CNJ)

**Documentação oficial:** https://datajud-wiki.cnj.jus.br/api-publica/

**Portal:** https://www.cnj.jus.br/sistemas/datajud/

### Método de acesso confirmado

A API é pública e requer apenas a chave pública fornecida pelo próprio CNJ na wiki. A chave atual (julho de 2026) deve ser consultada diretamente em https://datajud-wiki.cnj.jus.br/api-publica/acesso/ — ela pode ser rotacionada pelo CNJ a qualquer momento.

**Autenticação:**
```http
POST https://api-publica.datajud.cnj.jus.br/api_publica_tjpe/_search
Authorization: APIKey <chave_publica_da_wiki>
Content-Type: application/json
```

O endpoint segue o padrão `api_publica_{tribunal_lower}`. Para TJPE: `api_publica_tjpe`.

**Formato da query (ElasticSearch DSL):**
```json
{
  "size": 10000,
  "query": {
    "bool": {
      "should": [
        { "term": { "classe.codigo": 97 } },
        { "nested": { "path": "assuntos", "query": { "term": { "assuntos.codigo": 7769 } } } }
      ],
      "minimum_should_match": 1
    }
  },
  "sort": [{ "dataAjuizamento": "asc" }, { "_id": "asc" }]
}
```

A paginação usa `search_after` com os valores do campo `sort` do último hit.

### Códigos TPU utilizados

**Classes processuais (campo `classe.codigo`):**

| Código | Nome |
|---|---|
| 97 | Reintegração / Manutenção de Posse |
| 1116 | Interdito Proibitório |
| 319 | Ação Discriminatória |

**Assuntos processuais (campo `assuntos.codigo`, aninhado):**

| Código | Nome |
|---|---|
| 7769 | Posse Agrária |
| 6226 | Conflito Fundiário Coletivo |
| 6220 | Reintegração de Posse |
| 6219 | Manutenção de Posse |

> Os códigos são da Tabela Processual Unificada (TPU) CNJ — versão vigente em 2024/2025. Para conferir ou atualizar: https://www.cnj.jus.br/sgt/consulta_publica_classes.php

### Uso no projeto

Processos cujas classes ou assuntos correspondam a qualquer dos códigos acima são contados por município (via `orgaoJulgador.codigoMunicipioIBGE`). O resultado alimenta o Indicador I3:

```
I3 = (n_processos_municipio / populacao_rural_municipio) × 10.000
```

A população rural vem do Censo Demográfico 2022 (IBGE SIDRA tabela 9514).

### Limitações

- A API retorna dados do TJPE, mas processos de conflito fundiário também tramitam na Justiça Federal (TRF5) e na Justiça do Trabalho. O escopo atual é apenas a Justiça Estadual de PE, conforme o contexto do NUREF/TJPE.
- O campo `orgaoJulgador.codigoMunicipioIBGE` corresponde à comarca, não necessariamente ao município onde ocorre o conflito. Em PE, comarcas com jurisdição sobre múltiplos municípios concentrarão processos no município sede.
- A chave pública do DataJud pode ser rotacionada. Se a ingestão falhar com HTTP 401, consulte a wiki e atualize `DATAJUD_API_KEY` no `.env`.

---

## 4. IBGE — Censo Demográfico 2022 e Censo Agropecuário 2017

Usado para contextualização e normalização dos indicadores. Acesso via API SIDRA sem autenticação:

- **População rural por município (2022):** `https://apisidra.ibge.gov.br/values/t/9514/n6/.../v/93/p/2022/c2/3`
- **Área rural total por município (2017):** `https://apisidra.ibge.gov.br/values/t/6616/n6/.../v/9813/p/2017`
- **Malha de municípios (GeoJSON):** `https://servicodados.ibge.gov.br/api/v3/malhas/estados/{uf}?formato=application/json&resolucao=5&intrarregiao=municipio`
- **Lista de municípios:** `https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios`

Todas as chamadas IBGE são cacheadas em `data/raw/` após o primeiro download.
