#!/usr/bin/env python
import os
import sys
import traceback

# Определяем путь к директории с исполняемым файлом
if getattr(sys, 'frozen', False):
    # Если запущено как упакованное приложение (PyInstaller)
    application_path = os.path.dirname(sys.executable)
else:
    # Если запущено как скрипт Python
    application_path = os.path.dirname(os.path.abspath(__file__))

# Добавляем путь к директории с исполняемым файлом в sys.path
sys.path.append(application_path)

# Настраиваем логирование для отладки
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(application_path, "examplecorp_run.log"), mode='a'),
        logging.StreamHandler()
    ]
)

logging.info(f"Запуск приложения из {application_path}")
logging.info(f"Текущая директория: {os.getcwd()}")
logging.info(f"Python path: {sys.path}")

try:
    # Проверка и создание необходимых файлов
    from check_files import check_required_files

    check_required_files()
except Exception as e:
    logging.error(f"Ошибка при проверке файлов: {str(e)}")
    traceback.print_exc()

try:
    # Запуск основного приложения
    logging.info("Инициализация приложения Flask...")
    from app import app, init_db

    if __name__ == "__main__":
        try:
            # Создаем необходимые директории
            for folder in [
                app.config.get('UPLOAD_FOLDER', 'static/uploads'),
                app.config.get('BACKUP_FOLDER', 'static/backups'),
                app.config.get('LOG_FOLDER', 'logs')
            ]:
                if folder:
                    folder_path = os.path.join(application_path, folder)
                    os.makedirs(folder_path, exist_ok=True)
                    logging.info(f"Проверена директория: {folder_path}")

            # Инициализируем базу данных
            logging.info("Инициализация базы данных...")
            init_db()

            # Запускаем приложение
            host = os.environ.get('FLASK_HOST', '0.0.0.0')
            port = int(os.environ.get('FLASK_PORT', 5000))
            debug = os.environ.get('FLASK_DEBUG', 'False').lower() in ['true', '1', 'yes']

            logging.info(f"Запуск Flask на {host}:{port}, debug={debug}")
            app.run(host=host, port=port, debug=debug)

        except Exception as e:
            logging.error(f"Ошибка запуска приложения: {str(e)}")
            traceback.print_exc()
            sys.exit(1)
except Exception as e:
    logging.error(f"Критическая ошибка при инициализации: {str(e)}")
    traceback.print_exc()

    # Пытаемся показать сообщение об ошибке пользователю
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Ошибка запуска ExampleCorp",
            f"Произошла ошибка при запуске приложения:\n\n{str(e)}\n\n"
            "Проверьте, установлен ли PostgreSQL и запущен ли сервер базы данных."
        )
        root.destroy()
    except:
        pass

    sys.exit(1)