# src/generate.py

import pandas as pd
from pathlib import Path
import traceback
from .categorize import load_and_filter, summary_by_category_and_month
from ML.forecast import forecast_expenses_periods

def _col_letter(n: int) -> str:
    """Преобразует 1-индексированный номер столбца в букву Excel (A, B, …, Z, AA…)."""
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result

def create(user_dir: Path):
    """
    1) Загружает и фильтрует master.csv
    2) Строит лист «ДоходыРасходы» (месячный)
    3) Строит лист «РасходыКатегории» (месячный)
    4) Строит лист «Краткие прогнозы расходов» (день → 3 коротких периода)
    """
    try:
        print("=== Начало create() ===")
        master_path = user_dir / "master.csv"
        print(f"  Проверяем наличие master.csv: {master_path}")
        if not master_path.exists():
            raise FileNotFoundError(f"master.csv не найден по пути {master_path}")

        # Загрузка и фильтрация
        print("  Загружаем и фильтруем master.csv через load_and_filter()")
        df = load_and_filter(master_path)
        print(f"  Исторических строк после фильтрации: {len(df)}")

        # --- Лист «ДоходыРасходы» (месячный) ---
        print("1) Формируем лист «ДоходыРасходы»")
        df_m = df.set_index("Дата операции")
        inc = df_m[df_m["Сумма"] > 0].groupby("Месяц")["Сумма"].sum()
        exp = df_m[df_m["Сумма"] < 0].groupby("Месяц")["Сумма"].sum().abs()
        idx = inc.index.union(exp.index).sort_values()
        print(f"   Месяцы (PeriodIndex) для доходов/расходов: {idx}")
        months_str = idx.astype(str)  # PeriodIndex → "YYYY-MM"
        df_inc = pd.DataFrame({
            "Месяц":  months_str.values,
            "Доходы": inc.reindex(idx, fill_value=0).values,
            "Расходы": exp.reindex(idx, fill_value=0).values
        })
        print(f"   df_inc сформирован, shape: {df_inc.shape}")

        # --- Лист «РасходыКатегории» (месячный) ---
        print("2) Формируем лист «РасходыКатегории»")
        summary = summary_by_category_and_month(df)
        print(f"   Cтрок в summary: {len(summary)}, dtype «Месяц»: {summary['Месяц'].dtype}")
        pivot_df = summary.copy()
        pivot_df["Месяц"] = pivot_df["Месяц"].astype(str)  # PeriodIndex → "YYYY-MM"
        pivot = (
            pivot_df
            .pivot(index="Месяц", columns="Категория", values="Сумма")
            .fillna(0)
            .reset_index()
        )
        print(f"   pivot сформирован, columns: {list(pivot.columns)}, shape: {pivot.shape}")

        # --- Лист «Краткие прогнозы расходов» (3 периода) ---
        print("3) Формируем лист «Краткие прогнозы расходов»")
        try:
            df_short_fc = forecast_expenses_periods(df)
            print(f"   forecast_expenses_periods вернул DataFrame, shape: {df_short_fc.shape}")
        except Exception:
            print("   !!! Ошибка при forecast_expenses_periods !!!")
            traceback.print_exc()
            df_short_fc = pd.DataFrame(columns=["Период", "Прогноз расходов"])
        print("   df_short_fc:")
        print(df_short_fc)

        # --- Запись в Excel-дашборд ---
        today_str = pd.Timestamp.today().strftime("%Y-%m-%d")
        excel_path = user_dir / "dashboards" / f"dashboard_{today_str}.xlsx"
        print(f"4) Записываем всё в Excel-дашборд: {excel_path}")
        with pd.ExcelWriter(excel_path, engine="xlsxwriter", datetime_format="yyyy-mm-dd") as writer:
            wb = writer.book
            num_fmt = wb.add_format({"num_format": '# ##0 "RUB"'})

            # Лист «ДоходыРасходы»
            df_inc.to_excel(writer, sheet_name="ДоходыРасходы", index=False)
            ws1 = writer.sheets["ДоходыРасходы"]
            n1 = len(df_inc)
            total1 = n1 + 1
            avg1 = n1 + 2
            ws1.set_column("B:C", None, num_fmt)
            ws1.write(total1, 0, "Итого")
            ws1.write_formula(total1, 1, f"=SUM(B2:B{total1})")
            ws1.write_formula(total1, 2, f"=SUM(C2:C{total1})")
            ws1.write(avg1, 0, "Среднее")
            ws1.write_formula(avg1, 1, f"=AVERAGE(B2:B{total1})")
            ws1.write_formula(avg1, 2, f"=AVERAGE(C2:C{total1})")
            chart1 = wb.add_chart({"type": "line"})
            chart1.add_series({
                "name":       "=ДоходыРасходы!$B$1",
                "categories": ["ДоходыРасходы", 1, 0, n1, 0],
                "values":     ["ДоходыРасходы", 1, 1, n1, 1],
            })
            chart1.add_series({
                "name":       "=ДоходыРасходы!$C$1",
                "categories": ["ДоходыРасходы", 1, 0, n1, 0],
                "values":     ["ДоходыРасходы", 1, 2, n1, 2],
            })
            chart1.set_title({"name": "Доходы и расходы по месяцам"})
            chart1.set_x_axis({"name": "Месяц", "date_axis": False})
            chart1.set_y_axis({"name": "Сумма, ₽"})
            ws1.insert_chart("E2", chart1, {"x_scale": 1.3, "y_scale": 1.3})
            ws1.conditional_format(f"B2:C{total1 - 1}", {
                "type": "3_color_scale",
                "min_color": "#F8696B", "mid_color": "#FFEB84", "max_color": "#63BE7B",
            })

            # Лист «РасходыКатегории»
            pivot.to_excel(writer, sheet_name="РасходыКатегории", index=False)
            ws2 = writer.sheets["РасходыКатегории"]
            n2 = len(pivot)
            total2 = n2 + 1
            avg2 = n2 + 2
            last_col = _col_letter(pivot.shape[1])
            ws2.set_column(f"B:{last_col}", None, num_fmt)
            ws2.write(total2, 0, "Итого")
            for i in range(1, pivot.shape[1]):
                col = _col_letter(i + 1)
                ws2.write_formula(total2, i, f"=SUM({col}2:{col}{total2})")
            ws2.write(avg2, 0, "Среднее")
            for i in range(1, pivot.shape[1]):
                col = _col_letter(i + 1)
                ws2.write_formula(avg2, i, f"=AVERAGE({col}2:{col}{avg2})")
            chart2 = wb.add_chart({"type": "line"})
            for i in range(1, pivot.shape[1]):
                chart2.add_series({
                    "name":       ["РасходыКатегории", 0, i],
                    "categories": ["РасходыКатегории", 1, 0, n2, 0],
                    "values":     ["РасходыКатегории", 1, i, n2, i],
                })
            chart2.set_title({"name": "Динамика расходов по категориям"})
            chart2.set_x_axis({"name": "Месяц", "date_axis": False})
            chart2.set_y_axis({"name": "Сумма, ₽"})
            ws2.insert_chart("E2", chart2, {"x_scale": 1.3, "y_scale": 1.3})
            ws2.conditional_format(
                first_row=1, first_col=1,
                last_row=total2 - 1, last_col=pivot.shape[1] - 1,
                options={
                    "type": "3_color_scale",
                    "min_color": "#F8696B", "mid_color": "#FFEB84", "max_color": "#63BE7B",
                }
            )

            # Лист «Краткие прогнозы расходов»
            df_short_fc.to_excel(writer, sheet_name="Краткие прогнозы расходов", index=False)
            ws3 = writer.sheets["Краткие прогнозы расходов"]
            ws3.set_column("B:B", None, num_fmt)

        print(f"   Excel-дашборд сохранён: {excel_path}")
        print("=== Конец create() ===")

    except Exception:
        print("!!! Произошла ошибка внутри create() !!!")
        traceback.print_exc()
        raise
