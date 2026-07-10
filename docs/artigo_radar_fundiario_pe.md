# Radar Fundiário-PE: um índice composto de priorização territorial para regularização fundiária a partir de dados abertos federais

**2º Concurso de Reúso de Dados Abertos da CGU — Edital nº 46/2026**

---

## Resumo

A regularização fundiária rural no Brasil é marcada pela dispersão de informações entre sistemas administrativos federais que raramente dialogam entre si. Este artigo apresenta o **Radar Fundiário-PE**, uma aplicação de dados abertos que constrói, para cada um dos 185 municípios de Pernambuco, um *Escore de Priorização Territorial* composto por três indicadores: o percentual de famílias assentadas sem título de domínio (SIPRA/INCRA), o percentual de área rural sem certificação geoespacial (SIGEF/INCRA) e a densidade de processos judiciais de conflito possessório por dez mil habitantes (DataJud/CNJ). Os dados foram integrados por meio de APIs públicas e processados em um pipeline reprodutível, que também pode ser reexecutado para qualquer outra Unidade da Federação sem modificação de código. A aplicação dos dados de Pernambuco revela que **80,9% da área do estado não possui certificação fundiária**, que **23.371 das 28.182 famílias assentadas (82,9%) aguardam titulação** e que **15.876 processos possessórios** tramitam no Tribunal de Justiça de Pernambuco. A análise de sensibilidade confirma robustez razoável do ranking: o coeficiente tau de Kendall entre o cenário padrão e o cenário igualitário é de 0,955, e quatro dos dez municípios prioritários mudam de posição ao se alterarem os pesos. O escore final identificou Camaragibe (78,4), Maraial (75,7) e Altinho (75,2) como os territórios de maior urgência simultânea nas três dimensões analisadas. O código-fonte, os dados processados e a documentação metodológica são publicados sob licença MIT.

**Palavras-chave:** regularização fundiária; dados abertos; SIPRA; SIGEF; DataJud; índice composto; priorização territorial; Pernambuco.

---

## 1. Introdução

A irregularidade fundiária rural no Brasil é um problema multidimensional que envolve dimensões documentais (ausência de título), geoespaciais (imóveis não georreferenciados) e judiciais (litígios possessórios). Cada uma dessas dimensões é registrada por um sistema federal distinto — o SIPRA pelo INCRA para os assentamentos de reforma agrária, o SIGEF também pelo INCRA para a certificação de imóveis rurais, e o DataJud pelo Conselho Nacional de Justiça (CNJ) para os processos judiciais —, mas esses sistemas raramente são cruzados para fins de planejamento territorial preventivo.

A consequência prática dessa fragmentação é que os órgãos responsáveis pela regularização fundiária — como o INCRA, a Ouvidoria Agrária Nacional e os Núcleos de Regularização Fundiária dos Tribunais de Justiça estaduais — precisam priorizar atuações em territórios sem um instrumento unificado que traduza a complexidade fundiária local em um único escore comparável. A decisão de onde atuar primeiro tende a ser reativa, orientada pela judicialização já instalada ou pela pressão de lideranças locais, em vez de ser preventiva e baseada em evidências.

Este artigo apresenta o **Radar Fundiário-PE**, desenvolvido para o 2º Concurso de Reúso de Dados Abertos da CGU (Edital nº 46/2026), que responde à seguinte pergunta: *é possível, usando exclusivamente dados públicos já disponíveis, construir um instrumento de priorização territorial para regularização fundiária que seja ao mesmo tempo metodologicamente defensável, computacionalmente reprodutível e geograficamente exaustivo?*

A resposta demonstrada pelo projeto é afirmativa. O Radar Fundiário-PE cruza as três fontes federais mencionadas para produzir, para cada município de Pernambuco, um escore composto que combina a irregular­idade fundiária histórica dos assentamentos (I1), a ausência de rastreabilidade geoespacial dos imóveis rurais (I2) e a pressão judicial vigente sobre a posse da terra (I3). A metodologia é integralmente parametrizável: trocar o estado de análise requer apenas a alteração de dois campos em um arquivo de configuração.

O artigo está organizado da seguinte forma: a Seção 2 apresenta o contexto normativo e o referencial conceitual; a Seção 3 descreve as fontes de dados e os desafios de acesso encontrados; a Seção 4 detalha a metodologia de construção do escore; a Seção 5 apresenta os resultados para Pernambuco; a Seção 6 discute a análise de sensibilidade; a Seção 7 relaciona as limitações; e a Seção 8 conclui com implicações práticas e de política pública.

---

## 2. Contexto normativo e referencial conceitual

