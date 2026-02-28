# ML/forecast.py

import pandas as pd
import calendar
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tools.sm_exceptions import ConvergenceWarning
import warnings

warnings.filterwarnings("ignore", category=ConvergenceWarning)
warnings.filterwarnings("ignore", message="No frequency information.*")

def forecast_expenses_periods(df: pd.DataFrame) -> pd.DataFrame:
    """
    Прогноз «коротких» периодов (3 отрезка внутри месяца) на основе Holt–Winters
    прогноза месячных расходов.

    Алгоритм:
      1) Берёт df из load_and_filter (уже c колонкой 'Месяц').
      2) Агрегирует месячные расходы (abs(Сумма<0)) по PeriodIndex freq='M'.
      3) Строит прогноз Holt–Winters на 2 следующих месяца (текущий неполный и следующий).
      4) Разбивает каждый из трёх коротких периодов (сегодня→5, 6→20, 21→5 следующего)
         на части, беря pro-rata от месячных прогнозов:
             pro-rata = forecast_month × (кол-во дней в части) / (кол-во дней в месяце).
      5) Возвращает DataFrame с колонками ['Период','Прогноз расходов'] (3 строки).
    """
    # 1) Убедимся, что есть колонка 'Месяц'
    if "Месяц" not in df.columns:
        raise ValueError("Входной DataFrame должен содержать колонку 'Месяц' (Period).")

    # 2) Агрегируем фактические расходы по месяцам
    series_month = (
        df[df["Сумма"] < 0]
        .groupby("Месяц")["Сумма"]
        .sum()
        .abs()
    )
    # Если нет данных за расходы, делаем серию с одним нулём на текущий месяц
    today = pd.Timestamp.today().normalize()
    current_period = today.to_period("M")
    if series_month.empty:
        series_month = pd.Series([0.0], index=[current_period])

    # Отфильтруем только полностью завершённые месяцы для построения модели
    hist = series_month[series_month.index < current_period].copy()
    # Если завершённых месяцев меньше 2, просто сбрасываем текущий в hist
    if len(hist) < 2:
        hist = series_month.copy()
    hist = hist.sort_index()

    # 3) Строим Holt–Winters на уровне месяца (add trend, seasonal=12 если достаточно данных)
    use_seasonal = len(hist) >= 24
    seasonal = "add" if use_seasonal else None
    seasonal_periods = 12 if use_seasonal else None

    try:
        model = ExponentialSmoothing(
            hist,
            trend="add",
            seasonal=seasonal,
            seasonal_periods=seasonal_periods,
            initialization_method="estimated"
        )
        fit = model.fit(optimized=True)
    except Exception:
        model = ExponentialSmoothing(
            hist,
            trend="add",
            seasonal=None,
            initialization_method="estimated"
        )
        fit = model.fit(optimized=True)

    forecast_months = fit.forecast(2)  # два следующих периода (freq='M')
    # forecast_months.index — PeriodIndex, первые — следующий после последнего hist

    # Если hist концится раньше текущего, возможно forecast_months[0] = current_period
    # Приведём index к ожидаемому: текущий и следующий
    # Найдём last_hist = hist.index.max()
    last_hist = hist.index.max()
    expected_current = last_hist + 1  # если last_hist < current_period, то first forecast = current_period
    if expected_current != current_period:
        # Перезапишем индекс так, чтобы первые два — current_period и current_period+1
        forecast_index = pd.period_range(start=current_period, periods=2, freq="M")
        forecast_vals = pd.Series(forecast_months.values, index=forecast_index)
    else:
        forecast_vals = forecast_months.copy()
        # если forecast_months.index[0] == current_period, всё ок

    # 4) Определяем границы трёх коротких периодов
    year, month = today.year, today.month
    first_end = today.replace(day=5)
    second_start = today.replace(day=6)
    second_end = today.replace(day=20)
    third_start = today.replace(day=21) if today.day <= 20 else today
    if month == 12:
        third_end = today.replace(year=year+1, month=1, day=5)
    else:
        third_end = today.replace(month=month+1, day=5)

    # Функция pro-rata для части месяца
    def _pro_rata_for(period: pd.Period, days: int) -> float:
        if period not in forecast_vals.index:
            return 0.0
        month_total = float(forecast_vals.loc[period])
        days_in_month = calendar.monthrange(period.year, period.month)[1]
        return month_total * (days / days_in_month)

    def _sum_for(start: pd.Timestamp, end: pd.Timestamp) -> float:
        total = 0.0
        ptr = start
        while ptr <= end:
            p = ptr.to_period("M")
            last_day = pd.Timestamp(p.to_timestamp(how="end")).normalize()
            part_end = min(last_day, end)
            days_cnt = (part_end - ptr).days + 1
            total += _pro_rata_for(p, days_cnt)
            ptr = part_end + pd.Timedelta(days=1)
        return total

    # 5) Собираем результаты
    periods = [
        (today, first_end),
        (second_start, second_end),
        (third_start, third_end)
    ]
    data = []
    for start, end in periods:
        if end < start:
            val = 0.0
        else:
            val = _sum_for(start, end)
        label = f"{start.strftime('%Y-%m-%d')} – {end.strftime('%Y-%m-%d')}"
        data.append({"Период": label, "Прогноз расходов": val})

    return pd.DataFrame(data)
