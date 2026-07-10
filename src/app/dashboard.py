"""
Painel interativo — Radar Fundiário-PE (Streamlit + Folium).

Execução:
    streamlit run src/app/dashboard.py

Consome: data/processed/radar_fundiario_{UF}.geojson
         data/processed/radar_fundiario_{UF}.csv
"""
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium
import plotly.express as px
import plotly.graph_objects as go

# ── Configuração da página ────────────────────────────────────────────────────
st.set_page_config(
    page_title="Radar Fundiário-PE",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROOT = Path(__file__).parent.parent.parent


@st.cache_data(ttl=3600)
def _load_config() -> dict:
    import yaml
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@st.cache_data(ttl=3600)
def _load_dados(uf: str):
    geojson_path = ROOT / "data" / "processed" / f"radar_fundiario_{uf}.geojson"
    csv_path = ROOT / "data" / "processed" / f"radar_fundiario_{uf}.csv"

    if geojson_path.exists():
        gdf = gpd.read_file(geojson_path)
        return gdf, True
    elif csv_path.exists():
        df = pd.read_csv(csv_path)
        return df, False
    else:
        return None, False


def _cor_escore(val: float, vmin: float, vmax: float) -> str:
    """Interpola de amarelo (#ffffb2) para vermelho escuro (#bd0026) em 5 níveis."""
    paleta = ["#ffffb2", "#fecc5c", "#fd8d3c", "#f03b20", "#bd0026"]
    rng = vmax - vmin
    if rng == 0:
        return paleta[2]
    frac = (val - vmin) / rng
    idx = min(int(frac * len(paleta)), len(paleta) - 1)
    return paleta[idx]


def _mapa_coroplético(gdf: gpd.GeoDataFrame) -> folium.Map:
    center = [gdf.geometry.centroid.y.mean(), gdf.geometry.centroid.x.mean()]
    m = folium.Map(location=center, zoom_start=7, tiles="CartoDB positron")

    vmin = gdf["escore"].min()
    vmax = gdf["escore"].max()

    for _, row in gdf.iterrows():
        if row.geometry is None:
            continue
        cor = _cor_escore(row["escore"], vmin, vmax)
        popup_html = f"""
        <b>{row['municipio']}</b><br>
        Escore: <b>{row['escore']:.1f}</b> (#{row['ranking']}°)<br>
        I1 – Fam. não tituladas: {row.get('i1_pct_nao_tituladas', 0):.1f}%<br>
        I2 – Área não certificada: {row.get('i2_pct_nao_certificada', 0):.1f}%<br>
        I3 – Processos/10k hab: {row.get('i3_por_10k', 0):.2f}
        """
        folium.GeoJson(
            data=row.geometry.__geo_interface__,
            style_function=lambda feat, c=cor: {
                "fillColor": c,
                "color": "#555",
                "weight": 0.5,
                "fillOpacity": 0.75,
            },
            tooltip=folium.Tooltip(row["municipio"]),
            popup=folium.Popup(popup_html, max_width=280),
        ).add_to(m)

    # Legenda
    legend_html = """
    <div style="position:fixed;bottom:40px;left:40px;z-index:1000;
                background:white;padding:10px;border-radius:6px;
                box-shadow:2px 2px 6px rgba(0,0,0,.3);font-size:12px">
    <b>Escore de priorização</b><br>
    <span style="background:#ffffb2;padding:2px 10px">&nbsp;</span> Baixo<br>
    <span style="background:#fecc5c;padding:2px 10px">&nbsp;</span><br>
    <span style="background:#fd8d3c;padding:2px 10px">&nbsp;</span> Médio<br>
    <span style="background:#f03b20;padding:2px 10px">&nbsp;</span><br>
    <span style="background:#bd0026;padding:2px 10px">&nbsp;</span> Alto
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))
    return m


def _grafico_indicadores(row: pd.Series) -> go.Figure:
    categorias = ["I1 – Não tituladas", "I2 – Não certificada", "I3 – Conflitos posse"]
    valores = [
        float(row.get("i1_norm", 0) or 0),
        float(row.get("i2_norm", 0) or 0),
        float(row.get("i3_norm", 0) or 0),
    ]
    fig = go.Figure(go.Bar(
        x=categorias,
        y=valores,
        marker_color=["#d73027", "#fc8d59", "#fee090"],
        text=[f"{v:.1f}" for v in valores],
        textposition="outside",
    ))
    fig.update_layout(
        yaxis_title="Pontuação normalizada (0–100)",
        yaxis_range=[0, 110],
        height=280,
        margin=dict(t=20, b=20),
    )
    return fig


def main():
    cfg = _load_config()
    uf = cfg["geo"]["uf"]

    # ── Sidebar ──────────────────────────────────────────────────────────────
    st.sidebar.image("https://www.incra.gov.br/images/logo-gov-br.png", width=120)
    st.sidebar.title("Radar Fundiário")
    st.sidebar.caption(f"Estado: **{uf}** | Concurso CGU 46/2026")

    dados, tem_geo = _load_dados(uf)

    if dados is None:
        st.error(
            f"Dados não encontrados em `data/processed/radar_fundiario_{uf}.csv`. "
            "Execute primeiro o pipeline: `python -m src.pipeline`"
        )
        st.stop()

    df = dados if not tem_geo else pd.DataFrame(dados.drop(columns=["geometry"]))

    # Filtro por município
    municipios_lista = sorted(df["municipio"].dropna().unique())
    municipio_sel = st.sidebar.selectbox(
        "Filtrar município", ["(todos)"] + municipios_lista
    )

    # Filtro por ranking (top N)
    top_n = st.sidebar.slider("Mostrar top N municípios", 5, len(df), min(30, len(df)))

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        "**Pesos do escore**\n"
        f"- SIPRA: {cfg['pesos']['sipra']:.0%}\n"
        f"- SIGEF: {cfg['pesos']['sigef']:.0%}\n"
        f"- DataJud: {cfg['pesos']['datajud']:.0%}\n"
    )
    st.sidebar.markdown("[Documentação da metodologia](../docs/metodologia.md)")

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    st.title("🗺️ Radar Fundiário — Priorização Territorial")
    st.markdown(
        f"Painel de priorização de municípios de **{uf}** para regularização fundiária, "
        "cruzando dados SIPRA/INCRA, SIGEF/INCRA e DataJud/CNJ."
    )

    # KPIs
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Municípios analisados", len(df))
    col2.metric("Total processos fundiários", int(df["n_processos"].sum()))
    col3.metric(
        "Famílias em assentamentos",
        f"{int(df['familias_assentadas_total'].fillna(0).sum()):,}",
    )
    col4.metric(
        "Fam. sem titulação (estimativa)",
        f"{int((df['familias_assentadas_total'].fillna(0) - df['familias_tituladas_total'].fillna(0)).sum()):,}",
    )

    st.markdown("---")

    # ── Mapa + detalhe ────────────────────────────────────────────────────────
    col_mapa, col_detalhe = st.columns([3, 2])

    with col_mapa:
        st.subheader("Mapa de priorização")
        if tem_geo:
            mapa = _mapa_coroplético(dados)
            st_folium(mapa, height=500, use_container_width=True)
        else:
            st.info(
                "Mapa coroplético indisponível (GeoJSON não gerado). "
                "Execute `python -m src.pipeline` para gerar as geometrias."
            )
            fig_scatter = px.scatter(
                df.sort_values("ranking"),
                x="i1_pct_nao_tituladas",
                y="i2_pct_nao_certificada",
                size="n_processos",
                color="escore",
                hover_name="municipio",
                color_continuous_scale="YlOrRd",
                title="Distribuição dos indicadores por município",
                labels={
                    "i1_pct_nao_tituladas": "I1 – % Fam. não tituladas",
                    "i2_pct_nao_certificada": "I2 – % Área não certificada",
                },
            )
            st.plotly_chart(fig_scatter, use_container_width=True)

    with col_detalhe:
        st.subheader("Detalhe do município")
        if municipio_sel != "(todos)":
            row = df[df["municipio"] == municipio_sel].iloc[0]
        else:
            row = df.sort_values("ranking").iloc[0]
            st.caption(f"Exibindo o município de maior prioridade: **{row['municipio']}**")

        st.markdown(f"### {row['municipio']} (#{int(row['ranking'])}° lugar)")
        st.metric("Escore", f"{row['escore']:.1f} / 100")

        st.plotly_chart(_grafico_indicadores(row), use_container_width=True)

        col_a, col_b = st.columns(2)
        col_a.metric(
            "Fam. assentadas",
            f"{int(row.get('familias_assentadas_total', 0) or 0):,}",
        )
        col_a.metric(
            "Fam. não tituladas",
            f"{int((row.get('familias_assentadas_total', 0) or 0) - (row.get('familias_tituladas_total', 0) or 0)):,}",
        )
        col_b.metric(
            "Área rural (ha)",
            f"{int(row.get('area_rural_ha', 0) or 0):,}",
        )
        col_b.metric(
            "Área certificada SIGEF (ha)",
            f"{int(row.get('area_certificada_ha', 0) or 0):,}",
        )
        st.metric(
            "Processos de posse",
            f"{int(row.get('n_processos', 0) or 0)}",
        )
        st.metric(
            "Processos / 10k hab rurais",
            f"{float(row.get('i3_por_10k', 0) or 0):.2f}",
        )

    st.markdown("---")

    # ── Tabela ranking ─────────────────────────────────────────────────────────
    st.subheader(f"Top {top_n} municípios prioritários")
    df_top = df.sort_values("ranking").head(top_n)
    colunas_tabela = {
        "ranking": "Rank",
        "municipio": "Município",
        "escore": "Escore",
        "i1_pct_nao_tituladas": "I1 – % Não tituladas",
        "i2_pct_nao_certificada": "I2 – % Não certificada",
        "i3_por_10k": "I3 – Proc/10k hab",
        "familias_assentadas_total": "Fam. assentadas",
        "n_processos": "N° processos",
    }
    colunas_disp = {k: v for k, v in colunas_tabela.items() if k in df_top.columns}
    st.dataframe(
        df_top[list(colunas_disp.keys())].rename(columns=colunas_disp),
        use_container_width=True,
        hide_index=True,
    )

    # Download dos dados
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "📥 Baixar dados completos (CSV)",
        data=csv_bytes,
        file_name=f"radar_fundiario_{uf}.csv",
        mime="text/csv",
    )

    st.caption(
        "Fonte: SIPRA/INCRA · SIGEF/Acervo Fundiário · DataJud/CNJ · IBGE Censo 2022 | "
        "Concurso CGU nº 46/2026 | Licença MIT"
    )


if __name__ == "__main__":
    main()