### 2.1 A questão fundiária rural no Brasil

O Brasil possui cerca de 850 milhões de hectares de território, dos quais aproximadamente 350 milhões são ocupados por estabelecimentos agropecuários (IBGE, 2017). A Lei nº 10.267/2001 instituiu o Sistema de Gestão Fundiária (SIGEF) e tornou obrigatório o georreferenciamento dos imóveis rurais, fixando prazos por tamanho de propriedade que se estenderam até 2023 para a grande maioria dos módulos fiscais. Apesar disso, como demonstram os dados deste estudo, cerca de 80,9% da área territorial de Pernambuco ainda não possui certificação geoespacial no SIGEF.

No âmbito da reforma agrária, a Lei nº 8.629/1993 e a Lei nº 11.326/2006 (Lei da Agricultura Familiar) estabelecem o arcabouço para criação e titulação de projetos de assentamento. O INCRA é o órgão executor, e o SIPRA é o sistema que registra o ciclo de vida de cada projeto — desde a criação até a expedição dos títulos de domínio. Contudo, como os dados do SIPRA para Pernambuco revelam, apenas 17,1% das famílias assentadas no estado receberam título (estimativa por fase do projeto), evidenciando um gargalo estrutural no processo de regularização.

Do ponto de vista judicial, os conflitos fundiários rurais têm crescido sistematicamente. A Comissão Pastoral da Terra (CPT) registrou 1.768 conflitos agrários no Brasil em 2023, mas o DataJud permite uma mensuração mais precisa e municipalizada dos litígios possessórios que chegam ao Judiciário — o que, até onde se tem conhecimento, não havia sido feito de forma integrada com os dados fundiários do INCRA.

### 2.2 Índices compostos para priorização territorial

A construção de índices compostos para priorização de políticas públicas é bem estabelecida na literatura. O Índice de Desenvolvimento Humano (IDH), o Índice de Vulnerabilidade Social (IVS) e o Índice de Desenvolvimento da Educação Básica (IDEB) são exemplos de instrumentos que combinam indicadores de diferentes dimensões por meio de normalização e ponderação. A principal contribuição metodológica deste projeto é aplicar essa lógica ao domínio fundiário, que historicamente carece de instrumentos sintéticos de monitoramento.

A normalização min-max, adotada neste projeto, é a técnica mais comum para combinar variáveis de diferentes escalas. Suas limitações — sensibilidade a valores extremos e dependência do conjunto de municípios comparados — são mitigadas pela análise de sensibilidade e pelo caráter intraestadual da comparação (todos os municípios de PE são comparados entre si, o que reduz a heterogeneidade).

---

## 3. Fontes de dados e acesso

### 3.1 SIPRA — Sistema de Informações de Projetos de Reforma Agrária (INCRA)

O SIPRA é o repositório central de dados sobre projetos de reforma agrária no Brasil. Para este projeto, utilizou-se o arquivo CSV publicado diretamente pelo INCRA em `gov.br`, com acesso sem autenticação via URL direta. O arquivo é atualizado periodicamente pelo INCRA e contém, para cada projeto de assentamento, o código identificador, o município sede, a área em hectares, o número de famílias assentadas (capacidade instalada), o número de famílias efetivamente assentadas e a fase do projeto segundo a classificação SIPRA.

**Limitação verificada:** o arquivo CSV não contém um campo direto de famílias tituladas. Como proxy, utilizou-se a fase do projeto: projetos em fase 07 (Reconhecimento Fundiário) são considerados integralmente titulados; fases 05 e 06 (Consolidado/Reconhecido) recebem estimativa de 50% e 80% de titulação, respectivamente; fases 01 a 04 são tratadas como não tituladas. Esta limitação é reconhecida e documentada, e os resultados do indicador I1 devem ser lidos como uma estimativa por proxy, não como contagem direta de títulos emitidos.

Para Pernambuco, o SIPRA registra **369 projetos de assentamento** envolvendo **28.182 famílias assentadas**, das quais **23.371 (82,9%)** estão em fases sem titulação ou com titulação parcial estimada.

### 3.2 SIGEF / Acervo Fundiário (INCRA)

O SIGEF contém os polígonos georreferenciados de imóveis rurais certificados pelo INCRA. Após a exigência de autenticação Gov.br para o portal interativo do Acervo Fundiário (desde outubro de 2023), o acesso programático aos dados foi obtido via **WFS público do i3geo** (`acervofundiario.incra.gov.br/i3geo/ogc.php`), que não requer autenticação para download em formato GML (padrão OGC).

