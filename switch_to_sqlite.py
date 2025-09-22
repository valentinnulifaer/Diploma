#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Скрипт для переключения с PostgreSQL на SQLite
"""

import os
import shutil
from datetime import datetime


def backup_current_config():
    """Создает резервную копию текущей конфигурации"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if os.path.exists('config.py'):
        backup_name = f"config_postgres_backup_{timestamp}.py"
        shutil.copy2('config.py', backup_name)
        print(f"Создана резервная копия текущей конфигурации: {backup_name}")
        return True
    return False


def switch_config():
    """Переключает конфигурацию на SQLite"""
    print("Переключение конфигурации на SQLite...")

    # Проверяем наличие необходимых файлов
    if not os.path.exists('config_sqlite.py'):
        print("❌ Файл config_sqlite.py не найден!")
        return False

    # Создаем резервную копию текущей конфигурации
    backup_current_config()

    # Переименовываем файлы
    if os.path.exists('config.py'):
        os.rename('config.py', 'config_postgres.py')
        print("Переименован config.py -> config_postgres.py")

    os.rename('config_sqlite.py', 'config.py')
    print("Переименован config_sqlite.py -> config.py")

    return True


def check_sqlite_db():
    """Проверяет наличие SQLite базы данных"""
    db_path = 'app.db'
    if os.path.exists(db_path):
        size = os.path.getsize(db_path)
        print(f"✅ SQLite база данных найдена: {db_path} (размер: {size} байт)")
        return True
    else:
        print(f"❌ SQLite база данных не найдена: {db_path}")
        return False


def create_run_sqlite_script():
    """Создает скрипт запуска для SQLite"""
    script_content = '''#!/usr/bin/env python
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
'''

    with open('run_sqlite.py', 'w', encoding='utf-8') as f:
        f.write(script_content)

    print("Создан скрипт запуска: run_sqlite.py")


def main():
    """Основная функция"""
    print("=== Переключение на SQLite ===")

    # Проверяем наличие SQLite базы данных
    if not check_sqlite_db():
        print("\n⚠️  SQLite база данных не найдена.")
        print("Сначала запустите migrate_to_sqlite.py для создания базы данных")

        choice = input("\nВы хотите выполнить миграцию сейчас? (y/n): ").lower()
        if choice == 'y' or choice == 'yes':
            print("Запуск миграции...")
            try:
                import migrate_to_sqlite
                migrate_to_sqlite.main()
            except Exception as e:
                print(f"Ошибка при миграции: {e}")
                return
        else:
            print("Миграция отменена")
            return

    # Переключаем конфигурацию
    if switch_config():
        create_run_sqlite_script()

        print("\n✅ Переключение на SQLite завершено успешно!")
        print("\nДля запуска приложения используйте:")
        print("python run_sqlite.py")
        print("\nИли стандартный способ:")
        print("python run.py")

        print("\nВажные заметки:")
        print("- Резервная копия PostgreSQL конфигурации сохранена")
        print("- Для возврата к PostgreSQL переименуйте config_postgres.py обратно в config.py")
        print("- SQLite база данных находится в файле app.db")
    else:
        print("❌ Ошибка при переключении конфигурации")


if __name__ == "__main__":
    main()