import os
import sys
import argparse
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from config import DB_USER, DB_PASS, DB_HOST, DB_NAME, DB_PORT
from werkzeug.security import generate_password_hash
from datetime import datetime


def read_sql_file(filename):
    """Читает содержимое SQL файла"""
    with open(filename, 'r', encoding='utf-8') as file:
        return file.read()


def create_database():
    """Создаёт базу данных если она не существует"""
    try:
        # Подключение к PostgreSQL серверу
        conn = psycopg2.connect(user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()

        # Проверяем существование базы данных
        cursor.execute("SELECT 1 FROM pg_catalog.pg_database WHERE datname = %s", (DB_NAME,))
        exists = cursor.fetchone()

        if not exists:
            print(f"Creating database '{DB_NAME}'...")
            cursor.execute(f"CREATE DATABASE {DB_NAME}")
            print(f"Database '{DB_NAME}' created successfully.")
        else:
            print(f"Database '{DB_NAME}' already exists.")

        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error creating database: {e}")
        return False


def initialize_database(reset=False):
    """Инициализирует базу данных схемой и начальными данными"""
    try:
        # Подключение к созданной базе данных
        conn = psycopg2.connect(
            user=DB_USER,
            password=DB_PASS,
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME
        )
        cursor = conn.cursor()

        if reset:
            print("Resetting database...")
            # Выполняем скрипт для сброса и создания всех таблиц
            sql_script = read_sql_file('db_init.sql')
            cursor.execute(sql_script)
            conn.commit()
            print("Database reset and initialized with default data.")
        else:
            # Проверяем существование основных таблиц
            cursor.execute("SELECT to_regclass('public.users')")
            table_exists = cursor.fetchone()[0]

            if not table_exists:
                print("Initializing database schema...")
                sql_script = read_sql_file('db_init.sql')
                cursor.execute(sql_script)
                conn.commit()
                print("Database initialized with default data.")
            else:
                print("Database schema already exists. Use --reset to reinitialize.")

        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error initializing database: {e}")
        return False


def create_admin_user(username, email, password):
    """Создаёт администратора в существующей базе данных"""
    try:
        # Подключение к базе данных
        conn = psycopg2.connect(
            user=DB_USER,
            password=DB_PASS,
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME
        )
        cursor = conn.cursor()

        # Генерируем хеш пароля
        password_hash = generate_password_hash(password, method='pbkdf2:sha256', salt_length=8)

        # Проверяем существование пользователя
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user_exists = cursor.fetchone()

        if user_exists:
            print(f"User '{username}' already exists. Updating to admin role.")
            cursor.execute(
                "UPDATE users SET role = 'admin', email = %s, password_hash = %s WHERE username = %s",
                (email, password_hash, username)
            )
        else:
            print(f"Creating admin user '{username}'...")
            cursor.execute(
                "INSERT INTO users (username, email, password_hash, role, created_at, is_active) VALUES (%s, %s, %s, 'admin', %s, TRUE)",
                (username, email, password_hash, datetime.utcnow())
            )

        conn.commit()
        cursor.close()
        conn.close()
        print(f"Admin user '{username}' created/updated successfully.")
        return True
    except Exception as e:
        print(f"Error creating admin user: {e}")
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Initialize database for AI-powered corporate knowledge platform')
    parser.add_argument('--reset', action='store_true', help='Reset existing database')
    parser.add_argument('--create-admin', action='store_true', help='Create a new admin user')
    parser.add_argument('--username', type=str, default='admin', help='Admin username')
    parser.add_argument('--email', type=str, default='admin@example.com', help='Admin email')
    parser.add_argument('--password', type=str, default='admin123', help='Admin password')

    args = parser.parse_args()

    # Создаём базу данных если она не существует
    if not create_database():
        sys.exit(1)

    # Инициализируем схему и данные
    if not initialize_database(args.reset):
        sys.exit(1)

    # Создаём администратора если запрошено
    if args.create_admin:
        if not create_admin_user(args.username, args.email, args.password):
            sys.exit(1)

    print("Database initialization completed successfully.")