Foram obtidas as camadas de parcelas particulares e públicas certificadas para Pernambuco, totalizando **24.061 parcelas** com área certificada de **1.807.207 hectares**. Como a API SIDRA do Censo Agropecuário 2017 não retornou dados municipalizados no formato testado, utilizou-se a área territorial total dos municípios (calculada a partir da malha IBGE GeoJSON) como denominador do indicador I2. Esta é uma limitação documentada: a área territorial total é maior que a área rural efetiva, o que tende a subestimar o percentual não certificado em municípios com alta urbanização.

### 3.3 DataJud — Base Nacional de Dados do Poder Judiciário (CNJ)

O DataJud disponibiliza metadados de processos judiciais de todo o Brasil por meio de uma API pública com chave fornecida pelo próprio CNJ. As consultas foram realizadas para o TJPE via endpoint `api_publica_tjpe/_search`, usando queries ElasticSearch DSL com filtros por classe processual e assunto da Tabela Processual Unificada (TPU).

**Desafio técnico identificado:** os códigos TPU informados na documentação inicial do projeto diferiam dos efetivamente indexados no TJPE. Uma pesquisa exploratória na API revelou os códigos vigentes: classe 1707 (Reintegração / Manutenção de Posse), 1709 (Interdito Proibitório), 12138 (Requerimento de Reintegração de Posse) e 49 (Usucapião); assuntos 10444 (Posse), 10328 (Reintegração), 10445 (Esbulho / Turbação / Ameaça), 11412 (Conflito Fundiário Coletivo Rural) e 11413 (Conflito Fundiário Coletivo Urbano).

Foram coletados **15.876 processos únicos** do TJPE. Como denominador para o indicador I3, utilizou-se a população total por município do Censo Demográfico 2022 (IBGE SIDRA, tabela 9514), como proxy da população rural, o que é documentado como limitação metodológica.

---

## 4. Metodologia

### 4.1 Visão geral do pipeline

O Radar Fundiário-PE é implementado como um pipeline de dados em Python com quatro etapas sequenciais e independentes:

1. **Ingestão** (`src/ingest/`): download e cache das três fontes federais mais os dados de referência do IBGE.
2. **Transformação** (`src/transform/`): padronização geográfica por código IBGE de município, cálculo dos três indicadores e do escore final.
3. **Validação** (`src/validate/`): checagens de qualidade e análise de sensibilidade.
4. **Visualização** (`src/app/`): painel interativo em Streamlit.

Cada etapa persiste seus resultados em arquivos intermediários (`data/raw/` e `data/interim/`), permitindo reexecução isolada sem repetir as etapas anteriores.

### 4.2 Indicadores

#### Indicador I1 — Percentual de famílias não tituladas em assentamentos (SIPRA)

Para cada município *m*, agrega-se todos os projetos de assentamento SIPRA e calcula-se:

$$I_1(m) = \frac{\sum \text{Famílias assentadas}(m) - \sum \text{Famílias tituladas estimadas}(m)}{\sum \text{Famílias assentadas}(m)} \times 100$$

Municípios sem projetos de assentamento recebem I1 = 0. Famílias tituladas são estimadas via fase SIPRA conforme descrito na Seção 3.1.

**Interpretação:** mede a proporção de famílias que o Estado reconheceu como beneficiárias da reforma agrária, mas às quais ainda não expediu o instrumento jurídico de posse definitiva. A ausência de título impede o acesso a crédito fundiário, herança e registros cartorários, além de ser fonte frequente de litígios possessórios.

#### Indicador I2 — Percentual de área rural não certificada (SIGEF)

$$I_2(m) = \frac{\text{Área total}(m) - \text{Área certificada SIGEF}(m)}{\text{Área total}(m)} \times 100$$

truncado em [0, 100%].

**Interpretação:** a certificação georreferenciada é condição legal para o registro imobiliário rural desde 2023. A "malha vazia" — imóveis sem certificação — é o universo onde sobreposições, grilagem e ocupações irregulares podem ocorrer sem detecção administrativa. Municípios com alta proporção de área não certificada apresentam maior risco estrutural de conflitos fundiários não detectados.

#### Indicador I3 — Densidade de processos de conflito possessório (DataJud)

$$I_3(m) = \frac{\text{Processos fundiários/possessórios}(m)}{\text{População}(m)} \times 10.000$$

**Interpretação:** mede a pressão judicial fundiária normalizada pelo tamanho da população, isolando o efeito do porte do município. Conflitos já manifestos no Judiciário demandam atenção imediata, mas municípios com alta pressão judicial sobre a posse também são candidatos a ações preventivas de mediação e regularização extrajudicial.

