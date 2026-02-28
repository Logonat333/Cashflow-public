import pandas as pd
import re
from pathlib import Path

# Полные совпадения в «Описание операции» для исключения
IGNORED_DESC = ["Между своими счетами"]
# Подстроки в описании операции для исключения
IGNORED_SUBSTR = ["в рамках услуги Копилк"]
# Подстрока для переклассификации «ЛЕНТА»
LENTA_SUBSTR = "ЛЕНТА"
# Подстрока для переклассификации «CITYDRIVE»
CITYDRIVE_SUBSTR = "CITYDRIVE"
# Описания, которые даже при встречаемости ≥2 должны оставаться в «Прочие расходы»
OVERRIDE_OTHER = [
    "Комиссия за перевод СБП",
    "Нэсп без идентификации Д"
]

def _sanitize(desc: str) -> str:
    """
    Оставляет только буквы, цифры и пробелы; всё прочее заменяет на '_'
    """
    return re.sub(r"[^\wА-Яа-я ]", "_", desc)

def load_and_filter(master_path: Path) -> pd.DataFrame:
    """
    1) Читает master.csv, сразу парсит «Дата операции» как datetime
    2) Удаляет дубли, ненужные строки
    3) Корректирует «Сумма», добавляет Period «Месяц»
    4) Переклассифицирует «ЛЕНТА» → «Продукты»
    5) Переклассифицирует «CITYDRIVE» → «Транспорт»
    6) Расширяет категории «Прочие расходы» (кроме OVERRIDE_OTHER) и «Финансовые операции»
    """
    # 1) Читаем master.csv, парсим «Дата операции» напрямую
    df = pd.read_csv(
        master_path,
        sep=";",
        decimal=",",
        parse_dates=["Дата операции"],
        dayfirst=True
    )

    # Отбрасываем строки, где «Дата операции» не datetime
    df = df.dropna(subset=["Дата операции"])

    # 2) Удаляем полные дубли (включая по дате)
    df = df.drop_duplicates(keep="first")

    # 3) Исключаем ненужные операции по описанию
    df = df[~df["Описание операции"].isin(IGNORED_DESC)]
    pattern = "|".join(re.escape(s) for s in IGNORED_SUBSTR)
    df = df[~df["Описание операции"].str.contains(pattern, na=False)]

    # 4) Преобразуем «Сумма» в float и корректируем знак
    df["Сумма"] = (
        df["Сумма"].astype(str)
                  .str.replace(",", ".")
                  .astype(float)
    )
    df.loc[df["Тип"] == "Списание", "Сумма"] *= -1

    # 5) Добавляем колонку «Месяц» как PeriodIndex по месяцу
    df["Месяц"] = pd.to_datetime(df["Дата операции"], errors="coerce").dt.to_period("M")

    # 6) Начальные расширённые категории = текущее значение «Категория»
    df["Категория_расш"] = df["Категория"]

    # 7) Все операции «Финансовые операции», где в описании есть «ЛЕНТА» → «Продукты»
    mask_lenta = (
        (df["Категория"] == "Финансовые операции") &
        df["Описание операции"].str.contains(LENTA_SUBSTR, case=False, na=False)
    )
    df.loc[mask_lenta, "Категория"] = "Продукты"
    df.loc[mask_lenta, "Категория_расш"] = "Продукты"

    # 8) Все расходы (Сумма<0), где в описании есть «CITYDRIVE» → «Транспорт»
    mask_citydrive = (
        df["Описание операции"].str.contains(CITYDRIVE_SUBSTR, case=False, na=False) &
        (df["Сумма"] < 0)
    )
    df.loc[mask_citydrive, "Категория"] = "Транспорт"
    df.loc[mask_citydrive, "Категория_расш"] = "Транспорт"

    # 9) Расширение «Прочие расходы»: если описание встречается ≥2 раз,
    #    и при этом не в списке OVERRIDE_OTHER,
    #    то присваиваем «Прочие расходы «<очищённое описание>»»
    mask_other = df["Категория"] == "Прочие расходы"
    counts_other = df.loc[mask_other, "Описание операции"].value_counts()
    for desc, cnt in counts_other.items():
        if cnt >= 2 and desc not in OVERRIDE_OTHER:
            safe = _sanitize(desc)
            sel = mask_other & (df["Описание операции"] == desc)
            df.loc[sel, "Категория_расш"] = f'Прочие расходы «{safe}»'

    # 10) Переопределяем OVERRIDE_OTHER: любые такие описания → ровно «Прочие расходы»
    mask_override = (
        df["Описание операции"].isin(OVERRIDE_OTHER) &
        (df["Категория"] == "Прочие расходы")
    )
    df.loc[mask_override, "Категория_расш"] = "Прочие расходы"

    # 11) Расширение «Финансовые операции»: если описание встречается ≥5 раз,
    #     то присваиваем «Финансовые операции «<очищённое описание>»»
    mask_fin = df["Категория"] == "Финансовые операции"
    counts_fin = df.loc[mask_fin, "Описание операции"].value_counts()
    for desc, cnt in counts_fin.items():
        if cnt >= 5:
            safe = _sanitize(desc)
            sel = mask_fin & (df["Описание операции"] == desc)
            df.loc[sel, "Категория_расш"] = f'Финансовые операции «{safe}»'

    return df

def summary_by_category_and_month(df: pd.DataFrame) -> pd.DataFrame:
    """
    Группирует расходы (Сумма<0) по ('Месяц','Категория_расш'),
    суммирует (abs) и возвращает DataFrame ['Месяц','Категория','Сумма'].
    """
    # Убедимся, что «Месяц» Period; если нет — конвертируем
    if not pd.api.types.is_period_dtype(df["Месяц"]):
        df["Месяц"] = pd.to_datetime(df["Месяц"].astype(str), errors="coerce").dt.to_period("M")

    summary = (
        df[df["Сумма"] < 0]
          .groupby(["Месяц", "Категория_расш"], observed=False)["Сумма"]
          .sum()
          .abs()
          .reset_index()
    )
    return summary.rename(columns={"Категория_расш": "Категория"})
