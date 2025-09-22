import os
import sys
import logging


def check_required_files():
    """Проверяет наличие необходимых файлов и создает их при отсутствии"""

    # Настраиваем логирование
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("examplecorp_debug.log", mode='a'),
            logging.StreamHandler()
        ]
    )

    # Определяем путь к папке приложения
    if getattr(sys, 'frozen', False):
        # PyInstaller
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))

    logging.info(f"Проверка необходимых файлов в {base_dir}")
    logging.info(f"Рабочая директория: {os.getcwd()}")

    try:
        # Проверяем наличие директории templates
        templates_dir = os.path.join(base_dir, 'templates')
        if not os.path.exists(templates_dir):
            os.makedirs(templates_dir, exist_ok=True)
            logging.info(f"Создана директория {templates_dir}")

        # Проверяем наличие директории templates/error
        error_dir = os.path.join(templates_dir, 'error')
        if not os.path.exists(error_dir):
            os.makedirs(error_dir, exist_ok=True)
            logging.info(f"Создана директория {error_dir}")

        # Проверяем наличие файла 404.html
        page_404 = os.path.join(error_dir, '404.html')
        if not os.path.exists(page_404):
            with open(page_404, 'w', encoding='utf-8') as f:
                f.write('''<!DOCTYPE html>
<html>
<head>
    <title>404 - Страница не найдена</title>
</head>
<body>
    <h1>404 - Страница не найдена</h1>
    <p>Запрошенная страница не существует.</p>
    <a href="/">На главную</a>
</body>
</html>''')
            logging.info(f"Создан файл {page_404}")

        # Проверяем наличие файла 500.html
        page_500 = os.path.join(error_dir, '500.html')
        if not os.path.exists(page_500):
            with open(page_500, 'w', encoding='utf-8') as f:
                f.write('''<!DOCTYPE html>
<html>
<head>
    <title>500 - Ошибка сервера</title>
</head>
<body>
    <h1>500 - Внутренняя ошибка сервера</h1>
    <p>Произошла ошибка при обработке запроса.</p>
    <a href="/">На главную</a>
</body>
</html>''')
            logging.info(f"Создан файл {page_500}")

        # Проверяем наличие директории static
        static_dir = os.path.join(base_dir, 'static')
        if not os.path.exists(static_dir):
            os.makedirs(static_dir, exist_ok=True)
            logging.info(f"Создана директория {static_dir}")

        # Проверяем наличие favicon.ico
        favicon_path = os.path.join(static_dir, 'favicon.ico')
        if not os.path.exists(favicon_path):
            # Создаем минимальный favicon.ico файл
            with open(favicon_path, 'wb') as f:
                f.write(
                    b'\x00\x00\x01\x00\x01\x00\x10\x10\x00\x00\x01\x00\x04\x00h\x04\x00\x00\x16\x00\x00\x00(\x00\x00\x00\x10\x00\x00\x00 \x00\x00\x00\x01\x00\x04\x00\x00\x00\x00\x00\x80\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x10\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x80\x00\x00\x80\x00\x00\x00\x80\x80\x00\x80\x00\x00\x00\x80\x00\x80\x00\x80\x80\x00\x00\x80\x80\x80\x00\xc0\xc0\xc0\x00\x00\x00\xff\x00\x00\xff\x00\x00\x00\xff\xff\x00\xff\x00\x00\x00\xff\x00\xff\x00\xff\xff\x00\x00\xff\xff\xff\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff')
            logging.info(f"Создан файл {favicon_path}")

        # Проверяем директории для хранения данных
        for dir_name in ['static/uploads', 'static/backups', 'logs']:
            dir_path = os.path.join(base_dir, dir_name)
            if not os.path.exists(dir_path):
                os.makedirs(dir_path, exist_ok=True)
                logging.info(f"Создана директория {dir_path}")

        return True
    except Exception as e:
        logging.error(f"Ошибка при проверке/создании файлов: {str(e)}")
        return False


if __name__ == "__main__":
    # Тестирование функции
    check_required_files()