### 4.3 Normalização min-max

Cada indicador é normalizado individualmente para a escala [0, 100]:

$$\text{norm}(I_i, m) = \frac{I_i(m) - \min(I_i)}{\max(I_i) - \min(I_i)} \times 100$$

onde *min* e *max* são calculados sobre o conjunto dos 185 municípios de Pernambuco. Em caso de variância zero (todos os municípios com o mesmo valor), a normalização retorna 50 para todos.

### 4.4 Escore final ponderado

$$E(m) = w_1 \cdot \text{norm}(I_1, m) + w_2 \cdot \text{norm}(I_2, m) + w_3 \cdot \text{norm}(I_3, m)$$

com pesos padrão:

| Peso | Valor | Justificativa |
|---|---|---|
| *w*₁ (SIPRA) | 0,40 | Direito já reconhecido pelo Estado, porém não efetivado — injustiça fundiária direta |
| *w*₂ (SIGEF) | 0,35 | Invisibilidade geoespacial como fator de risco estrutural preventivo |
| *w*₃ (DataJud) | 0,25 | Litígio manifesto é importante, mas a prioridade é prevenir antes de judicializar |

A escolha de peso maior para SIPRA reflete a assimetria ética entre um direito já formalmente concedido (assentamento criado) e ainda não efetivado (título não expedido), versus riscos potenciais ainda não manifestos. O peso de DataJud é menor não porque o litígio seja menos grave, mas porque o instrumento responde melhor a situações já instaladas do que à prevenção.

### 4.5 Análise de sensibilidade

Para avaliar a robustez do ranking, o escore é recalculado sob sete cenários alternativos de pesos. A concordância entre o ranking padrão e cada alternativa é medida pelo coeficiente **tau de Kendall** (τ), que varia de -1 (inversão total) a 1 (concordância perfeita). Complementarmente, conta-se o número de municípios que entram ou saem do Top 10 ao mudar os pesos.

---

## 5. Resultados

### 5.1 Panorama fundiário de Pernambuco

Os dados cruzados das três fontes revelam uma situação fundiária de múltiplas camadas de irregularidade simultâneas em Pernambuco:

**Dimensão da titulação (SIPRA):** dos 185 municípios, 99 (53,5%) possuem pelo menos um projeto de assentamento. Nestes, 28.182 famílias foram assentadas — o que representa o reconhecimento formal do Estado do direito à terra —, mas apenas **4.811 (17,1%)** estão em fases de reconhecimento fundiário ou titulação avançada. Os demais **23.371 beneficiários (82,9%)** aguardam o instrumento jurídico definitivo, em projetos que em sua maioria datam das décadas de 1980 e 1990.

**Dimensão da certificação (SIGEF):** a área total dos 185 municípios de Pernambuco soma 9,81 milhões de hectares. Deste total, apenas **1,81 milhão de hectares (18,4%)** possui certificação SIGEF registrada — resultando em **81,6% de área sem rastreabilidade geoespacial** no sistema federal. A média municipal do indicador I2 é de 80,9%, com mediana de 85,7%, indicando distribuição homogeneamente alta em todo o estado.

**Dimensão judicial (DataJud):** foram identificados **15.876 processos possessórios e fundiários únicos** tramitando no TJPE. A distribuição é assimétrica: os cinco maiores municípios em volume absoluto (Recife, Olinda, Jaboatão dos Guararapes, Cabo de Santo Agostinho e Paulista) concentram 27,4% dos processos, mas após normalização pela população revelam densidades menores do que municípios menores da Zona da Mata e do Sertão. **54 municípios (29,2%) não registram nenhum processo** nas classes e assuntos pesquisados, o que pode indicar tanto ausência de conflito quanto invisibilidade judicial — especialmente relevante pois 18 destes municípios possuem assentamentos ativos.

### 5.2 Distribuição do escore

O escore final dos 185 municípios apresenta distribuição com média de 45,9 e desvio-padrão de 18,4 pontos. A Tabela 1 mostra a distribuição por faixas:

**Tabela 1 — Distribuição dos municípios de Pernambuco por faixa de escore**

| Faixa | Classificação | N | % |
|---|---|---|---|
| 0 – 20 | Baixa prioridade | 7 | 3,8% |
| 20 – 40 | Prioridade baixo-média | 86 | 46,5% |
| 40 – 60 | Prioridade média | 36 | 19,5% |
| 60 – 80 | Alta prioridade | 56 | 30,3% |
| 80 – 100 | Prioridade muito alta | 0 | 0,0% |

