import io
import os
import re
import json
import traceback
from datetime import datetime
from functools import wraps

import requests
from flask import Flask, request, jsonify, render_template, redirect, url_for, session, flash, g, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import text

# Import models and utilities
from models import db, User, Chat, Message, Document, KnowledgeBase, CompanyPage, AIModel, AITrainingDocument, \
    TrainingStats, SystemLog, Backup, ROLE_ADMIN, ROLE_MANAGER, ROLE_USER
from utils.logger import setup_logger, log_action
from utils.ai_utils import get_ai_response, build_context_for_chat, generate_suggestions, train_model, get_model_stats
from utils.backup_utils import create_backup, restore_backup, list_backups, delete_backup
from utils.chat_utils import create_chat, archive_chat, get_user_chats, get_chat_messages, process_message, \
    update_chat_title, delete_chat, get_popular_questions, search_chat_messages

# Initialize Flask app
app = Flask(__name__)

app.jinja_env.add_extension('jinja2.ext.do')

@app.context_processor
def inject_now():
    return {'now': datetime.now()}

# Load configuration
app.config.from_pyfile('config.py')

# Initialize database
db.init_app(app)

# Setup logger
logger = setup_logger(app)

# Контекст-процессор, чтобы класс Message был доступен в шаблонах
@app.context_processor
def inject_message():
    return {'Message': Message}

# Контекст-процессор, чтобы класс CompanyPage был доступен в шаблонах
@app.context_processor
def inject_company_page():
    return {'CompanyPage': CompanyPage}

# Новый контекст-процессор, чтобы класс AIModel был доступен в шаблонах (например, для admin_dashboard)
@app.context_processor
def inject_aimodel():
    return {'AIModel': AIModel}

# --- Middleware ---
@app.before_request
def load_logged_in_user():
    """Load user object if user_id is in session"""
    user_id = session.get('user_id')
    if user_id is None:
        g.user = None
    else:
        g.user = User.query.get(user_id)
        # Update last login time if this is a new session
        if g.user and not session.get('login_recorded'):
            g.user.last_login = datetime.utcnow()
            db.session.commit()
            session['login_recorded'] = True

# --- Helper functions ---
def allowed_file(filename):
    """Check if the file extension is allowed"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def extract_text_from_file(filepath):
    """Extract text content from a file"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except:
        return ""

