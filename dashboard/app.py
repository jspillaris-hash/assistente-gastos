import os
import pandas as pd
import plotly.express as px
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Terminal de Gastos • Controle por Setor",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .stApp {
            background-color: #0e1117;
            color: #fafafa;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.75rem;
            font-weight: 700;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def obter_credenciais() -> tuple[str, str]:
    url = st.secrets.get("SUPABASE_URL", os.getenv("SUPABASE_URL", "")).strip()
    key = st.secrets.get(
        "SUPABASE_SERVICE_ROLE_KEY", os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    ).strip()
    return url, key


@st.cache_resource
def carregar_cliente_supabase(url: str, key: str):
    return create_client(url, key)


@st.cache_data(ttl=60)
def buscar_transacoes(url: str, key: str) -> pd.DataFrame:
    client = carregar_cliente_supabase(url, key)
    resposta = (
        client.table("transacoes")
        .select(
            "id, data_gasto, valor, descricao, setor, meio_pagamento, detalhes_pagamento, mensagem_original"
        )
        .order("data_gasto", desc=True)
        .order("id", desc=True)
        .execute()
    )
    dados = resposta.data or []
    if not dados:
        return pd.DataFrame(
            columns=[
                "id",
                "data_gasto",
                "valor",
                "descricao",
                "setor",
                "meio_pagamento",
                "detalhes_pagamento",
                "mensagem_original",
            ]
        )
    df = pd.DataFrame(dados)
    df["data_gasto"] = pd.to_datetime(df["data_gasto"], errors="coerce")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce").fillna(0.0)
    return df


st.title("Terminal de Gastos • Controle por Setor")
st.caption("Acompanhamento de despesas registadas no Supabase em modo escuro.")

supabase_url, supabase_key = obter_credenciais()

if not supabase_url or not supabase_key:
    st.warning(
        "Configure `SUPABASE_URL` e `SUPABASE_SERVICE_ROLE_KEY` nos Secrets do Streamlit para carregar os dados."
    )
    st.stop()

col_acao, _ = st.columns([1, 5])
with col_acao:
    if st.button("Atualizar dados", use_container_width=True):
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()

try:
    df = buscar_transacoes(supabase_url, supabase_key)
except Exception as erro:
    st.error(f"Não foi possível consultar a tabela `transacoes`: {erro}")
    st.stop()

if df.empty:
    st.info("Ainda não existem lançamentos na tabela `transacoes`.")
    st.stop()

st.sidebar.header("Filtros")
setores = sorted(df["setor"].dropna().unique().tolist())
meios = sorted(df["meio_pagamento"].dropna().unique().tolist())

setores_sel = st.sidebar.multiselect("Setor", options=setores, default=setores)
meios_sel = st.sidebar.multiselect("Meio de pagamento", options=meios, default=meios)

datas_validas = df["data_gasto"].dropna()
if not datas_validas.empty:
    data_min = datas_validas.min().date()
    data_max = datas_validas.max().date()
    intervalo = st.sidebar.date_input(
        "Período",
        value=(data_min, data_max),
        min_value=data_min,
        max_value=data_max,
    )
else:
    intervalo = ()

df_filtrado = df.copy()
if setores_sel:
    df_filtrado = df_filtrado[df_filtrado["setor"].isin(setores_sel)]
if meios_sel:
    df_filtrado = df_filtrado[df_filtrado["meio_pagamento"].isin(meios_sel)]
if isinstance(intervalo, tuple) and len(intervalo) == 2:
    d_ini, d_fim = intervalo
    df_filtrado = df_filtrado[
        (df_filtrado["data_gasto"].dt.date >= d_ini)
        & (df_filtrado["data_gasto"].dt.date <= d_fim)
    ]

total_gasto = float(df_filtrado["valor"].sum())
qtd_lancamentos = int(len(df_filtrado))
ticket_medio = total_gasto / qtd_lancamentos if qtd_lancamentos > 0 else 0.0
setor_top = (
    df_filtrado.groupby("setor")["valor"].sum().idxmax()
    if qtd_lancamentos > 0
    else "—"
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total gasto", f"R$ {total_gasto:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
m2.metric("Lançamentos", str(qtd_lancamentos))
m3.metric("Ticket médio", f"R$ {ticket_medio:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
m4.metric("Maior setor", setor_top)

por_setor = (
    df_filtrado.groupby("setor", as_index=False)["valor"]
    .sum()
    .sort_values("valor", ascending=False)
)

fig = px.bar(
    por_setor,
    x="setor",
    y="valor",
    template="plotly_dark",
    labels={"setor": "Setor", "valor": "Total (R$)"},
    title="Gastos por setor",
)
st.plotly_chart(fig, use_container_width=True)

st.subheader("Lançamentos")
tabela = df_filtrado.copy()
tabela["data_gasto"] = tabela["data_gasto"].dt.strftime("%d/%m/%Y")
st.dataframe(tabela, use_container_width=True, hide_index=True)