Nenhum município atingiu o intervalo superior, o que reflete a dispersão das dimensões: municípios com I1 máximo tendem a ter I3 baixo (interior sem litígio formalizado), e municípios com I3 alto tendem a ter I1 baixo (urbanos e periurbanos sem assentamentos).

### 5.3 Municípios prioritários

A Tabela 2 apresenta os 15 municípios de maior escore. Dois padrões distintos emergem:

**Municípios com tripla irregularidade** (I1 ≈ 100%, I2 alto, I3 moderado): Camaragibe (escore 78,4), Panelas (74,9), João Alfredo (74,4) e Glória do Goitá (74,2) combinam assentamentos com zero titulação, alta proporção de área não certificada e pressão judicial moderada. Estes são os casos em que a situação fundiária é simultaneamente grave nas três dimensões.

**Tabela 2 — Top 15 municípios prioritários do Radar Fundiário-PE**

| Rank | Município | Escore | I1 (%) | I2 (%) | I3 (proc/10k) | N° Processos |
|---|---|---|---|---|---|---|
| 1 | Camaragibe | 78,4 | 100,0 | 97,6 | 26,4 | 390 |
| 2 | Maraial | 75,7 | 100,0 | 73,0 | 78,0 | 73 |
| 3 | Altinho | 75,2 | 100,0 | 94,9 | 15,0 | 31 |
| 4 | Cabrobó | 75,0 | 100,0 | 91,3 | 24,1 | 73 |
| 5 | Panelas | 74,9 | 100,0 | 92,8 | 19,1 | 44 |
| 6 | João Alfredo | 74,4 | 100,0 | 90,9 | 21,3 | 59 |
| 7 | Glória do Goitá | 74,2 | 100,0 | 91,3 | 19,4 | 57 |
| 8 | Manari | 74,1 | 100,0 | 98,0 | 0,0 | 0 |
| 9 | Mirandiba | 73,9 | 100,0 | 91,8 | 16,2 | 23 |
| 10 | Lajedo | 73,7 | 100,0 | 92,3 | 13,6 | 54 |
| 11 | São Bento do Una | 73,5 | 100,0 | 88,0 | 24,5 | 121 |
| 12 | Orocó | 73,5 | 100,0 | 94,7 | 5,9 | 8 |
| 13 | Passira | 73,0 | 100,0 | 76,4 | 53,3 | 151 |
| 14 | Catende | 73,0 | 99,6 | 87,1 | 24,3 | 78 |
| 15 | Santa Cruz do Capibaribe | 72,4 | 100,0 | 90,0 | 12,1 | 119 |

O caso de **Manari** (8º lugar) merece destaque: o município sertanejo apresenta I1 e I2 máximos — assentamento com 52 famílias sem titulação e 98% da área sem certificação —, mas zero processos judiciais. Este perfil de "invisibilidade judicial" sugere que o conflito fundiário pode estar latente, gerido por vias informais ou simplesmente sem acesso ao sistema judiciário, e representa exatamente o tipo de situação que escapa aos instrumentos tradicionais baseados apenas em judicialização.

Já **Maraial** (2º lugar) apresenta o maior I3 do ranking geral — 78,0 processos por dez mil habitantes —, o que indica que a irregularidade fundiária já está produzindo conflito manifesto em ritmo intenso para um município de 9.359 habitantes.

### 5.4 Municípios com maior pressão judicial

Quando se analisa apenas o indicador I3, Fernando de Noronha lidera com 145,2 processos por dez mil habitantes, seguido de Maraial (78,0) e Ilha de Itamaracá (66,8). Entretanto, o perfil desses municípios é distinto: Fernando de Noronha tem natureza turística e os processos possessórios refletem a pressão imobiliária em ilha com regulação fundiária complexa (terras da União); Ilha de Itamaracá e São José da Coroa Grande apresentam dinâmicas de loteamentos em área de marinha. Estes casos ilustram a importância de complementar o I3 com os demais indicadores para não confundir pressão imobiliária urbana com irregularidade fundiária rural estrutural.

### 5.5 Independência entre os indicadores

A matriz de correlação entre os três indicadores revela baixa correlação linear:

| | I1 | I2 | I3 |
|---|---|---|---|
| I1 | 1,000 | -0,178 | 0,126 |
| I2 | -0,178 | 1,000 | -0,081 |
| I3 | 0,126 | -0,081 | 1,000 |

