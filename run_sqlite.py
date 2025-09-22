#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Скрипт запуска приложения с SQLite
"""

import os
import sys

print("Запуск ExampleCorp с SQLite базой данных...")

# Проверяем наличие базы данных
if not os.path.exists('app.db'):
    print("❌ SQLite база данных не найдена!")
    print("Запустите migrate_to_sqlite.py для создания базы данных")
    sys.exit(1)

print("✅ SQLite база данных найдена")

# Запускаем приложение
if __name__ == "__main__":
    from app import app, init_db

    # Создаем необходимые директории
    for folder in [
        app.config.get('UPLOAD_FOLDER', 'static/uploads'),
        app.config.get('BACKUP_FOLDER', 'static/backups'),
        app.config.get('LOG_FOLDER', 'logs')
    ]:
        if folder:
            os.makedirs(folder, exist_ok=True)

    print("Запуск Flask приложения на http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
