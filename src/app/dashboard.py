"""
Painel interativo — Radar Fundiário-PE (Streamlit + Folium).

Execução:
    streamlit run src/app/dashboard.py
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

# Resolve a raiz do projeto tanto localmente (src/app/dashboard.py)
# quanto no Streamlit Community Cloud (onde o CWD é a raiz do repositório).
_here = Path(__file__).parent
ROOT = _here.parent.parent
if not (ROOT / "config.yaml").exists():
    ROOT = Path.cwd()  # fallback para CWD (Streamlit Cloud)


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
    return None, False


def _cor_escore(val: float, vmin: float, vmax: float) -> str:
    paleta = ["#ffffb2", "#fecc5c", "#fd8d3c", "#f03b20", "#bd0026"]
    rng = vmax - vmin
    if rng == 0:
        return paleta[2]
    frac = (val - vmin) / rng
    idx = min(int(frac * len(paleta)), len(paleta) - 1)
    return paleta[idx]


def _fmt(val, decimals: int = 0, suffix: str = "") -> str:
    """Formata um valor numérico, exibindo '—' para nulos e zeros sem sentido."""
    if val is None or (isinstance(val, float) and (pd.isna(val))):
        return "—"
    v = float(val)
    if decimals == 0:
        return f"{int(v):,}{suffix}"
    return f"{v:,.{decimals}f}{suffix}"


def _mapa_coroplético(gdf: gpd.GeoDataFrame) -> folium.Map:
    center = [gdf.geometry.centroid.y.mean(), gdf.geometry.centroid.x.mean()]
    m = folium.Map(location=center, zoom_start=7, tiles="CartoDB positron")

    vmin = gdf["escore"].min()
    vmax = gdf["escore"].max()

    for _, row in gdf.iterrows():
        if row.geometry is None:
            continue
        cor = _cor_escore(row["escore"], vmin, vmax)
        i1 = row.get("i1_pct_nao_tituladas")
        i2 = row.get("i2_pct_nao_certificada")
        i3 = row.get("i3_por_10k")
        popup_html = (
            f"<b>{row['municipio']}</b><br>"
            f"Escore: <b>{row['escore']:.1f}</b> (#{int(row['ranking'])}°)<br>"
            f"I1 – Fam. não tituladas: {f'{i1:.1f}%' if i1 is not None and not pd.isna(i1) else '—'}<br>"
            f"I2 – Área não certificada: {f'{i2:.1f}%' if i2 is not None and not pd.isna(i2) else '—'}<br>"
            f"I3 – Processos/10k hab: {f'{i3:.2f}' if i3 is not None and not pd.isna(i3) else '—'}"
        )
        folium.GeoJson(
            data=row.geometry.__geo_interface__,
            style_function=lambda feat, c=cor: {
                "fillColor": c,
                "color": "#555",
                "weight": 0.5,
                "fillOpacity": 0.75,
            },
            # O tooltip retorna o nome do município — capturado via last_object_clicked_tooltip
            tooltip=folium.Tooltip(row["municipio"]),
            popup=folium.Popup(popup_html, max_width=280),
        ).add_to(m)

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
    labels = ["I1 – Não tituladas", "I2 – Não certificada", "I3 – Conflitos posse"]
    valores = [
        float(row.get("i1_norm") or 0),
        float(row.get("i2_norm") or 0),
        float(row.get("i3_norm") or 0),
    ]
    cores = ["#d73027", "#fc8d59", "#fee090"]
    fig = go.Figure(go.Bar(
        x=labels,
        y=valores,
        marker_color=cores,
        text=[f"{v:.1f}" for v in valores],
        textposition="outside",
    ))
    fig.update_layout(
        yaxis_title="Pontuação normalizada (0–100)",
        yaxis_range=[0, 115],
        height=260,
        margin=dict(t=10, b=10, l=10, r=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _painel_detalhe(row: pd.Series, origem: str) -> None:
    """Renderiza o painel de detalhe de um município."""
    municipio = row["municipio"]
    ranking = int(row["ranking"])
    escore = float(row["escore"])

    if origem == "mapa":
        st.info(f"Município selecionado no mapa: **{municipio}**")
    elif origem == "sidebar":
        st.caption(f"Selecionado via filtro: **{municipio}**")
    else:
        st.caption(f"Município de maior prioridade: **{municipio}**")

    st.markdown(f"### {municipio} &nbsp; <small>#{ranking}° lugar</small>", unsafe_allow_html=True)
    st.metric("Escore de priorização", f"{escore:.1f} / 100")

    st.plotly_chart(_grafico_indicadores(row), use_container_width=True)

    col_a, col_b = st.columns(2)

    fam_assentadas = row.get("familias_assentadas_total")
    fam_tituladas = row.get("familias_tituladas_total")
    fam_nao_tituladas = (
        (float(fam_assentadas or 0) - float(fam_tituladas or 0))
        if (fam_assentadas and not pd.isna(fam_assentadas))
        else None
    )

    col_a.metric(
        "Fam. assentadas (SIPRA)",
        _fmt(fam_assentadas) if (fam_assentadas and not pd.isna(fam_assentadas) and float(fam_assentadas) > 0) else "—",
    )
    col_a.metric(
        "Fam. sem titulação",
        _fmt(fam_nao_tituladas) if fam_nao_tituladas is not None and fam_nao_tituladas > 0 else "—",
    )

    area_total = row.get("area_rural_ha")
    area_cert = row.get("area_certificada_ha")
    col_b.metric(
        "Área total (ha)",
        _fmt(area_total) if (area_total and not pd.isna(area_total)) else "—",
    )
    col_b.metric(
        "Área certificada SIGEF (ha)",
        _fmt(area_cert) if (area_cert and not pd.isna(area_cert) and float(area_cert) > 0) else "—",
    )

    n_proc = row.get("n_processos")
    i3 = row.get("i3_por_10k")
    st.metric(
        "Processos possessórios (TJPE)",
        _fmt(n_proc) if (n_proc and not pd.isna(n_proc) and float(n_proc) > 0) else "—",
    )
    st.metric(
        "Processos / 10k habitantes",
        f"{float(i3):.2f}" if (i3 and not pd.isna(i3) and float(i3) > 0) else "—",
    )


def main():
    cfg = _load_config()
    uf = cfg["geo"]["uf"]

    # ── Session state para município selecionado ──────────────────────────────
    if "mun_selecionado" not in st.session_state:
        st.session_state["mun_selecionado"] = None
    if "origem_selecao" not in st.session_state:
        st.session_state["origem_selecao"] = "default"

    # ── Sidebar ───────────────────────────────────────────────────────────────
    st.sidebar.markdown(
        f"""
        <div style="background:linear-gradient(135deg,#1351b4,#071d41);
                    padding:14px 16px;border-radius:8px;margin-bottom:12px">
            <div style="color:#fff;font-size:11px;font-weight:600;
                        letter-spacing:.08em;opacity:.8">DADOS ABERTOS</div>
            <div style="color:#fff;font-size:18px;font-weight:700;
                        margin-top:4px">Radar Fundiário</div>
            <div style="color:#c9d3e0;font-size:11px;margin-top:4px">
                Estado: <b style="color:#fff">{uf}</b> &nbsp;|&nbsp; CGU 46/2026
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    dados, tem_geo = _load_dados(uf)

    if dados is None:
        st.error(
            f"Dados não encontrados em `data/processed/radar_fundiario_{uf}.csv`. "
            "Execute primeiro: `python -m src.pipeline`"
        )
        st.stop()

    df = dados if not tem_geo else pd.DataFrame(dados.drop(columns=["geometry"]))
    municipios_lista = sorted(df["municipio"].dropna().unique())

    # Selectbox do sidebar
    idx_default = 0
    if st.session_state["mun_selecionado"] and st.session_state["mun_selecionado"] in municipios_lista:
        idx_default = municipios_lista.index(st.session_state["mun_selecionado"]) + 1

    municipio_sidebar = st.sidebar.selectbox(
        "Selecionar município",
        ["(todos)"] + municipios_lista,
        index=idx_default,
        key="sidebar_select",
    )

    # Se o sidebar mudou, tem prioridade sobre o clique no mapa
    if municipio_sidebar != "(todos)":
        if municipio_sidebar != st.session_state.get("mun_selecionado"):
            st.session_state["mun_selecionado"] = municipio_sidebar
            st.session_state["origem_selecao"] = "sidebar"

    top_n = st.sidebar.slider("Top N municípios na tabela", 5, len(df), min(30, len(df)))

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        "**Pesos do escore**\n"
        f"- SIPRA (titulação): {cfg['pesos']['sipra']:.0%}\n"
        f"- SIGEF (certificação): {cfg['pesos']['sigef']:.0%}\n"
        f"- DataJud (litígio): {cfg['pesos']['datajud']:.0%}\n"
    )
    st.sidebar.caption("Edite `config.yaml` para ajustar os pesos.")

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    st.title("Radar Fundiário — Priorização Territorial")
    st.markdown(
        f"Painel de priorização de municípios de **{uf}** para regularização fundiária, "
        "cruzando SIPRA/INCRA · SIGEF/INCRA · DataJud/CNJ."
    )

    # KPIs globais
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Municípios analisados", len(df))
    col2.metric(
        "Processos possessórios (TJPE)",
        f"{int(df['n_processos'].fillna(0).sum()):,}",
    )
    col3.metric(
        "Famílias em assentamentos",
        f"{int(df['familias_assentadas_total'].fillna(0).sum()):,}",
    )
    col4.metric(
        "Fam. sem titulação (est.)",
        f"{int((df['familias_assentadas_total'].fillna(0) - df['familias_tituladas_total'].fillna(0)).sum()):,}",
    )

    st.markdown("---")

    # ── Mapa + detalhe ────────────────────────────────────────────────────────
    col_mapa, col_detalhe = st.columns([3, 2])

    with col_mapa:
        st.subheader("Mapa de priorização")
        st.caption("Clique em um município para ver os detalhes no painel ao lado.")

        if tem_geo:
            mapa = _mapa_coroplético(dados)
            mapa_data = st_folium(
                mapa,
                height=500,
                use_container_width=True,
                returned_objects=["last_object_clicked_tooltip"],
                key="mapa_principal",
            )

            # Capturar clique no mapa
            tooltip_clicado = mapa_data.get("last_object_clicked_tooltip") if mapa_data else None
            if tooltip_clicado and tooltip_clicado in municipios_lista:
                if tooltip_clicado != st.session_state.get("mun_selecionado"):
                    st.session_state["mun_selecionado"] = tooltip_clicado
                    st.session_state["origem_selecao"] = "mapa"
                    st.rerun()

        else:
            st.info("GeoJSON não encontrado — execute `python -m src.pipeline` para gerar as geometrias.")
            fig_scatter = px.scatter(
                df.sort_values("ranking"),
                x="i2_pct_nao_certificada",
                y="i1_pct_nao_tituladas",
                size=df["n_processos"].fillna(1).clip(1),
                color="escore",
                hover_name="municipio",
                color_continuous_scale="YlOrRd",
                labels={
                    "i1_pct_nao_tituladas": "I1 – % Fam. não tituladas",
                    "i2_pct_nao_certificada": "I2 – % Área não certificada",
                },
            )
            st.plotly_chart(fig_scatter, use_container_width=True)

    with col_detalhe:
        st.subheader("Detalhe do município")

        mun = st.session_state.get("mun_selecionado")
        origem = st.session_state.get("origem_selecao", "default")

        if mun and mun in municipios_lista:
            row = df[df["municipio"] == mun].iloc[0]
        else:
            row = df.sort_values("ranking").iloc[0]
            origem = "default"

        _painel_detalhe(row, origem)

    st.markdown("---")

    # ── Tabela de ranking ─────────────────────────────────────────────────────
    st.subheader(f"Top {top_n} municípios prioritários")
    df_top = df.sort_values("ranking").head(top_n).copy()

    # Formatar colunas numéricas para exibição
    df_top["escore"] = df_top["escore"].round(1)
    df_top["i1_pct_nao_tituladas"] = df_top["i1_pct_nao_tituladas"].round(1)
    df_top["i2_pct_nao_certificada"] = df_top["i2_pct_nao_certificada"].round(1)
    df_top["i3_por_10k"] = df_top["i3_por_10k"].round(2)
    df_top["n_processos"] = df_top["n_processos"].fillna(0).astype(int)
    df_top["familias_assentadas_total"] = df_top["familias_assentadas_total"].fillna(0).astype(int)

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

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Baixar dados completos (CSV)",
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