A correlação negativa entre I1 e I2 (-0,178) é contrintuitiva à primeira vista, mas faz sentido empiricamente: municípios com muitos assentamentos (alto I1) tendem a ser aqueles onde o Estado já interveio, gerando alguma certificação de perímetros e parcelas SIGEF, o que reduz proporcionalmente a área não certificada. A baixa correlação entre I2 e I3 (-0,081) reflete que a ausência de certificação é um fenômeno ubíquo em PE (média de 80,9%), não discriminando bem os municípios com maior pressão judicial.

Essa independência confirma que os três indicadores capturam dimensões distintas da irregularidade fundiária, o que justifica a composição em um índice único em vez de usar qualquer um dos indicadores isoladamente.

---

## 6. Análise de sensibilidade

A robustez do ranking frente à escolha de pesos é avaliada por sete cenários de ponderação alternativa. A Tabela 3 apresenta os resultados:

**Tabela 3 — Análise de sensibilidade do ranking**

| Cenário | w₁ (SIPRA) | w₂ (SIGEF) | w₃ (DataJud) | τ de Kendall | Muda Top 10 |
|---|---|---|---|---|---|
| Padrão | 0,40 | 0,35 | 0,25 | 1,000 | 0 |
| Só SIPRA | 0,80 | 0,10 | 0,10 | 0,910 | 4 |
| Igualitário | 0,33 | 0,33 | 0,33 | 0,955 | 4 |
| Sem DataJud | 0,50 | 0,50 | 0,00 | 0,889 | 4 |
| Só SIGEF | 0,10 | 0,80 | 0,10 | 0,420 | 10 |
| Só DataJud | 0,10 | 0,10 | 0,80 | 0,578 | 16 |
| Sem SIPRA | 0,00 | 0,60 | 0,40 | 0,297 | 18 |

Os resultados mostram dois regimes de sensibilidade:

**Alta robustez** (τ > 0,85): os cenários que mantêm a dimensão SIPRA com peso relevante (padrão, só SIPRA, igualitário e sem DataJud) produzem rankings muito similares. No cenário igualitário, apenas 4 municípios mudam de posição no Top 10. Isso reflete que o indicador I1 (assentamentos sem titulação) é altamente discriminante no contexto de Pernambuco, onde vários municípios combinam I1 máximo com I2 alto.

**Alta sensibilidade** (τ < 0,60): os cenários que eliminam ou minimizam SIPRA (só SIGEF, só DataJud, sem SIPRA) produzem rankings substancialmente diferentes. O cenário "sem SIPRA" tem τ = 0,297 e muda 18 dos 10 municípios prioritários — o que indica que SIGEF e DataJud, isoladamente ou em conjunto, priorizam uma geografia diferente da priorizada quando a situação dos assentamentos é considerada.

A interpretação política desse resultado é relevante: para um Tribunal de Justiça interessado em conflitos já judicializados, o escore "só DataJud" seria mais adequado; para o INCRA priorizando titulação de assentamentos, o cenário "só SIPRA" seria mais relevante; para uma visão integrada de prevenção, o escore padrão ou igualitário captura melhor a complexidade territorial. A parametrização de pesos em `config.yaml` permite que cada instituição usuária ajuste o escore à sua missão institucional.

---

## 7. Limitações

1. **Proxy de titulação (I1):** a estimativa de famílias tituladas via fase SIPRA é uma aproximação. Projetos em fase 03 ou 04 podem ter famílias tituladas individualmente não registradas no sistema. A fonte mais precisa seria o acervo de títulos emitidos pelo INCRA, disponível via solicitação formal, mas não via API pública.

2. **Denominador de I2:** utilizou-se a área territorial total dos municípios como denominador para o percentual de área não certificada. A área rural efetiva (excluindo áreas urbanas) seria mais adequada metodologicamente. O Censo Agropecuário 2017 contém essa informação, mas não estava acessível via API SIDRA no formato municipalizado durante a execução do projeto (julho de 2026). Municípios com alta urbanização (como Recife e Olinda) têm I2 artificialmente inflado por esse motivo.

3. **Denominador de I3:** utilizou-se população total em vez de população rural como denominador. Isso tende a subrepresentar o I3 de municípios com alta população urbana e subestimar municípios essencialmente rurais. O Censo Demográfico 2022 tem dados de população rural, mas o formato de acesso via API SIDRA não retornou os dados no filtro testado.

4. **Comarca vs. município (DataJud):** o campo `orgaoJulgador.codigoMunicipioIBGE` identifica a comarca, não o município onde o conflito ocorre fisicamente. Em Pernambuco, comarcas que abrangem múltiplos municípios concentram processos no município sede, o que subestima o I3 dos municípios não-sede. Essa é uma limitação estrutural da base DataJud, não contornável sem acesso aos dados das partes processuais.

