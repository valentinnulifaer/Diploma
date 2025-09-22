import os
import sys
import json
import subprocess
import tkinter as tk
from tkinter import messagebox


def import_database():
    """Импортирует БД из резервной копии при первом запуске"""
    # Определяем путь к директории с исполняемым файлом
    if getattr(sys, 'frozen', False):
        application_path = os.path.dirname(sys.executable)
    else:
        application_path = os.path.dirname(os.path.abspath(__file__))

    # Проверяем наличие файла-маркера импорта
    import_marker = os.path.join(application_path, 'db_imported.marker')
    if os.path.exists(import_marker):
        return True  # БД уже была импортирована

    # Проверяем наличие конфигурации БД
    config_file = os.path.join(application_path, 'db_config.json')
    if not os.path.exists(config_file):
        return False  # Нет конфигурации БД

    # Загружаем параметры БД
    with open(config_file, 'r') as f:
        db_config = json.load(f)

    # Проверяем наличие файла резервной копии
    backup_file = os.path.join(application_path, 'db_init')
    if not os.path.exists(backup_file):
        return False  # Нет файла резервной копии

    # Спрашиваем пользователя, хочет ли он импортировать БД
    root = tk.Tk()
    root.withdraw()

    result = messagebox.askyesno(
        "Импорт базы данных",
        "Приложение обнаружило резервную копию базы данных.\n"
        "Хотите выполнить импорт данных? Это может занять некоторое время."
    )

    if not result:
        # Пользователь отказался от импорта
        with open(import_marker, 'w') as f:
            f.write("Импорт пропущен пользователем")
        return False

    # Получаем параметры подключения
    db_host = db_config.get('DB_HOST', 'localhost')
    db_port = db_config.get('DB_PORT', '5432')
    db_name = db_config.get('DB_NAME', 'db_init')
    db_user = db_config.get('DB_USER', 'postgres')
    db_pass = db_config.get('DB_PASS', '')

    # Создаем переменную окружения для пароля
    os.environ['PGPASSWORD'] = db_pass

    try:
        # Ищем путь к pg_restore
        pg_restore_paths = [
            os.path.join(application_path, 'pg_restore.exe'),
            r'C:\Program Files\PostgreSQL\15\bin\pg_restore.exe',
            r'C:\Program Files\PostgreSQL\14\bin\pg_restore.exe',
            r'C:\Program Files\PostgreSQL\13\bin\pg_restore.exe',
            r'C:\Program Files\PostgreSQL\12\bin\pg_restore.exe'
        ]

        pg_restore_path = None
        for path in pg_restore_paths:
            if os.path.exists(path):
                pg_restore_path = path
                break

        if not pg_restore_path:
            messagebox.showerror(
                "Ошибка импорта",
                "Не удалось найти утилиту pg_restore. Убедитесь, что PostgreSQL установлен."
            )
            return False

        # Выполняем импорт
        import_command = [
            pg_restore_path,
            '-h', db_host,
            '-p', db_port,
            '-U', db_user,
            '-d', db_name,
            '-c',  # Очистить объекты перед созданием
            '-v',  # Подробный режим
            backup_file
        ]

        # Показываем индикатор прогресса
        progress_window = tk.Toplevel(root)
        progress_window.title("Импорт базы данных")
        progress_window.geometry("400x100")

        tk.Label(progress_window, text="Идет импорт базы данных. Пожалуйста, подождите...").pack(pady=10)

        progress = tk.Label(progress_window, text="")
        progress.pack(pady=10)

        progress_window.update()

        # Запускаем процесс и обновляем интерфейс
        process = subprocess.Popen(
            import_command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True
        )

        # Ждем завершения
        stdout, stderr = process.communicate()

        progress_window.destroy()

        if process.returncode == 0:
            messagebox.showinfo(
                "Импорт завершен",
                "База данных успешно импортирована!"
            )
            # Создаем маркер успешного импорта
            with open(import_marker, 'w') as f:
                f.write("Импорт выполнен успешно")
            return True
        else:
            messagebox.showerror(
                "Ошибка импорта",
                f"Не удалось импортировать базу данных.\nОшибка: {stderr}"
            )
            return False

    except Exception as e:
        messagebox.showerror(
            "Ошибка импорта",
            f"Произошла ошибка при импорте базы данных:\n{str(e)}"
        )
        return False
    finally:
        # Удаляем переменную окружения с паролем
        if 'PGPASSWORD' in os.environ:
            del os.environ['PGPASSWORD']

        # Закрываем окно tkinter
        root.destroy()