# --- Decorators ---
def login_required(f):
    """Decorator to require login for a route"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if g.user is None:
            flash('Login required to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """Decorator to require admin role for a route"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if g.user is None:
            flash('Login required to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if not g.user.is_admin():
            flash('Admin privileges required', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def manager_required(f):
    """Decorator to require manager role for a route"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if g.user is None:
            flash('Login required to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if not g.user.is_manager():
            flash('Manager privileges required', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Main website routes ---
@app.route("/")
def index():
    """Homepage route"""
    about_page = CompanyPage.query.filter_by(slug='about', is_published=True).first()
    featured_pages = CompanyPage.query.filter_by(is_published=True).order_by(CompanyPage.updated_at.desc()).limit(3).all()
    return render_template(
        "site/home.html",
        about_page=about_page,
        featured_pages=featured_pages,
        company_name=app.config.get('COMPANY_NAME', 'ExampleCorp'),
        company_tagline=app.config.get('COMPANY_TAGLINE', '')
    )

@app.route("/about")
def about():
    """About page route
       Пример вставки изображения из static/img:
         <img src="{{ url_for('static', filename='img/about_team.jpg') }}" alt="Our Team">
    """
    page = CompanyPage.query.filter_by(slug='about', is_published=True).first()
    if not page:
        page = CompanyPage(
            title="About Us",
            slug="about",
            content="We are a leading company in our industry.",
            is_published=True
        )
    return render_template("site/about.html", page=page)

@app.route("/services")
def services():
    """Services page route"""
    page = CompanyPage.query.filter_by(slug='services', is_published=True).first()
    if not page:
        page = CompanyPage(
            title="Our Services",
            slug="services",
            content="We offer a range of professional services.",
            is_published=True
        )
    return render_template("site/services.html", page=page)

@app.route("/products")
def products():
    """Products page route"""
    page = CompanyPage.query.filter_by(slug='products', is_published=True).first()
    if not page:
        page = CompanyPage(
            title="Our Products",
            slug="products",
            content="Explore our innovative products.",
            is_published=True
        )
    return render_template("site/products.html", page=page)


@app.route("/contact", methods=["GET", "POST"])
def contact():
    """Contact page route"""
    page = CompanyPage.query.filter_by(slug='contact', is_published=True).first()
    if not page:
        page = CompanyPage(
            title="Contact Us",
            slug="contact",
            content="Get in touch with our team.",
            is_published=True
        )

    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        subject = request.form.get("subject")
        message = request.form.get("message")

        if name and email and message:
            # Create a notification log for admins
            log_entry = SystemLog(
                action="contact_form",
                description=f"Contact from {name} ({email}): {subject}",
                ip_address=request.remote_addr
            )

            # Add contact message to database (you could create a new model for this)
            # For now we'll just use the SystemLog model
            contact_log = SystemLog(
                action="contact_message",
                description=f"Subject: {subject}\n\nMessage: {message}",
                ip_address=request.remote_addr
            )

            db.session.add(log_entry)
            db.session.add(contact_log)
            db.session.commit()

            flash("Your message has been sent. We'll get back to you soon!", "success")
            return redirect(url_for("contact"))

        else:
            flash("Please fill out all required fields", "danger")

    return render_template(
        "site/contact.html",
        page=page,
        company_email=app.config.get('COMPANY_EMAIL'),
        company_phone=app.config.get('COMPANY_PHONE'),
        company_address=app.config.get('COMPANY_ADDRESS')
    )

@app.route("/page/<slug>")
def page(slug):
    """Dynamic page route"""
    page = CompanyPage.query.filter_by(slug=slug, is_published=True).first_or_404()
    return render_template("site/page.html", page=page)


@app.route('/tasks/<int:task_id>')
def task_detail(task_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                # Получаем данные задачи
                cursor.execute(
                    "SELECT t.id, t.title, t.description, t.status, t.priority, t.deadline, "
                    "t.estimated_hours, t.actual_hours, t.reward_points, t.created_at, "
                    "p.name as project_name, s.name as sprint_name, "
                    "creator.full_name as creator_name, assignee.full_name as assignee_name, "
                    "t.is_vip, t.skill_requirement_level, t.max_assignees, t.creator_id, t.assignee_id "
                    "FROM tasks t "
                    "LEFT JOIN projects p ON t.project_id = p.id "
                    "LEFT JOIN sprints s ON t.sprint_id = s.id "
                    "LEFT JOIN users creator ON t.creator_id = creator.id "
                    "LEFT JOIN users assignee ON t.assignee_id = assignee.id "
                    "WHERE t.id = %s",
                    (task_id,)
                )
                task = cursor.fetchone()

                if not task:
                    flash('Задача не найдена!', 'error')
                    return redirect(url_for('tasks'))

                # Получаем категории задачи
                cursor.execute(
                    "SELECT tc.name, tc.color FROM task_category_relations tcr "
                    "JOIN task_categories tc ON tcr.category_id = tc.id "
                    "WHERE tcr.task_id = %s",
                    (task_id,)
                )
                categories = cursor.fetchall()

                # Получаем теги задачи
                cursor.execute(
                    "SELECT tag_name FROM task_tags WHERE task_id = %s",
                    (task_id,)
                )
                task_tags = cursor.fetchall()

                # Получаем список всех тегов
                cursor.execute("SELECT DISTINCT tag_name FROM task_tags")
                all_tags = cursor.fetchall()

                # Получаем дополнительных исполнителей
                cursor.execute(
                    "SELECT ta.id, u.full_name, u.id as user_id FROM task_assignees ta "
                    "JOIN users u ON ta.user_id = u.id "
                    "WHERE ta.task_id = %s",
                    (task_id,)
                )
                additional_assignees = cursor.fetchall()

                # Считаем общее количество исполнителей
                current_assignees_count = len(additional_assignees)
                if task[13]:  # Если есть основной исполнитель
                    current_assignees_count += 1

                # Проверяем, является ли текущий пользователь исполнителем
                is_user_assignee = (task[18] == user_id)  # Используем ID основного исполнителя

                if not is_user_assignee:
                    cursor.execute(
                        "SELECT id FROM task_assignees WHERE task_id = %s AND user_id = %s",
                        (task_id, user_id)
                    )
                    is_user_assignee = cursor.fetchone() is not None

                # Получаем уровень пользователя и проверяем возможность присоединения
                cursor.execute(
                    "SELECT level FROM user_levels WHERE user_id = %s",
                    (user_id,)
                )
                user_level_data = cursor.fetchone()
                user_level = user_level_data[0] if user_level_data else 1

                user_can_join = True
                skill_message = None

                if task[15] > 0:  # Если задача имеет требования к уровню навыков
                    if user_level < task[15]:
                        user_can_join = False
                        skill_message = f"Требуется уровень: {task[15]}. Ваш уровень: {user_level}"

                return render_template(
                    'task_detail.html',
                    task=task,
                    categories=categories,
                    additional_assignees=additional_assignees,
                    current_assignees_count=current_assignees_count,
                    is_user_assignee=is_user_assignee,
                    user_can_join=user_can_join,
                    skill_message=skill_message,
                    max_assignees=task[16] or 1,  # Передаем max_assignees в шаблон
                    user_level=user_level,  # Передаем уровень пользователя в шаблон
                    task_tags=task_tags,  # Теги задачи
                    all_tags=all_tags  # Список всех тегов
                )

    except Exception as e:
        flash(f'Произошла ошибка: {str(e)}', 'error')
        return redirect(url_for('tasks'))



# --- Authentication routes ---
@app.route("/register", methods=["GET", "POST"])
def register():
    """User registration route"""
    if g.user:
        return redirect(url_for('index'))
    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        password_confirm = request.form.get("password_confirm")
        error = None
        if not username:
            error = "Username is required"
        elif not email:
            error = "Email is required"
        elif not password:
            error = "Password is required"
        elif password != password_confirm:
            error = "Passwords do not match"
        elif len(password) < app.config.get('PASSWORD_MIN_LENGTH', 8):
            error = f"Password must be at least {app.config.get('PASSWORD_MIN_LENGTH', 8)} characters long"
        elif User.query.filter_by(username=username).first():
            error = "Username already taken"
        elif User.query.filter_by(email=email).first():
            error = "Email already registered"
        if error is None:
            user = User(
                username=username,
                email=email,
                role=ROLE_USER
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            try:
                log_action("user_register", f"New user registered: {username}")
            except:
                pass
            session.clear()
            session["user_id"] = user.id
            flash("Registration successful! Welcome to our platform.", "success")
            return redirect(url_for("index"))
        flash(error, "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("chats"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password) and user.is_active:
            session.clear()
            session["user_id"] = user.id
            try:
                log_action("user_login", f"User logged in: {username}", user.id)
            except Exception:
                pass
            next_page = request.args.get("next")
            if next_page:
                return redirect(next_page)
            return redirect(url_for("chats"))
        else:
            flash("Invalid username or password", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    """User logout route"""
    if g.user:
        try:
            log_action("user_logout", f"User logged out: {g.user.username}", g.user.id)
        except:
            pass
    session.clear()
    flash("You have been logged out", "info")
    return redirect(url_for("index"))

# --- User profile routes ---
@app.route("/profile")
@login_required
def profile():
    """User profile page"""
    return render_template("user/profile.html", user=g.user)

@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    """Edit user profile"""
    if request.method == "POST":
        g.user.first_name = request.form.get("first_name")
        g.user.last_name = request.form.get("last_name")
        new_email = request.form.get("email")
        if new_email != g.user.email:
            if User.query.filter_by(email=new_email).first():
                flash("Email already in use", "danger")
                return redirect(url_for("edit_profile"))
            g.user.email = new_email
        db.session.commit()
        flash("Profile updated successfully", "success")
        return redirect(url_for("profile"))
    return render_template("user/edit_profile.html", user=g.user)

@app.route("/profile/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    """Change user password"""
    if request.method == "POST":
        current_password = request.form.get("current_password")
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")
        if not g.user.check_password(current_password):
            flash("Current password is incorrect", "danger")
        elif new_password != confirm_password:
            flash("New passwords do not match", "danger")
        elif len(new_password) < app.config.get('PASSWORD_MIN_LENGTH', 8):
            flash(f"Password must be at least {app.config.get('PASSWORD_MIN_LENGTH', 8)} characters long", "danger")
        else:
            g.user.set_password(new_password)
            db.session.commit()
            log_action("password_change", f"User changed password: {g.user.username}", g.user.id)
            flash("Password changed successfully", "success")
            return redirect(url_for("profile"))
    return render_template("user/change_password.html")

# --- Chat routes ---
@app.route("/chats")
@login_required
def chats():
    """List user's chats"""
    page = request.args.get('page', 1, type=int)
    include_archived = request.args.get('archived', '0') == '1'
    chats_pagination = get_user_chats(
        g.user.id,
        include_archived=include_archived,
        page=page,
        per_page=app.config.get('ITEMS_PER_PAGE', 10)
    )
    return render_template(
        "user/chats.html",
        chats=chats_pagination.items,
        pagination=chats_pagination,
        include_archived=include_archived
    )

@app.route("/chats/create", methods=["POST"])
@login_required
def create_new_chat():
    """Create a new chat"""
    title = request.form.get("title", "New Chat")
    ai_model_id = request.form.get("ai_model_id")
    if not ai_model_id:
        ai_model_id = None
    chat = create_chat(g.user.id, title=title, ai_model_id=ai_model_id)
    log_action("chat_create", f"User created new chat: {title}", g.user.id)
    return redirect(url_for("view_chat", chat_id=chat.id))

@app.route("/chats/<int:chat_id>")
@login_required
def view_chat(chat_id):
    """View a specific chat"""
    chat = Chat.query.filter_by(id=chat_id, user_id=g.user.id).first_or_404()
    page = request.args.get('page', 1, type=int)
    messages_pagination = get_chat_messages(chat.id, page=page, per_page=50)
    if isinstance(messages_pagination, dict):
        flash(messages_pagination.get("message", "Error loading chat"), "danger")
        return redirect(url_for("chats"))
    ai_models = AIModel.query.filter_by(is_active=True).all()
    return render_template(
        "user/chat.html",
        chat=chat,
        messages=messages_pagination.items,
        pagination=messages_pagination,
        ai_models=ai_models
    )

@app.route("/chats/<int:chat_id>/send", methods=["POST"])
@login_required
def send_chat_message(chat_id):
    """Send a message in a chat"""
    chat = Chat.query.filter_by(id=chat_id, user_id=g.user.id).first_or_404()
    if request.is_json:
        data = request.get_json()
        message = data.get("message", "").strip()
    else:
        message = request.form.get("message", "").strip()
    if not message:
        if request.is_json:
            return jsonify({"success": False, "message": "Message cannot be empty"})
        flash("Message cannot be empty", "danger")
        return redirect(url_for("view_chat", chat_id=chat_id))
    result = process_message(chat_id, message, app.config.get('OPENROUTER_API_KEY'), app_config=app.config)
    if request.is_json:
        return jsonify(result)
    if not result.get("success", False):
        flash(result.get("message", "Error processing message"), "danger")
    return redirect(url_for("view_chat", chat_id=chat_id))

@app.route("/chats/<int:chat_id>/archive", methods=["POST"])
@login_required
def archive_user_chat(chat_id):
    """Archive a chat"""
    result = archive_chat(chat_id, user_id=g.user.id)
    if request.is_json:
        return jsonify(result)
    if result.get("success", False):
        flash("Chat archived successfully", "success")
        log_action("chat_archive", f"User archived chat #{chat_id}", g.user.id)
    else:
        flash(result.get("message", "Error archiving chat"), "danger")
    return redirect(url_for("chats"))

@app.route("/chats/<int:chat_id>/delete", methods=["POST"])
@login_required
def delete_user_chat(chat_id):
    """Delete a chat"""
    result = delete_chat(chat_id, user_id=g.user.id)
    if request.is_json:
        return jsonify(result)
    if result.get("success", False):
        flash("Chat deleted successfully", "success")
        log_action("chat_delete", f"User deleted chat #{chat_id}", g.user.id)
    else:
        flash(result.get("message", "Error deleting chat"), "danger")
    return redirect(url_for("chats"))

@app.route("/chats/<int:chat_id>/rename", methods=["POST"])
@login_required
def rename_chat(chat_id):
    """Rename a chat"""
    new_title = request.form.get("title", "").strip()
    if not new_title:
        flash("Title cannot be empty", "danger")
        return redirect(url_for("view_chat", chat_id=chat_id))
    result = update_chat_title(chat_id, new_title, user_id=g.user.id)
    if result.get("success", False):
        flash("Chat renamed successfully", "success")
    else:
        flash(result.get("message", "Error renaming chat"), "danger")
    return redirect(url_for("view_chat", chat_id=chat_id))

@app.route("/chats/search")
@login_required
def search_chats():
    """Search through chat messages"""
    query = request.args.get("q", "").strip()
    include_archived = request.args.get("archived", "0") == "1"
    if not query:
        return redirect(url_for("chats"))
    results = search_chat_messages(g.user.id, query, include_archived=include_archived)
    return render_template(
        "user/search_results.html",
        query=query,
        results=results,
        include_archived=include_archived
    )

# --- Manager routes ---
@app.route("/manager")
@manager_required
def manager_dashboard():
    """Manager dashboard"""
    models = AIModel.query.filter_by(created_by=g.user.id).all()
    recent_stats = TrainingStats.query.join(AIModel).filter(
        AIModel.created_by == g.user.id
    ).order_by(TrainingStats.timestamp.desc()).limit(5).all()
    doc_count = AITrainingDocument.query.join(AIModel).filter(
        AIModel.created_by == g.user.id
    ).count()
    return render_template(
        "manager/dashboard.html",
        models=models,
        recent_stats=recent_stats,
        doc_count=doc_count
    )

@app.route("/manager/models")
@manager_required
def model_list():
    """List AI models for manager"""
    models = AIModel.query.filter_by(created_by=g.user.id).order_by(AIModel.created_at.desc()).all()
    return render_template("manager/models.html", models=models)

@app.route("/manager/models/create", methods=["GET", "POST"])
@manager_required
def create_model():
    """Create a new AI model"""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        if not name:
            flash("Model name is required", "danger")
            return redirect(url_for("create_model"))
        existing = AIModel.query.filter_by(created_by=g.user.id, name=name).first()
        if existing:
            flash("A model with this name already exists", "danger")
            return redirect(url_for("create_model"))
        model = AIModel(
            name=name,
            description=description,
            created_by=g.user.id,
            is_active=True
        )
        model.set_parameters({
            "temperature": 0.7,
            "max_tokens": 512,
            "top_p": 1.0
        })
        db.session.add(model)
        db.session.commit()
        log_action("model_create", f"Manager created new AI model: {name}", g.user.id)
        flash("Model created successfully", "success")
        return redirect(url_for("model_detail", model_id=model.id))
    return render_template("manager/create_model.html")

@app.route("/manager/models/<int:model_id>")
@manager_required
def model_detail(model_id):
    """View AI model details"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    documents = AITrainingDocument.query.filter_by(model_id=model_id).all()
    stats = TrainingStats.query.filter_by(model_id=model_id).order_by(TrainingStats.timestamp.desc()).first()
    return render_template(
        "manager/model_detail.html",
        model=model,
        documents=documents,
        stats=stats,
        parameters=model.get_parameters()
    )

@app.route("/manager/models/<int:model_id>/edit", methods=["GET", "POST"])
@manager_required
def edit_model(model_id):
    """Edit AI model"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        is_active = request.form.get("is_active") == "on"
        if not name:
            flash("Model name is required", "danger")
            return redirect(url_for("edit_model", model_id=model_id))
        if name != model.name:
            existing = AIModel.query.filter_by(created_by=g.user.id, name=name).first()
            if existing:
                flash("A model with this name already exists", "danger")
                return redirect(url_for("edit_model", model_id=model_id))
        model.name = name
        model.description = description
        model.is_active = is_active
        model.updated_at = datetime.utcnow()
        params = model.get_parameters()
        params["temperature"] = float(request.form.get("temperature", 0.7))
        params["max_tokens"] = int(request.form.get("max_tokens", 1024))
        params["top_p"] = float(request.form.get("top_p", 1.0))
        model.set_parameters(params)
        db.session.commit()
        log_action("model_edit", f"Manager edited AI model: {name}", g.user.id)
        flash("Model updated successfully", "success")
        return redirect(url_for("model_detail", model_id=model_id))
    return render_template(
        "manager/edit_model.html",
        model=model,
        parameters=model.get_parameters()
    )

@app.route("/manager/models/<int:model_id>/delete", methods=["POST"])
@manager_required
def delete_model(model_id):
    """Delete AI model"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    AITrainingDocument.query.filter_by(model_id=model_id).delete()
    TrainingStats.query.filter_by(model_id=model_id).delete()
    db.session.delete(model)
    db.session.commit()
    log_action("model_delete", f"Manager deleted AI model: {model.name}", g.user.id)
    flash("Model deleted successfully", "success")
    return redirect(url_for("model_list"))

@app.route("/manager/models/<int:model_id>/train", methods=["GET", "POST"])
@manager_required
def train_ai_model(model_id):
    """Train AI model with documents"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    if request.method == "POST":
        if 'document_file' in request.files:
            file = request.files['document_file']
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                content = extract_text_from_file(filepath)
                title = request.form.get("title") or filename
            else:
                flash("Invalid file type", "danger")
                return redirect(url_for("train_ai_model", model_id=model_id))
        else:
            title = request.form.get("title", "").strip()
            content = request.form.get("content", "").strip()
            if not title or not content:
                flash("Title and content are required", "danger")
                return redirect(url_for("train_ai_model", model_id=model_id))
        expected_questions = request.form.get("expected_questions", "").strip().split("\n")
        expected_questions = [q.strip() for q in expected_questions if q.strip()]
        expected_answers = {}
        for q in expected_questions:
            answer = request.form.get(f"answer_{hash(q) % 10000}", "").strip()
            if answer:
                expected_answers[q] = answer
        training_doc = AITrainingDocument(
            model_id=model_id,
            title=title,
            content=content,
            created_by=g.user.id
        )
        training_doc.set_expected_questions(expected_questions)
        training_doc.set_expected_answers(expected_answers)
        db.session.add(training_doc)
        model.updated_at = datetime.utcnow()
        db.session.commit()
        log_action("model_train_document", f"Added training document '{title}' to model '{model.name}'", g.user.id)
        flash("Training document added successfully", "success")
        return redirect(url_for("model_detail", model_id=model_id))
    return render_template("manager/train_model.html", model=model)

@app.route("/manager/models/<int:model_id>/documents/<int:doc_id>/edit", methods=["GET", "POST"])
@manager_required
def edit_training_document(model_id, doc_id):
    """Edit training document"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    doc = AITrainingDocument.query.filter_by(id=doc_id, model_id=model_id).first_or_404()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if not title or not content:
            flash("Title and content are required", "danger")
            return redirect(url_for("edit_training_document", model_id=model_id, doc_id=doc_id))
        expected_questions = request.form.get("expected_questions", "").strip().split("\n")
        expected_questions = [q.strip() for q in expected_questions if q.strip()]
        expected_answers = {}
        for q in expected_questions:
            answer = request.form.get(f"answer_{hash(q) % 10000}", "").strip()
            if answer:
                expected_answers[q] = answer
        doc.title = title
        doc.content = content
        doc.set_expected_questions(expected_questions)
        doc.set_expected_answers(expected_answers)
        model.updated_at = datetime.utcnow()
        db.session.commit()
        log_action("model_edit_document", f"Edited training document '{title}' for model '{model.name}'", g.user.id)
        flash("Training document updated successfully", "success")
        return redirect(url_for("model_detail", model_id=model_id))
    return render_template(
        "manager/edit_document.html",
        model=model,
        document=doc,
        expected_questions=doc.get_expected_questions(),
        expected_answers=doc.get_expected_answers()
    )

@app.route("/manager/models/<int:model_id>/documents/<int:doc_id>/delete", methods=["POST"])
@manager_required
def delete_training_document(model_id, doc_id):
    """Delete training document"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    doc = AITrainingDocument.query.filter_by(id=doc_id, model_id=model_id).first_or_404()
    db.session.delete(doc)
    model.updated_at = datetime.utcnow()
    db.session.commit()
    log_action("model_delete_document", f"Deleted training document '{doc.title}' from model '{model.name}'", g.user.id)
    flash("Training document deleted successfully", "success")
    return redirect(url_for("model_detail", model_id=model_id))

@app.route("/manager/models/<int:model_id>/run-training", methods=["POST"])
@manager_required
def run_model_training(model_id):
    """Run full training process for the model"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    documents = AITrainingDocument.query.filter_by(model_id=model_id).all()
    if not documents:
        flash("No training documents available. Add documents before training.", "warning")
        return redirect(url_for("model_detail", model_id=model_id))
    training_docs = []
    for doc in documents:
        training_docs.append({
            'title': doc.title,
            'content': doc.content,
            'expected_questions': doc.get_expected_questions(),
            'expected_answers': doc.get_expected_answers()
        })
    result = train_model(model_id, training_docs)
    if result.get("success", False):
        log_action("model_training", f"Completed training for model '{model.name}'", g.user.id)
        flash(result.get("message", "Training completed successfully"), "success")
    else:
        flash(result.get("message", "Training failed"), "danger")
    return redirect(url_for("model_detail", model_id=model_id))


@app.template_filter('multiply')
def multiply_filter(value, arg):
    return value * arg


@app.route("/manager/models/<int:model_id>/stats")
@manager_required
def model_stats(model_id):
    """View detailed statistics for a model"""
    model = AIModel.query.filter_by(id=model_id, created_by=g.user.id).first_or_404()
    stats_result = get_model_stats(model_id)
    if not stats_result.get("success", False):
        flash(stats_result.get("message", "Error retrieving model statistics"), "danger")
        return redirect(url_for("model_detail", model_id=model_id))

    # Restructure the stats data to match what the template expects
    data = stats_result.get("data", {})
    if not data:
        data = {
            "model_info": {
                "id": model.id,
                "name": model.name,
                "accuracy": 0.0,
                "questions_covered": 0,
                "updated_at": model.updated_at.isoformat()
            },
            "training_documents": 0,
            "accuracy_history": [],
            "questions_covered_history": [],
            "timestamps": [],
            "query_count": 0,
            "successful_responses": 0,
            "avg_response_time": 0.0
        }

    return render_template(
        "manager/model_stats.html",
        model=model,
        stats=data
    )

@app.route("/manager/analytics")
@manager_required
def manager_analytics():
    """View analytics dashboard for managers"""
    popular_questions = get_popular_questions(limit=10)
    models = AIModel.query.filter_by(created_by=g.user.id).all()
    model_stats = {}
    for model in models:
        stats = TrainingStats.query.filter_by(model_id=model.id).order_by(TrainingStats.timestamp.desc()).first()
        if stats:
            model_stats[model.name] = {
                'accuracy': stats.accuracy,
                'questions_covered': stats.questions_covered,
                'last_updated': model.updated_at.strftime('%Y-%m-%d %H:%M')
            }
    return render_template(
        "manager/analytics.html",
        popular_questions=popular_questions,
        model_stats=model_stats
    )

# --- Admin routes ---
@app.route("/admin")
@admin_required
def admin_dashboard():
    """Admin dashboard"""
    stats = {
        'users': User.query.count(),
        'chats': Chat.query.count(),
        'messages': Message.query.count(),
        'documents': Document.query.count(),
        'knowledge_items': KnowledgeBase.query.count(),
        'ai_models': AIModel.query.count()
    }
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    recent_logs = SystemLog.query.order_by(SystemLog.timestamp.desc()).limit(10).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_users=recent_users,
        recent_logs=recent_logs
    )


@app.route("/admin/users")
@admin_required
def admin_users():
    """User management for admins"""
    page = request.args.get('page', 1, type=int)
    role = request.args.get('role')
    active = request.args.get('active')
    search = request.args.get('search', '').strip()

    # Начинаем с базового запроса
    query = User.query

    # Применяем фильтры
    if role:
        query = query.filter_by(role=role)

    if active == '0':
        query = query.filter_by(is_active=False)
    elif active is None or active == '1':
        query = query.filter_by(is_active=True)

    # Применяем поиск
    if search:
        query = query.filter(
            (User.username.ilike(f'%{search}%')) |
            (User.email.ilike(f'%{search}%')) |
            (User.first_name.ilike(f'%{search}%')) |
            (User.last_name.ilike(f'%{search}%'))
        )

    # Пагинация
    users = query.order_by(User.username).paginate(
        page=page, per_page=app.config.get('ITEMS_PER_PAGE', 10), error_out=False
    )

    return render_template(
        "admin/users.html",
        users=users.items,
        pagination=users
    )

@app.route("/admin/users/create", methods=["GET", "POST"])
@admin_required
def admin_create_user():
    """Create a new user (admin only)"""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()
        role = request.form.get("role", ROLE_USER)
        is_active = request.form.get("is_active") == "on"
        error = None
        if not username:
            error = "Username is required"
        elif not email:
            error = "Email is required"
        elif not password:
            error = "Password is required"
        elif User.query.filter_by(username=username).first():
            error = "Username already taken"
        elif User.query.filter_by(email=email).first():
            error = "Email already registered"
        if error is None:
            user = User(
                username=username,
                email=email,
                role=role,
                is_active=is_active
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            log_action("admin_create_user", f"Admin created new user: {username}", g.user.id)
            flash("User created successfully", "success")
            return redirect(url_for("admin_users"))
        flash(error, "danger")
    return render_template("admin/create_user.html")

@app.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_user(user_id):
    """Edit a user (admin only)"""
    user = User.query.get_or_404(user_id)
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        role = request.form.get("role", ROLE_USER)
        is_active = request.form.get("is_active") == "on"
        new_password = request.form.get("password", "").strip()
        error = None
        if not username:
            error = "Username is required"
        elif not email:
            error = "Email is required"
        elif username != user.username and User.query.filter_by(username=username).first():
            error = "Username already taken"
        elif email != user.email and User.query.filter_by(email=email).first():
            error = "Email already registered"
        if error is None:
            old_role = user.role
            user.username = username
            user.email = email
            user.role = role
            user.is_active = is_active
            if new_password:
                user.set_password(new_password)
            db.session.commit()
            log_action("admin_edit_user", f"Admin edited user: {username}", g.user.id)
            if old_role != role:
                log_action("admin_change_role", f"Admin changed role for {username} from {old_role} to {role}", g.user.id)
            flash("User updated successfully", "success")
            return redirect(url_for("admin_users"))
        flash(error, "danger")
    return render_template("admin/edit_user.html", user=user)

@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_delete_user(user_id):
    """Delete a user (admin only)"""
    user = User.query.get_or_404(user_id)
    if user.id == g.user.id:
        flash("You cannot delete your own account", "danger")
        return redirect(url_for("admin_users"))
    username = user.username
    db.session.delete(user)
    db.session.commit()
    log_action("admin_delete_user", f"Admin deleted user: {username}", g.user.id)
    flash("User deleted successfully", "success")
    return redirect(url_for("admin_users"))

@app.route("/admin/logs")
@admin_required
def admin_logs():
    """View system logs (admin only)"""
    page = request.args.get('page', 1, type=int)
    logs = SystemLog.query.order_by(SystemLog.timestamp.desc()).paginate(
        page=page, per_page=app.config.get('ITEMS_PER_PAGE', 20), error_out=False
    )
    return render_template("admin/logs.html", logs=logs.items, pagination=logs)

@app.route("/admin/backup")
@admin_required
def admin_backup():
    """Backup management (admin only)"""
    backups = list_backups()
    return render_template("admin/backup.html", backups=backups)

@app.route("/admin/backup/create", methods=["POST"])
@admin_required
def admin_create_backup():
    """Create a new backup (admin only)"""
    backup_type = request.form.get("backup_type", "full")
    result = create_backup(backup_type, g.user.id)
    if result.get("success", False):
        flash(result.get("message", "Backup created successfully"), "success")
        log_action("admin_create_backup", f"Admin created {backup_type} backup: {result.get('filename')}", g.user.id)
    else:
        flash(result.get("message", "Backup failed"), "danger")
    return redirect(url_for("admin_backup"))

@app.route("/admin/backup/<int:backup_id>/restore", methods=["POST"])
@admin_required
def admin_restore_backup(backup_id):
    """Restore from a backup (admin only)"""
    backup = Backup.query.get_or_404(backup_id)
    result = restore_backup(backup.filename, g.user.id)
    if result.get("success", False):
        flash(result.get("message", "Backup restored successfully"), "success")
        log_action("admin_restore_backup", f"Admin restored from backup: {backup.filename}", g.user.id)
    else:
        flash(result.get("message", "Restore failed"), "danger")
    return redirect(url_for("admin_backup"))

@app.route("/admin/backup/<int:backup_id>/download")
@admin_required
def admin_download_backup(backup_id):
    """Download a backup file (admin only)"""
    backup = Backup.query.get_or_404(backup_id)
    backup_folder = app.config.get('BACKUP_FOLDER', 'static/backups')
    file_path = os.path.join(backup_folder, backup.filename)
    if not os.path.exists(file_path):
        flash("Backup file not found", "danger")
        return redirect(url_for("admin_backup"))
    log_action("admin_download_backup", f"Admin downloaded backup: {backup.filename}", g.user.id)
    return send_file(file_path, as_attachment=True)

@app.route("/admin/backup/<int:backup_id>/delete", methods=["POST"])
@admin_required
def admin_delete_backup(backup_id):
    """Delete a backup (admin only)"""
    result = delete_backup(backup_id)
    if result.get("success", False):
        flash(result.get("message", "Backup deleted successfully"), "success")
        log_action("admin_delete_backup", f"Admin deleted backup #{backup_id}", g.user.id)
    else:
        flash(result.get("message", "Delete failed"), "danger")
    return redirect(url_for("admin_backup"))

@app.route("/admin/pages")
@admin_required
def admin_pages():
    """Company page management (admin only)"""
    pages = CompanyPage.query.all()
    return render_template("admin/pages.html", pages=pages)

@app.route("/admin/pages/create", methods=["GET", "POST"])
@admin_required
def admin_create_page():
    """Create a new company page (admin only)"""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        slug = request.form.get("slug", "").strip()
        content = request.form.get("content", "").strip()
        meta_description = request.form.get("meta_description", "").strip()
        is_published = request.form.get("is_published") == "on"
        error = None
        if not title:
            error = "Title is required"
        elif not slug:
            error = "Slug is required"
        elif not content:
            error = "Content is required"
        elif CompanyPage.query.filter_by(slug=slug).first():
            error = "A page with this slug already exists"
        if error is None:
            page = CompanyPage(
                title=title,
                slug=slug,
                content=content,
                meta_description=meta_description,
                is_published=is_published,
                created_by=g.user.id
            )
            db.session.add(page)
            db.session.commit()
            log_action("admin_create_page", f"Admin created page: {title}", g.user.id)
            flash("Page created successfully", "success")
            return redirect(url_for("admin_pages"))
        flash(error, "danger")
    return render_template("admin/create_page.html")

@app.route("/admin/pages/<int:page_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_page(page_id):
    """Edit a company page (admin only)"""
    page = CompanyPage.query.get_or_404(page_id)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        slug = request.form.get("slug", "").strip()
        content = request.form.get("content", "").strip()
        meta_description = request.form.get("meta_description", "").strip()
        is_published = request.form.get("is_published") == "on"
        error = None
        if not title:
            error = "Title is required"
        elif not slug:
            error = "Slug is required"
        elif not content:
            error = "Content is required"
        elif slug != page.slug and CompanyPage.query.filter_by(slug=slug).first():
            error = "A page with this slug already exists"
        if error is None:
            page.title = title
            page.slug = slug
            page.content = content
            page.meta_description = meta_description
            page.is_published = is_published
            page.updated_at = datetime.utcnow()
            db.session.commit()
            log_action("admin_edit_page", f"Admin edited page: {title}", g.user.id)
            flash("Page updated successfully", "success")
            return redirect(url_for("admin_pages"))
        flash(error, "danger")
    return render_template("admin/edit_page.html", page=page)

@app.route("/admin/pages/<int:page_id>/delete", methods=["POST"])
@admin_required
def admin_delete_page(page_id):
    """Delete a company page (admin only)"""
    page = CompanyPage.query.get_or_404(page_id)
    title = page.title
    db.session.delete(page)
    db.session.commit()
    log_action("admin_delete_page", f"Admin deleted page: {title}", g.user.id)
    flash("Page deleted successfully", "success")
    return redirect(url_for("admin_pages"))


@app.route("/admin/knowledge", methods=["GET", "POST"])
@admin_required
def admin_knowledge():
    """Knowledge base management (admin only)"""
    # Handle admin notes form submission
    if request.method == "POST" and request.form.get("note_content"):
        note_content = request.form.get("note_content").strip()
        if note_content:
            # Create a special entry in system logs for admin notes
            admin_note = SystemLog(
                action="admin_note",
                description=note_content,
                user_id=g.user.id,
                ip_address=request.remote_addr,
                timestamp=datetime.utcnow()
            )
            db.session.add(admin_note)
            db.session.commit()
            flash("Admin note added successfully", "success")

        return redirect(url_for("admin_knowledge", _anchor="admin-notes"))

    # Получаем все записи базы знаний
    category = request.args.get('category')
    active = request.args.get('active')
    search = request.args.get('search', '').strip()

    # Начинаем с базового запроса
    query = KnowledgeBase.query

    # Применяем фильтры
    if category:
        query = query.filter_by(category=category)

    if active == '0':
        query = query.filter_by(is_active=False)
    elif active is None or active == '1':
        query = query.filter_by(is_active=True)

    # Применяем поиск
    if search:
        query = query.filter(
            (KnowledgeBase.title.ilike(f'%{search}%')) |
            (KnowledgeBase.content.ilike(f'%{search}%')) |
            (KnowledgeBase.category.ilike(f'%{search}%'))
        )

    items = query.all()

    # Получаем заметки администраторов
    admin_notes = SystemLog.query.filter_by(action="admin_note").order_by(SystemLog.timestamp.desc()).limit(10).all()

    return render_template(
        "admin/knowledge.html",
        items=items,
        admin_notes=admin_notes
    )

@app.route("/admin/knowledge/create", methods=["GET", "POST"])
@admin_required
def admin_create_knowledge():
    """Create a new knowledge base item (admin only)"""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category = request.form.get("category", "").strip()
        source = request.form.get("source", "").strip()
        is_active = request.form.get("is_active") == "on"
        if not title or not content:
            flash("Title and content are required", "danger")
            return redirect(url_for("admin_create_knowledge"))
        kb_item = KnowledgeBase(
            title=title,
            content=content,
            category=category,
            source=source,
            is_active=is_active,
            created_by=g.user.id
        )
        db.session.add(kb_item)
        db.session.commit()
        log_action("admin_create_kb", f"Admin created knowledge base item: {title}", g.user.id)
        flash("Knowledge base item created successfully", "success")
        return redirect(url_for("admin_knowledge"))
    return render_template("admin/create_knowledge.html")

@app.route("/admin/knowledge/<int:kb_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_knowledge(kb_id):
    """Edit a knowledge base item (admin only)"""
    kb_item = KnowledgeBase.query.get_or_404(kb_id)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category = request.form.get("category", "").strip()
        source = request.form.get("source", "").strip()
        is_active = request.form.get("is_active") == "on"
        if not title or not content:
            flash("Title and content are required", "danger")
            return redirect(url_for("admin_edit_knowledge", kb_id=kb_id))
        kb_item.title = title
        kb_item.content = content
        kb_item.category = category
        kb_item.source = source
        kb_item.is_active = is_active
        db.session.commit()
        log_action("admin_edit_kb", f"Admin edited knowledge base item: {title}", g.user.id)
        flash("Knowledge base item updated successfully", "success")
        return redirect(url_for("admin_knowledge"))
    return render_template("admin/edit_knowledge.html", item=kb_item)

@app.route("/admin/knowledge/<int:kb_id>/delete", methods=["POST"])
@admin_required
def admin_delete_knowledge(kb_id):
    """Delete a knowledge base item (admin only)"""
    kb_item = KnowledgeBase.query.get_or_404(kb_id)
    title = kb_item.title
    db.session.delete(kb_item)
    db.session.commit()
    log_action("admin_delete_kb", f"Admin deleted knowledge base item: {title}", g.user.id)
    flash("Knowledge base item deleted successfully", "success")
    return redirect(url_for("admin_knowledge"))

@app.route("/admin/documents")
@admin_required
def admin_documents():
    """Document management (admin only)"""
    documents = Document.query.all()
    return render_template("admin/documents.html", documents=documents)


@app.route("/admin/documents/upload", methods=["GET", "POST"])
@admin_required
def admin_upload_document():
    """Upload a new document (admin only)"""
    if request.method == "POST":
        if 'document_file' not in request.files:
            flash('No file part', 'danger')
            return redirect(request.url)
        file = request.files['document_file']
        if file.filename == '':
            flash('No selected file', 'danger')
            return redirect(request.url)

        # Исправляем проверку расширения файла
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            content = extract_text_from_file(filepath)

            # Получаем расширение файла безопасным способом
            file_ext = ''
            if '.' in filename:
                file_ext = filename.rsplit('.', 1)[1].lower()
            else:
                file_ext = 'txt'  # Если расширение не указано, используем txt

            document = Document(
                title=request.form.get("title") or filename,
                filename=filename,
                content=content,
                document_type=file_ext,
                uploaded_by=g.user.id,
                is_active=True
            )
            db.session.add(document)
            db.session.commit()
            log_action("admin_upload_document", f"Admin uploaded document: {document.title}", g.user.id)
            flash("Document uploaded successfully", "success")
            return redirect(url_for("admin_documents"))
        else:
            flash(f"File type not allowed. Allowed types: {', '.join(app.config['ALLOWED_EXTENSIONS'])}", "danger")
    return render_template("admin/upload_document.html")

@app.route("/proxy_image/<path:image_url>")
def proxy_image(image_url):
    """Proxy for external img to avoid CORS issues"""
    try:
        response = requests.get(image_url, stream=True, timeout=5)
        if response.status_code == 200:
            return send_file(
                io.BytesIO(response.content),
                mimetype=response.headers.get('content-type', 'image/jpeg')
            )
        else:
            return send_file('static/img/image_not_found.jpg', mimetype='image/jpeg')
    except:
        return send_file('static/img/image_not_found.jpg', mimetype='image/jpeg')

@app.route("/admin/documents/<int:doc_id>/delete", methods=["POST"])
@admin_required
def admin_delete_document(doc_id):
    """Delete a document (admin only)"""
    document = Document.query.get_or_404(doc_id)
    filename = document.filename
    title = document.title
    db.session.delete(document)
    db.session.commit()
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.exists(filepath):
        os.remove(filepath)
    log_action("admin_delete_document", f"Admin deleted document: {title}", g.user.id)
    flash("Document deleted successfully", "success")
    return redirect(url_for("admin_documents"))

# Улучшенная обработка ошибок
@app.errorhandler(404)
def page_not_found(e):
    try:
        return render_template('error/404.html'), 404
    except Exception as error:
        app.logger.error(f"Error rendering 404 template: {str(error)}")
        return "404 - Страница не найдена", 404

@app.errorhandler(500)
def internal_server_error(e):
    try:
        app.logger.error(f"Internal server error: {str(e)}")
        return render_template('error/500.html'), 500
    except Exception as error:
        app.logger.error(f"Error rendering 500 template: {str(error)}")
        return "500 - Внутренняя ошибка сервера", 500

# Обработка всех других ошибок
@app.errorhandler(Exception)
def handle_exception(e):
    app.logger.error(f"Unhandled exception: {str(e)}")
    # Возвращаем страницу 500 или текст
    try:
        return render_template('error/500.html'), 500
    except:
        return "500 - Внутренняя ошибка сервера", 500


# --- Database initialization ---
def init_db():
    """Initialize database with default data"""
    with app.app_context():
        try:
            from db_import import import_database
            import_database()
        except Exception as e:
            print(f"Ошибка при импорте базы данных: {str(e)}")

            # Продолжаем обычную инициализацию...
        with app.app_context():
            try:
                db.create_all()
                if User.query.count() == 0:
                    # Create default admin user
                    admin = User(
                        username='admin',
                        email='admin@example.com',
                        role=ROLE_ADMIN,
                        is_active=True
                    )
                    admin.set_password('admin123')
                    db.session.add(admin)
                    # Create a default manager user
                    manager = User(
                        username='manager',
                        email='manager@example.com',
                        role=ROLE_MANAGER,
                        is_active=True
                    )
                    manager.set_password('manager123')
                    db.session.add(manager)
                    # Create a default regular user
                    user = User(
                        username='user',
                        email='user@example.com',
                        role=ROLE_USER,
                        is_active=True
                    )
                    user.set_password('user123')
                    db.session.add(user)
                    # Create default company pages
                    home_page = CompanyPage(
                        title='Home',
                        slug='home',
                        content='<h1>Welcome to ExampleCorp</h1><p>We provide innovative solutions for modern businesses.</p>',
                        is_published=True,
                        created_by=1
                    )
                    db.session.add(home_page)
                    about_page = CompanyPage(
                        title='About Us',
                        slug='about',
                        content='<h1>About ExampleCorp</h1><p>ExampleCorp was founded in 2015 with a mission to revolutionize how businesses operate.</p>',
                        is_published=True,
                        created_by=1
                    )
                    db.session.add(about_page)
                    services_page = CompanyPage(
                        title='Our Services',
                        slug='services',
                        content='<h1>Our Services</h1><p>We offer a wide range of services to meet your business needs.</p>',
                        is_published=True,
                        created_by=1
                    )
                    db.session.add(services_page)
                    # Create default knowledge base items
                    kb1 = KnowledgeBase(
                        title='Company Overview',
                        content='ExampleCorp is a leading provider of business solutions with offices in 10 countries.',
                        category='Company',
                        is_active=True,
                        created_by=1
                    )
                    db.session.add(kb1)
                    kb2 = KnowledgeBase(
                        title='Product Information',
                        content='Our flagship product, ExampleSuite, helps businesses streamline their operations.',
                        category='Products',
                        is_active=True,
                        created_by=1
                    )
                    db.session.add(kb2)
                    # Create default AI model
                    model = AIModel(
                        name='General Assistant',
                        description='Default AI model for general inquiries',
                        created_by=2,
                        is_active=True
                    )
                    model.set_parameters({
                        'temperature': 0.7,
                        'max_tokens': 1024,
                        'top_p': 1.0
                    })
                    db.session.add(model)
                    db.session.commit()
                    print("Database initialized with default data")
                else:
                    print("Database already contains data")
            except Exception as e:
                db.session.rollback()
                print(f"Error initializing database: {str(e)}")
                traceback.print_exc()

    # --- Main entry point ---
    if __name__ == "__main__":
        for folder in [
            app.config.get('UPLOAD_FOLDER'),
            app.config.get('BACKUP_FOLDER'),
            app.config.get('LOG_FOLDER')
        ]:
            if folder:
                os.makedirs(folder, exist_ok=True)
        init_db()
        app.run(debug=True)