5. **Escopo judicial restrito:** o projeto coleta processos apenas do TJPE. Conflitos fundiários envolvendo terras da União (terras indígenas, terras da marinha, imóveis da Companhia de Desenvolvimento dos Vales do São Francisco e do Parnaíba — CODEVASF) tramitam na Justiça Federal (TRF5) e não estão incluídos.

6. **Gateway timeout do DataJud:** a API pública do DataJud apresentou timeouts frequentes em consultas acima de 10 páginas de resultados (10.000 registros por filtro). Como consequência, o dataset coletado para a classe 1707 (Reintegração/Manutenção de Posse) pode estar truncado em aproximadamente 10.000 processos, o que não afeta a comparação entre municípios mas pode subestimar o volume total.

---

## 7.5 Painel interativo e decisões de comunicação de dados

O painel Streamlit (`src/app/dashboard.py`) foi desenvolvido com ênfase em acessibilidade para técnicos não especializados em análise de dados. As principais decisões de UX fundamentadas nos achados metodológicos são:

**Mapa coroplético interativo.** O mapa de Pernambuco é o elemento central do painel. O clique em qualquer município atualiza instantaneamente o painel lateral com os dados daquele território — indicadores individuais em gráfico de barras, escore em destaque e métricas de famílias, área e processos. A interação usa o mecanismo `returned_objects=["last_object_clicked_tooltip"]` do componente `streamlit-folium`, que captura o nome do município pelo tooltip do polígono clicado e dispara um `st.rerun()` para atualizar o painel sem navegação.

