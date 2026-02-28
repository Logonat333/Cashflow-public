# load_data.py

import pandas as pd
import shutil
from shutil import SameFileError
from pathlib import Path
import tkinter as tk
from tkinter.filedialog import askopenfilename

def load_for_user(username: str):
    """
    1) Открывает диалог для выбора CSV/XLSX-файла
    2) Копирует его в users/<username>/data/, пропуская, если это тот же файл
    3) Сливает с master.csv, удаляет дубли, сортирует и сохраняет master.csv
    """
    # Теперь project_root = папка, где лежит load_data.py (то есть Cashflow/)
    project_root = Path(__file__).parent
    user_dir     = project_root / "users" / username
    data_dir     = user_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1) Выбор файла
    root = tk.Tk()
    root.withdraw()
    file_path = askopenfilename(
        title="Выберите CSV или Excel",
        filetypes=[
            ("CSV", "*.csv"),
            ("Excel", ("*.xls", "*.xlsx"))
        ]
    )
    if not file_path:
        print("Файл не выбран, отмена.")
        return

    src_path  = Path(file_path)
    dest_path = data_dir / src_path.name

    # 2) Копирование, пропуская SameFileError
    try:
        shutil.copy2(src_path, dest_path)
        print(f"Файл скопирован в {dest_path}")
    except SameFileError:
        print("Источник и назначение совпадают; копирование пропущено.")

    # 3) Чтение нового фрейма
    if dest_path.suffix.lower() in [".xls", ".xlsx"]:
        df_new = pd.read_excel(dest_path)
        # поправляем формат даты и десятичный разделитель, если нужно
        if "Дата операции" in df_new.columns:
            df_new["Дата операции"] = pd.to_datetime(
                df_new["Дата операции"], dayfirst=True, errors="coerce"
            )
    else:
        df_new = pd.read_csv(
            dest_path,
            sep=";",
            decimal=",",
            parse_dates=["Дата операции"],
            dayfirst=True
        )

    # 4) Слияние с master.csv
    master_path = user_dir / "master.csv"
    if master_path.exists():
        df_master = pd.read_csv(
            master_path,
            sep=";",
            decimal=",",
            parse_dates=["Дата операции"],
            dayfirst=True
        )
        df_all = pd.concat([df_master, df_new], ignore_index=True)
    else:
        df_all = df_new

    # 5) Удаление полных дубликатов и сортировка
    before = len(df_all)
    df_all = df_all.drop_duplicates(keep="first")
    after = len(df_all)
    print(f"Удалено дублей: {before - after}")
    df_all = df_all.sort_values("Дата операции")

    # 6) Сохранение master.csv именно в users/<username>/
    df_all.to_csv(
        master_path,
        sep=";",
        decimal=",",
        index=False
    )
    print(f"master.csv обновлён: {master_path} ({after} записей всего)")
