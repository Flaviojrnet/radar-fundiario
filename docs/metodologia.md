# Metodologia — Escore de Priorização Territorial

## Objetivo

O **Escore de Priorização Territorial** do Radar Fundiário é um índice composto que classifica os municípios de um estado pela urgência de atuação em regularização fundiária e prevenção de conflitos de terra. Quanto maior o escore, maior a combinação de irregularidade fundiária não resolvida e litígio judicial ativo.

O índice foi concebido para apoiar a tomada de decisão de unidades como o Núcleo de Regularização Fundiária (NUREF) do Tribunal de Justiça de Pernambuco, priorizando alocação de recursos técnicos e identificação de territórios para ações preventivas.

---

## Indicadores

### Indicador 1 — Percentual de famílias não tituladas em assentamentos (SIPRA/INCRA)

**Fonte:** SIPRA — Sistema de Informações de Projetos de Reforma Agrária (INCRA)

**Unidade de análise:** município (agregação de todos os assentamentos no território)

**Fórmula:**

```
I1(m) = (Σ familias_assentadas(m) - Σ familias_tituladas(m))
        ──────────────────────────────────────────────────────  × 100
                      Σ familias_assentadas(m)
```

Onde `Σ` representa a soma sobre todos os projetos de assentamento no município `m`.

**Interpretação:** mede a proporção de famílias que já foram beneficiadas pela reforma agrária (assentadas), mas que ainda não receberam o título de domínio do lote. A ausência de titulação impede o acesso a crédito rural, herança e regularização registral, além de ser fonte frequente de litígios possessórios.

**Municípios sem assentamentos** recebem I1 = 0 (não há irregularidade desta natureza naquele território; a ausência de dado não é penalizada).

---

### Indicador 2 — Percentual de área rural não certificada (SIGEF/INCRA)

**Fontes:**
- Área certificada: SIGEF / Acervo Fundiário (INCRA) — parcelas georreferenciadas
- Área rural total: IBGE Censo Agropecuário 2017 (SIDRA tabela 6616)

**Fórmula:**

```
I2(m) = (area_rural_total(m) - area_certificada_sigef(m))
        ──────────────────────────────────────────────────  × 100
                      area_rural_total(m)
```

**Interpretação:** a certificação georreferenciada de imóveis rurais (obrigatória por lei desde 2023 para propriedades acima de determinado módulo fiscal) permite identificar sobreposições, grilagem e ocupações irregulares. A porção não certificada — a "malha vazia" — representa o universo de imóveis rurais onde o Estado não tem visibilidade geoespacial, concentrando os maiores riscos de conflito fundiário não detectado.

**Municípios com área certificada maior que a área rural registrada** (possível por imprecisão nas bases) têm I2 truncado em 0%.

---

### Indicador 3 — Densidade de processos de conflito possessório (DataJud/CNJ)

**Fontes:**
- Volume de processos: DataJud — API Pública CNJ (TJPE)
- Denominador populacional: IBGE Censo Demográfico 2022 — população rural por município

**Fórmula:**

```
                n_processos_fundiarios(m)
I3(m) = ─────────────────────────────────────── × 10.000
         populacao_rural(m)
```

**Classes e assuntos TPU considerados:** Reintegração/Manutenção de Posse (97), Interdito Proibitório (1116), Ação Discriminatória (319), Posse Agrária (7769), Conflito Fundiário Coletivo (6226), Reintegração de Posse (6220), Manutenção de Posse (6219).

**Interpretação:** mede a pressão judicial fundiária por habitante rural, isolando o efeito do tamanho da população. Municípios com alta densidade de litígios apresentam conflitos fundiários já manifestos no sistema judiciário — são, portanto, prioritários tanto para ação preventiva quanto para resolução extrajudicial.

A normalização por população **rural** (e não total) é intencional: conflitos agrários ocorrem predominantemente em zonas rurais; usar a população total penalizaria artificialmente municípios urbanos de grande porte.

---

## Normalização e combinação

### Normalização min-max

Cada indicador é normalizado individualmente para a escala [0, 100] usando min-max linear:

```
norm(Ii, m) = (Ii(m) - min(Ii)) / (max(Ii) - min(Ii)) × 100
```

Onde `min` e `max` são calculados sobre o conjunto de municípios da UF analisada.

**Caso degenerado:** se todos os municípios têm o mesmo valor em um indicador (variância zero), a normalização retorna 50 para todos — indicando que o indicador não discrimina territórios naquele contexto.

### Escore final ponderado

```
E(m) = w₁ × norm(I1, m) + w₂ × norm(I2, m) + w₃ × norm(I3, m)
```

**Pesos padrão:**

