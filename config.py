import os
from datetime import timedelta

# Базовая директория проекта
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# SQLite база данных
SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'app.db')}"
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