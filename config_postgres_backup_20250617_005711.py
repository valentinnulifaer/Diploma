import os
import json
from datetime import timedelta

# Пытаемся загрузить настройки БД из файла
config_file = 'db_config.json'
config_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(config_dir, config_file)

if os.path.exists(config_path):
    try:
        with open(config_path, 'r') as f:
            db_config = json.load(f)
            DB_USER = db_config.get('DB_USER', 'postgres')
            DB_PASS = db_config.get('DB_PASS', '123')
            DB_HOST = db_config.get('DB_HOST', 'localhost')
            DB_NAME = db_config.get('DB_NAME', 'db_init')
            DB_PORT = db_config.get('DB_PORT', 5432)
    except:
        # Если произошла ошибка чтения файла, используем значения по умолчанию
        DB_USER = os.environ.get("DB_USER", "postgres")
        DB_PASS = os.environ.get("DB_PASS", "123")
        DB_HOST = os.environ.get("DB_HOST", "localhost")
        DB_NAME = os.environ.get("DB_NAME", "db_init")
        DB_PORT = os.environ.get("DB_PORT", 5432)
else:
    # Если файл не существует, используем значения из переменных окружения
    DB_USER = os.environ.get("DB_USER", "postgres")
    DB_PASS = os.environ.get("DB_PASS", "123")
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_NAME = os.environ.get("DB_NAME", "db_init")
    DB_PORT = os.environ.get("DB_PORT", 5432)

# Остальная часть config_postgres.py без изменений
SQLALCHEMY_DATABASE_URI = f"postgresql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
SQLALCHEMY_TRACK_MODIFICATIONS = False

# Flask application secrets
SECRET_KEY = os.environ.get("SECRET_KEY", "SOME_RANDOM_SECRET")
SESSION_TYPE = "filesystem"
PERMANENT_SESSION_LIFETIME = timedelta(days=7)

# File upload settings
UPLOAD_FOLDER = "static/uploads"
BACKUP_FOLDER = "static/backups"
LOG_FOLDER = "logs"
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'docx', 'doc', 'xlsx', 'csv'}
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max upload size

# AI model configuration
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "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")
DEFAULT_MODEL = "deepseek/deepseek-r1"
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# Pagination settings
ITEMS_PER_PAGE = 10

# Site settings
COMPANY_NAME = "ExampleCorp"
COMPANY_TAGLINE = "Innovative Solutions for Modern Businesses"
COMPANY_EMAIL = "info@examplecorp.com"
COMPANY_PHONE = "+1 (555) 123-4567"
COMPANY_ADDRESS = "123 Business St, Tech City, 10101"

# Social media links
SOCIAL_MEDIA = {
    "facebook": "https://facebook.com/examplecorp",
    "twitter": "https://twitter.com/examplecorp",
    "linkedin": "https://linkedin.com/company/examplecorp",
    "instagram": "https://instagram.com/examplecorp"
}

DEFAULT_MAX_TOKENS = 2000

# Добавьте параметры для моделей
MODEL_CONFIGS = {
    'deepseek/deepseek-r1': {
        'max_tokens': 2000,
        'temperature': 0.7
    }
}

# Logging configuration
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_FILE = os.path.join(LOG_FOLDER, "app.log")

# Security settings
PASSWORD_MIN_LENGTH = 8
BCRYPT_LOG_ROUNDS = 12
RECAPTCHA_PUBLIC_KEY = os.environ.get("RECAPTCHA_PUBLIC_KEY", "")
RECAPTCHA_PRIVATE_KEY = os.environ.get("RECAPTCHA_PRIVATE_KEY", "")