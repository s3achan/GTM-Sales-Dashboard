import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import warnings
warnings.filterwarnings("ignore", message=".*deprecated.*config.*")

# ------------------------------------------------------------------
# CONFIG
# ------------------------------------------------------------------
st.set_page_config(page_title="GTM Sales Dashboard", layout="wide")

# ------------------------------------------------------------------
# LOAD DATA – robust for any encoding / column-case
# ------------------------------------------------------------------
@st.cache_data
def load_data(file_path_or_buffer):
    # Try a few common encodings
    encodings = ["utf-8", "cp1252", "latin1", "iso-8859-1"]
    df = None
    for enc in encodings:
        try:
            df = pd.read_csv(file_path_or_buffer, encoding=enc, low_memory=False)
            st.caption(f"Loaded with encoding: **{enc}**")
            break
        except Exception:
            continue
    if df is None:
        st.error("Could not read the CSV with any common encoding.")
        return pd.DataFrame()

    # ---- Clean column names ------------------------------------------------
    df.columns = (
        df.columns.str.strip()
        .str.replace(r"ï»¿", "", regex=True)   # BOM artifact
        .str.upper()                         # work in upper-case for simplicity
    )

    # ---- Find DATE column --------------------------------------------------
    date_col = next(
        (c for c in df.columns if "ORDERDATE" in c), None
    )
    if not date_col:
        st.error("No ORDERDATE column found. Available columns:\n" + ", ".join(df.columns))
        return pd.DataFrame()
    df = df.rename(columns={date_col: "ORDERDATE"})
    df["ORDERDATE"] = pd.to_datetime(df["ORDERDATE"], errors="coerce")
    df = df.dropna(subset=["ORDERDATE"])

    # ---- Compute REVENUE ----------------------------------------------------
    qty_col = next((c for c in df.columns if "QUANTITYORDERED" in c), None)
    price_col = next((c for c in df.columns if "PRICEEACH" in c), None)

    if qty_col and price_col:
        df["QUANTITYORDERED"] = pd.to_numeric(df[qty_col], errors="coerce").fillna(0)
        df["PRICEEACH"] = pd.to_numeric(df[price_col], errors="coerce").fillna(0)
        df["REVENUE"] = df["QUANTITYORDERED"] * df["PRICEEACH"]
    else:
        df["REVENUE"] = 0
        st.warning("Quantity/Price columns missing → revenue set to 0.")

    # ---- Territory column ---------------------------------------------------
    terr_col = next((c for c in df.columns if c == "TERRITORY"), None)

    st.success(f"Loaded **{len(df):,}** rows – ready to explore!")
    return df, terr_col


# ------------------------------------------------------------------
# UI – file uploader (works locally + on Streamlit Cloud)
# ------------------------------------------------------------------
uploaded_file = st.file_uploader("Upload **sales_data_sample.csv**", type=["csv"])

if uploaded_file:
    df, terr_col = load_data(uploaded_file)
else:
    # fallback for local testing – place the CSV next to app.py
    try:
        df, terr_col = load_data("sales_data_sample.csv")
    except Exception:
        st.info("Upload a CSV or put `sales_data_sample.csv` in the same folder.")
        st.stop()

# ------------------------------------------------------------------
# FILTERS
# ------------------------------------------------------------------
st.sidebar.header("Filters")

# Territory filter (the column exists in the sample)
if terr_col:
    territories = df[terr_col].dropna().unique()
    selected_terr = st.sidebar.multiselect(
        "Territory", options=territories, default=territories[:3]
    )
else:
    selected_terr = None
    st.sidebar.info("No TERRITORY column – skipping filter.")

# Date range filter
min_date = df["ORDERDATE"].min().date()
max_date = df["ORDERDATE"].max().date()
date_range = st.sidebar.date_input(
    "Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

# ------------------------------------------------------------------
# APPLY FILTERS
# ------------------------------------------------------------------
mask = (df["ORDERDATE"].dt.date >= date_range[0]) & (df["ORDERDATE"].dt.date <= date_range[1])
if selected_terr is not None:
    mask &= df[terr_col].isin(selected_terr)
filtered = df[mask].copy()

if filtered.empty:
    st.warning("No data matches the selected filters.")
    st.stop()

# ------------------------------------------------------------------
# KPI ROW
# ------------------------------------------------------------------
col1, col2, col3, col4 = st.columns(4)
total_rev = filtered["REVENUE"].sum()
col1.metric("Total Revenue", f"${total_rev:,.0f}")

orders = len(filtered)
col2.metric("Orders", f"{orders:,}")

avg_order = total_rev / orders if orders else 0
col3.metric("Avg Order Value", f"${avg_order:,.2f}")

growth = (
    (filtered["REVENUE"].sum() / df["REVENUE"].sum() - 1) * 100
    if df["REVENUE"].sum() else 0
)
col4.metric("Revenue vs All Data", f"{growth:+.1f}%")

# ------------------------------------------------------------------
# CHARTS
# ------------------------------------------------------------------
st.subheader("Revenue by Territory")
if terr_col:
    terr_rev = (
        filtered.groupby(terr_col)["REVENUE"]
        .sum()
        .reset_index()
        .sort_values("REVENUE", ascending=False)
    )
    fig_terr = px.bar(
        terr_rev,
        x=terr_col,
        y="REVENUE",
        color="REVENUE",
        color_continuous_scale="Blues",
        title="Revenue per Territory",
    )
    st.plotly_chart(fig_terr, width="stretch", config={'responsive': True})
else:
    st.info("No territory data to chart.")

st.subheader("Monthly Revenue Trend")
monthly = (
    filtered.resample("ME", on="ORDERDATE")["REVENUE"]
    .sum()
    .reset_index()
)
fig_trend = px.line(
    monthly,
    x="ORDERDATE",
    y="REVENUE",
    markers=True,
    title="Monthly Revenue",
)
st.plotly_chart(fig_trend, width='stretch')

# ------------------------------------------------------------------
# TOP 10 PERFORMERS
# ------------------------------------------------------------------
st.subheader("Top 10 Performers")
c1, c2 = st.columns(2)

with c1:
    top_prod = (
        filtered.groupby("PRODUCTLINE")["REVENUE"]
        .sum()
        .nlargest(10)
        .reset_index()
    )
    fig_prod = px.bar(
        top_prod,
        x="REVENUE",
        y="PRODUCTLINE",
        orientation="h",
        title="Top 10 Product Lines",
        color="REVENUE",
        color_continuous_scale="Viridis",
    )
    st.plotly_chart(fig_prod, width="stretch")

with c2:
    top_cust = (
        filtered.groupby("CUSTOMERNAME")["REVENUE"]
        .sum()
        .nlargest(10)
        .reset_index()
    )
    st.dataframe(
        top_cust.style.format({"REVENUE": "${:,.0f}"}),
        width=True,
    )

# ------------------------------------------------------------------
# FOOTER
# ------------------------------------------------------------------
st.markdown("---")
st.caption(
    "Built for **OpenAI Analytics Engineer (GTM)** portfolio. "
    "Source: [Classic Models sample data](https://www.mysqltutorial.org/mysql-sample-database.aspx). "
    "Live demo on Streamlit Cloud."
)