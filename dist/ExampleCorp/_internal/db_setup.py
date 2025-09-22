import os
import json
import tkinter as tk
from tkinter import simpledialog, messagebox


def setup_database_config():
    """Запрашивает и сохраняет параметры подключения к БД"""
    config_file = 'db_config.json'
    config_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(config_dir, config_file)

    # Если конфигурация уже существует, загружаем её
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except:
            # Если файл повреждён, создаём новый
            pass

    # Создаем окно для ввода параметров
    root = tk.Tk()
    root.title("Настройка подключения к базе данных")
    root.geometry("400x200")
    root.withdraw()  # Скрываем основное окно

    # Информационное сообщение
    messagebox.showinfo(
        "Настройка базы данных",
        "Для работы приложения необходимо настроить подключение к PostgreSQL.\n"
        "Пожалуйста, укажите параметры подключения."
    )

    # Запрашиваем параметры подключения
    db_config = {}
    db_config['DB_HOST'] = simpledialog.askstring("Настройка базы данных", "Введите хост PostgreSQL:",
                                                  initialvalue="localhost")
    db_config['DB_PORT'] = simpledialog.askstring("Настройка базы данных", "Введите порт PostgreSQL:",
                                                  initialvalue="5432")
    db_config['DB_NAME'] = simpledialog.askstring("Настройка базы данных", "Введите имя базы данных:",
                                                  initialvalue="db_init")
    db_config['DB_USER'] = simpledialog.askstring("Настройка базы данных", "Введите имя пользователя PostgreSQL:",
                                                  initialvalue="postgres")
    db_config['DB_PASS'] = simpledialog.askstring("Настройка базы данных", "Введите пароль PostgreSQL:", show='*')

    # Проверяем, что все поля заполнены
    if not all(db_config.values()):
        messagebox.showerror("Ошибка", "Все поля должны быть заполнены!")
        return setup_database_config()  # Рекурсивный вызов для повторного ввода

    # Сохраняем конфигурацию
    try:
        with open(config_path, 'w') as f:
            json.dump(db_config, f)
        messagebox.showinfo("Успех", "Параметры подключения сохранены!")
    except Exception as e:
        messagebox.showerror("Ошибка", f"Не удалось сохранить конфигурацию: {str(e)}")

    root.destroy()
    return db_config