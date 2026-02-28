import streamlit as st
from pathlib import Path
from src import categorize

st.set_page_config(page_title="Cashflow Analytics")
st.title("💰 Финансовая аналитика Cashflow")

user = st.sidebar.text_input("Имя пользователя")
if not user:
    st.info("Введите имя пользователя в боковой панели")
    st.stop()

master = Path(__file__).parent.parent / "users" / user / "master.csv"
if not master.exists():
    st.error("Нет данных для этого пользователя. Сначала загрузите CSV через main_cashflow.py")
    st.stop()

# Загрузка и подготовка
df = categorize.load_and_filter(master)
summary = categorize.summary_by_category_and_month(df)

# Таблица
st.header("Расходы/доходы по месяцам и категориям")
st.dataframe(summary)

# График динамики расходов
st.header("Динамика суммарных расходов по дням")
daily = (
    df.groupby("Дата операции")["Сумма"]
    .sum()
    .abs()
)
st.line_chart(daily)
