#!/usr/bin/env python3
"""
Единый CLI:
  1) Загрузка новых данных      → load_data.load_for_user
  2) Генерация отчётов и дашборда → src.generate.create
"""

import sys
from pathlib import Path

import load_data
from src.generate import create

# USERS_DIR теперь внутри текущей директории (Cashflow/)
USERS_DIR = Path(__file__).parent / "users"

def main():
    # Шаг 0: выбор действия
    print("1) Загрузить новые транзакции")
    print("2) Сгенерировать отчёты и дашборд")
    choice = input("Выберите действие (1/2): ").strip()

    # Шаг 1: ввод имени
    username = input("Введите имя пользователя: ").strip()
    user_dir = USERS_DIR / username

    if choice == "1":
        # если нет пользователя — создаём структуру
        if not user_dir.exists():
            confirm = input(f"Пользователь «{username}» не найден. Создать? (y/n): ").strip().lower()
            if confirm != "y":
                print("Отмена.")
                sys.exit(0)
            # создаём каталоги data, reports, dashboards
            for sub in ("data", "reports", "dashboards"):
                (user_dir / sub).mkdir(parents=True, exist_ok=True)
            print(f"Папка для «{username}» создана.")

        try:
            load_data.load_for_user(username)
        except FileNotFoundError as e:
            print(f"Ошибка при загрузке: {e}")
            sys.exit(1)

        # После успешного копирования и обновления master.csv, сразу предлагаем сформировать отчёт
        while True:
            ans = input("Данные загружены. Сгенерировать отчёты и дашборд сейчас? (y/n): ").strip().lower()
            if ans == "y":
                try:
                    create(user_dir)
                except Exception as e:
                    print(f"Ошибка при генерации отчётов: {e}")
                    sys.exit(1)
                break
            elif ans == "n":
                print("ОК. Вы можете запустить выбор действий заново, чтобы сгенерировать отчёты позже.")
                break
            else:
                print("Пожалуйста, введите y или n.")

    elif choice == "2":
        # проверяем, что пользователь и master.csv существуют
        if not user_dir.exists():
            print(f"Пользователь «{username}» не найден. Сначала загрузите данные.")
            sys.exit(1)
        master_csv = user_dir / "master.csv"
        if not master_csv.exists():
            print(f"Файл master.csv для «{username}» не найден. Сначала загрузите транзакции.")
            sys.exit(1)
        try:
            create(user_dir)
        except Exception as e:
            print(f"Ошибка при генерации отчётов: {e}")
            sys.exit(1)

    else:
        print("Неверный выбор, выход.")
        sys.exit(1)


if __name__ == "__main__":
    main()
