import streamlit as st
import requests
import plotly.graph_objects as go
import pandas as pd

def call_api_with_retry(query: str, max_retries: int = 2):
    attempt = 0
    refined_query = query

    while attempt <= max_retries:
        res = requests.post(API_URL, json={"query": refined_query}).json()

        data = res["data"]
        validation = res["validation"]

        if not validation["should_retrieve_again"]:
            return res, attempt

        # refine query slightly
        refined_query = (
            query
            + " Provide only highly relevant, recent, factual market data."
        )

        attempt += 1

    # return last response even if still bad
    return res, attempt

API_URL = "http://localhost:80/analyze"

st.title("📈 Interactive Market Sentiment RAG App")
st.write("Analyze market sentiment and see predicted stock scenarios visually.")

query = st.text_input("Enter your market query:")

if query:
    with st.spinner("Analyzing..."):
        res, retries = call_api_with_retry(query)
        if retries > 0:
            st.info(f"🔁 Auto re-query triggered ({retries} retry)")
        data = res["data"]
        validation = res["validation"]

    # Overall sentiment
    st.subheader("📊 Overall Sentiment")
    st.metric("Sentiment Score", f"{data['sentiment']:.2f}")

    # fig_gauge = go.Figure(go.Indicator(
    #     mode="gauge+number",
    #     value=res["fear_greed"],
    #     title={"text": "Overall Fear / Greed Index"},
    #     gauge={"axis": {"range": [0, 100]}}
    # ))
    # st.plotly_chart(fig_gauge, key="fear_greed_gauge")

    st.subheader("💡 Scenario Description")
    # st.info(res["scenario_description"])

    st.subheader("💹 Affected Stocks")
    st.write(", ".join(data["symbols"]))

    # Split page into two columns
    col1, col2 = st.columns(2)

    for i, stock in enumerate(data["price_trends"]):
        # Prepare DataFrame
        df = pd.DataFrame({
            "Period": ["24h", "7d", "30d"],
            "Historical": [stock["pct_change_24h"], stock["pct_change_7d"], stock["pct_change_30d"]],
            "Predicted": [stock["future_24h"], stock["future_7d"], stock["future_30d"]]
        })

        # Alternate columns
        target_col = col1 if i % 2 == 0 else col2

        with target_col:
            st.subheader(f"{stock['symbol']}")

            # Line chart
            fig_line = go.Figure()
            fig_line.add_trace(go.Scatter(
                x=df["Period"], y=df["Historical"], mode="lines+markers", name="Historical", line=dict(color='blue')
            ))
            fig_line.add_trace(go.Scatter(
                x=df["Period"], y=df["Predicted"], mode="lines+markers", name="Predicted", line=dict(color='red', dash='dash')
            ))
            fig_line.update_layout(title=f"{stock['symbol']} Line Chart", yaxis_title="% Change")
            st.plotly_chart(fig_line, key=f"line_{i}")

            # Gauge for volatility / risk
            max_change = max(abs(df["Predicted"]))
            fig_gauge_stock = go.Figure(go.Indicator(
                mode="gauge+number",
                value=max_change,
                title={"text": f"{stock['symbol']} Predicted Volatility"},
                gauge={"axis": {"range": [0, max(10, max_change*1.2)]}, "bar": {"color": "red"}}
            ))
            st.plotly_chart(fig_gauge_stock, key=f"gauge_{i}")

    # Headlines
    st.subheader("📰 Relevant Headlines")
    for h in data["headlines"]:
        st.write("• " + h)

    
    st.subheader("🛡️ LLM Validation")

    st.metric("Relevance Score", f"{validation['relevance_score']:.2f}")

    if validation["issues"]:
        st.warning("Issues detected:")
        for issue in validation["issues"]:
            st.write("• " + issue)
    else:
        st.success("No validation issues detected")

    if validation["should_retrieve_again"]:
        st.error("⚠️ Retrieval should be re-run")