| Peso | Valor | Justificativa |
|---|---|---|
| w₁ (SIPRA) | 0,40 | Direito já reconhecido pelo Estado (assentamento criado), porém não efetivado (sem titulação) — situação de injustiça fundiária direta e urgente |
| w₂ (SIGEF) | 0,35 | Invisibilidade geoespacial como fator de risco estrutural — onde o Estado não enxerga, conflitos se desenvolvem sem prevenção |
| w₃ (DataJud) | 0,25 | Litígio já instaurado indica problema manifesto, mas o objetivo é prevenir antes de chegar ao judiciário; peso menor para não enviesar em favor de onde o sistema judicial já chegou |

**Os pesos são configuráveis** em `config.yaml` (campo `pesos`). A análise de sensibilidade em `src/validate/sensitivity.py` avalia sistematicamente como o ranking muda sob 7 cenários alternativos de pesos.

---

## Análise de sensibilidade

Para validar a robustez do escore, o módulo `src/validate/sensitivity.py` recalcula o ranking para os seguintes cenários:

| Cenário | w₁ (SIPRA) | w₂ (SIGEF) | w₃ (DataJud) |
|---|---|---|---|
| Padrão | 0,40 | 0,35 | 0,25 |
| Só SIPRA | 0,80 | 0,10 | 0,10 |
| Só SIGEF | 0,10 | 0,80 | 0,10 |
| Só DataJud | 0,10 | 0,10 | 0,80 |
| Igualitário | 0,33 | 0,33 | 0,33 |
| Sem DataJud | 0,50 | 0,50 | 0,00 |
| Sem SIPRA | 0,00 | 0,60 | 0,40 |

Para cada cenário, calcula-se o **tau de Kendall** entre o ranking padrão e o alternativo (mede correlação de ordenação; τ = 1 significa ranking idêntico) e o número de municípios no Top 10 que mudam de posição.

Os resultados são exportados em `data/processed/sensibilidade_PE.csv`.

---

## Limitações e ressalvas

1. **Escala de comarca vs. município no DataJud:** o campo `orgaoJulgador.codigoMunicipioIBGE` identifica a comarca onde o processo tramita, não necessariamente o município onde o conflito ocorre. Comarcas que abrangem múltiplos municípios concentram processos no município sede.

2. **Titulação SIPRA:** o campo de famílias tituladas pode estar desatualizado em até 12 meses. O dado é o melhor disponível via API, mas subestima o avanço recente da titulação.

3. **Área rural IBGE 2017:** o denominador de I2 usa o Censo Agropecuário 2017. Em UFs com desmatamento acelerado ou expansão do agronegócio, a área rural atual pode divergir significativamente.

4. **Ausência de dado ≠ ausência de problema:** municípios que não aparecem em nenhuma das três fontes recebem I1=I2=I3=0 e escore zero — o que pode refletir tanto ausência real de problema quanto ausência de dados. O relatório de qualidade (`data/processed/relatorio_qualidade_PE.csv`) identifica esses casos.

5. **Escopo judicial:** o projeto cobre apenas a Justiça Estadual (TJPE). Conflitos fundiários envolvendo terras da União tramitam na Justiça Federal (TRF5) e não são capturados pelo indicador I3 nesta versão.

---

## Painel interativo — decisões de UX

### Interação mapa → painel

O painel Streamlit (`src/app/dashboard.py`) implementa seleção de município por clique no mapa coroplético. A captura usa o mecanismo `returned_objects=["last_object_clicked_tooltip"]` do componente `streamlit-folium`, que devolve o tooltip do polígono clicado — preenchido com o nome do município. A seleção é armazenada em `st.session_state` e persiste entre re-renderizações.

Quando um município é selecionado, o painel lateral exibe:
- Banner identificando a origem da seleção (clique no mapa, filtro do sidebar ou padrão)
- Escore com destaque visual e ranking
- Gráfico de barras com os três indicadores normalizados (I1, I2, I3)
- Métricas de famílias assentadas/sem titulação, área total/certificada e processos judiciais

### Exibição de valores ausentes

Municípios sem assentamento (86 de 185), sem parcela SIGEF certificada (3) ou sem processo judicial registrado (54) não são penalizados com zero — o escore é construído sobre os dados disponíveis. No painel, esses campos exibem `—` (em vez de `0`) para comunicar explicitamente a ausência de dado, evitando leitura equivocada de "zero processos" como ausência de irregularidade.

A função `_fmt()` centraliza essa lógica: retorna `"—"` para valores nulos, NaN ou zero sem sentido semântico, e formata com separador de milhar para valores positivos.

## Referências metodológicas

- INCRA. *Manual de Obtenção de Terras e Perícia Judicial*. Brasília, 2023.
- CNJ. *Resolução nº 46/2007* — Tabelas Processuais Unificadas.
- IBGE. *Censo Agropecuário 2017*. Rio de Janeiro: IBGE, 2019.
- IBGE. *Censo Demográfico 2022*. Rio de Janeiro: IBGE, 2023.
- Presidência da República. *Lei nº 10.267/2001* — Georreferenciamento de imóveis rurais.
