import pandas as pd
import shutil
from pathlib import Path
import tkinter as tk
from tkinter.filedialog import askopenfilename

def load_for_user(username: str):
    """
    1) Открывает диалог для выбора CSV/XLSX-файла со свежими транзакциями
    2) Копирует выбранный файл в users/<user>/data/, пропуская, если это тот же файл
    3) Объединяет его с существующим master.csv (если есть)
    4) Удаляет полные дубли по всем колонкам
    5) Сортирует по дате операции и сохраняет обратно в master.csv
    """
    project_root = Path(__file__).parent.parent
    user_dir = project_root / "users" / username
    data_dir = user_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1) выбираем файл
    root = tk.Tk()
    root.withdraw()
    file_path = askopenfilename(
        title="Выберите CSV или Excel файл",
        filetypes=[("CSV", "*.csv"), ("Excel", "*.xls;*.xlsx")]
    )
    if not file_path:
        print("Файл не выбран, отмена.")
        return

    # 2) копируем файл в data/, пропуская, если путь совпадает
    src = Path(file_path).resolve()
    dest = data_dir / src.name
    dest_resolved = dest.resolve()
    if src != dest_resolved:
        shutil.copy(file_path, dest)
        print(f"Файл скопирован в {dest}")
    else:
        print("Источник и назначение совпадают; копирование пропущено.")

    # 3) читаем новый и старый master
    if dest.suffix.lower() in [".xls", ".xlsx"]:
        df_new = pd.read_excel(dest, parse_dates=["Дата операции"], dayfirst=True, decimal=",")
    else:
        df_new = pd.read_csv(dest, sep=";", decimal=",", parse_dates=["Дата операции"], dayfirst=True)

    master_path = user_dir / "master.csv"
    if master_path.exists():
        df_master = pd.read_csv(master_path, sep=";", decimal=",", parse_dates=["Дата операции"], dayfirst=True)
        df_all = pd.concat([df_master, df_new], ignore_index=True)
    else:
        df_all = df_new

    # 4) удаляем полные дубли по всем колонкам
    before = len(df_all)
    df_all = df_all.drop_duplicates(keep="first")
    after = len(df_all)
    print(f"Удалено дубликатов: {before - after}")

    # 5) сортируем по дате операции и сохраняем
    df_all = df_all.sort_values("Дата операции")
    df_all.to_csv(master_path, sep=";", decimal=",", index=False)
    print(f"master.csv обновлён: {master_path} ({after} записей всего)")