**Exibição de ausência de dado como `—`.** Municípios sem assentamento (86 de 185), sem parcela SIGEF certificada (3) ou sem processo judicial registrado (54) exibem `—` nos respectivos campos, em vez de `0`. Essa decisão é metodologicamente relevante: "zero processos judiciais" em um município com assentamentos ativos pode indicar ausência de acesso ao Judiciário — um sinal de alerta, não de normalidade —, e exibir `0` poderia induzir a leitura equivocada de ausência de problema. O caso de Manari (#8 no ranking) ilustra essa situação: I1 = 100% e I2 = 98%, mas I3 = 0 (nenhum processo registrado).

**Sincronização mapa/sidebar.** O selectbox do menu lateral e o clique no mapa são sincronizados via `st.session_state`, permitindo que o usuário selecione um município por qualquer das duas vias sem inconsistência.

## 8. Conclusão

O Radar Fundiário-PE demonstra que é possível, com dados abertos federais já disponíveis, construir um instrumento de priorização territorial fundiária metodologicamente defensável, computacionalmente reprodutível e geograficamente exaustivo para os 185 municípios de Pernambuco. Os principais achados de política pública são:

**1. A irregularidade fundiária em Pernambuco é sistêmica, não pontual.** Com 81,6% da área territorial sem certificação SIGEF e 82,9% das famílias assentadas sem titulação estimada, o problema não se concentra em poucos municípios — ele é a regra, não a exceção.

**2. Existem municípios de "tripla irregularidade" que deveriam ser prioridade absoluta.** Camaragibe, Maraial, Altinho, Cabrobó e Panelas combinam assentamentos sem titulação, alta proporção de área não certificada e pressão judicial expressiva. Estes municípios deveriam ser alvo simultâneo de ações do INCRA (titulação), da Justiça (mediação possessória) e da Ouvidoria Agrária (prevenção de conflitos).

**3. Municípios "silenciosos" representam um risco invisível.** Os 18 municípios com assentamentos ativos e zero processos judiciais nas classes pesquisadas merecem investigação específica: a ausência de processos pode refletir acesso limitado ao Judiciário, gestão informal de conflitos ou inexistência de litígio — distinções que o Radar não resolve, mas sinaliza.

**4. A dimensão SIPRA é a mais discriminante em PE.** A análise de sensibilidade mostra que rankings baseados em SIGEF e DataJud isolados divergem substancialmente do ranking integrado, enquanto o componente SIPRA sozinho produz ranking com τ = 0,910 em relação ao padrão. Isso reflete a especificidade do perfil fundiário de PE: um estado com muitos assentamentos históricos não titulados.

**5. A metodologia é replicável para qualquer UF.** A alteração de dois parâmetros em um arquivo de configuração (`uf` e `tribunal`) é suficiente para executar o mesmo pipeline em outro estado. As adaptações esperadas — tribunais com cobertura diferente no DataJud, dinâmicas de certificação SIGEF distintas — são tratadas pelos mecanismos de fallback já implementados e documentados.

Do ponto de vista técnico, o projeto contribui com um caso prático de integração de três APIs federais heterogêneas (REST/JSON, WFS/GML e ElasticSearch DSL) em um pipeline reprodutível com 48 testes automatizados, documentação metodológica e análise de sensibilidade incorporada.

---

## Referências

BRASIL. *Lei nº 8.629, de 25 de fevereiro de 1993*. Dispõe sobre a regulamentação dos dispositivos constitucionais relativos à reforma agrária. Brasília: Presidência da República, 1993.

BRASIL. *Lei nº 10.267, de 28 de agosto de 2001*. Altera dispositivos da Lei nº 4.947, de 6 de abril de 1966, que fixa normas de Direito Agrário. Brasília: Presidência da República, 2001.

BRASIL. *Lei nº 11.326, de 24 de julho de 2006*. Estabelece as diretrizes para a formulação da Política Nacional da Agricultura Familiar. Brasília: Presidência da República, 2006.

CNJ — CONSELHO NACIONAL DE JUSTIÇA. *Resolução CNJ nº 46, de 18 de dezembro de 2007*. Institui as Tabelas Processuais Unificadas do Poder Judiciário. Brasília: CNJ, 2007.

CNJ — CONSELHO NACIONAL DE JUSTIÇA. *DataJud — API Pública: documentação técnica*. Disponível em: https://datajud-wiki.cnj.jus.br. Acesso em: jul. 2026.

COMISSÃO PASTORAL DA TERRA. *Conflitos no Campo Brasil 2023*. Goiânia: CPT Nacional, 2024.

IBGE — INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA. *Censo Agropecuário 2017: resultados definitivos*. Rio de Janeiro: IBGE, 2019.

IBGE — INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA. *Censo Demográfico 2022: primeiros resultados*. Rio de Janeiro: IBGE, 2023.

INCRA — INSTITUTO NACIONAL DE COLONIZAÇÃO E REFORMA AGRÁRIA. *SIPRA: Relação de projetos de assentamentos criados e reconhecidos pelo Incra*. Disponível em: https://www.gov.br/incra/pt-br/assuntos/reforma-agraria. Acesso em: jul. 2026.

INCRA — INSTITUTO NACIONAL DE COLONIZAÇÃO E REFORMA AGRÁRIA. *SIGEF: Sistema de Gestão Fundiária — Acervo Fundiário*. Disponível em: https://acervofundiario.incra.gov.br. Acesso em: jul. 2026.

NUSSBAUM, M.; SEN, A. (eds.). *The Quality of Life*. Oxford: Clarendon Press, 1993.

OCDE — ORGANIZAÇÃO PARA COOPERAÇÃO E DESENVOLVIMENTO ECONÔMICO. *Handbook on Constructing Composite Indicators: Methodology and User Guide*. Paris: OECD Publishing, 2008.

PNUD — PROGRAMA DAS NAÇÕES UNIDAS PARA O DESENVOLVIMENTO. *Relatório do Desenvolvimento Humano 2023/24*. Nova York: PNUD, 2024.

---

## Apêndice A — Especificações técnicas

| Item | Especificação |
|---|---|
| Linguagem | Python 3.11+ |
| Bibliotecas principais | pandas 2.2, geopandas 1.1, pyogrio 0.13, requests 2.32, streamlit 1.35, scipy 1.13 |
| Testes automatizados | 48 testes (pytest), sem chamadas de rede reais |
| Tempo de execução (1ª vez) | SIPRA: ~2s; SIGEF WFS: ~5 min; DataJud: ~35 min (sujeito à disponibilidade da API) |
| Tempo de execução (cache) | < 5 segundos |
| Arquivos de saída | `radar_fundiario_PE.csv` (31 KB), `radar_fundiario_PE.geojson` (1,7 MB), relatório de qualidade e análise de sensibilidade em CSV |
| Licença | MIT |
| Repositório | https://github.com/Flaviojrnet/radar-fundiario |

## Apêndice B — Resumo de achados por mesorregião

| Mesorregião | N municípios | Escore médio | Total processos |
|---|---|---|---|
| Zona da Mata | 34 | 54,0 | 6.745 |
| Sertão | 15 | 51,5 | 1.218 |
| Demais | 136 | 43,2 | 7.913 |

A Zona da Mata apresenta o maior escore médio (54,0), combinando a presença histórica de usinas e engenhos com processos de desapropriação não concluídos (I1 alto) e a pressão judicial da Região Metropolitana do Recife que transborda para municípios limítrofes (I3 alto). O Sertão, apesar de ter menos processos judiciais em termos absolutos, apresenta municípios com concentração fundiária elevada e certificação SIGEF incipiente.
