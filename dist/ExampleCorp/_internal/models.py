from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json

db = SQLAlchemy()

# User roles
ROLE_USER = 'user'
ROLE_MANAGER = 'manager'
ROLE_ADMIN = 'admin'


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default=ROLE_USER, nullable=False)
    first_name = db.Column(db.String(50))
    last_name = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    # Relationships
    chats = db.relationship('Chat', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    created_models = db.relationship('AIModel', backref='creator', lazy='dynamic', foreign_keys='AIModel.created_by')
    created_documents = db.relationship('Document', backref='uploader', lazy='dynamic',
                                        foreign_keys='Document.uploaded_by')
    created_kb_items = db.relationship('KnowledgeBase', backref='creator', lazy='dynamic',
                                       foreign_keys='KnowledgeBase.created_by')
    created_pages = db.relationship('CompanyPage', backref='creator', lazy='dynamic',
                                    foreign_keys='CompanyPage.created_by')
    created_backups = db.relationship('Backup', backref='creator', lazy='dynamic', foreign_keys='Backup.created_by')
    logs = db.relationship('SystemLog', backref='user', lazy='dynamic', foreign_keys='SystemLog.user_id')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256', salt_length=8)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == ROLE_ADMIN

    def is_manager(self):
        return self.role == ROLE_MANAGER or self.role == ROLE_ADMIN

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'is_active': self.is_active
        }


class AIModel(db.Model):
    __tablename__ = 'ai_models'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    parameters = db.Column(db.Text)  # JSON string with model parameters

    # Relationships
    training_documents = db.relationship('AITrainingDocument', backref='model', lazy='dynamic',
                                         cascade='all, delete-orphan')
    stats = db.relationship('TrainingStats', backref='model', lazy='dynamic', cascade='all, delete-orphan')
    chats = db.relationship('Chat', backref='ai_model', lazy='dynamic')

    def set_parameters(self, params_dict):
        self.parameters = json.dumps(params_dict)

    def get_parameters(self):
        if not self.parameters:
            return {}
        return json.loads(self.parameters)


class AITrainingDocument(db.Model):
    __tablename__ = 'ai_training_documents'
    id = db.Column(db.Integer, primary_key=True)
    model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50))
    expected_questions = db.Column(db.Text)  # JSON string with expected questions
    expected_answers = db.Column(db.Text)  # JSON string with expected answers
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))

    def set_expected_questions(self, questions_list):
        self.expected_questions = json.dumps(questions_list)

    def get_expected_questions(self):
        if not self.expected_questions:
            return []
        return json.loads(self.expected_questions)

    def set_expected_answers(self, answers_dict):
        self.expected_answers = json.dumps(answers_dict)

    def get_expected_answers(self):
        if not self.expected_answers:
            return {}
        return json.loads(self.expected_answers)


class KnowledgeBase(db.Model):
    __tablename__ = 'knowledge_base'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50))
    source = db.Column(db.String(200))
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Chat(db.Model):
    __tablename__ = 'chats'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(100), default='New Chat')
    ai_model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_archived = db.Column(db.Boolean, default=False)

    # Relationships
    messages = db.relationship('Message', backref='chat', lazy='dynamic', cascade='all, delete-orphan')


class Message(db.Model):
    __tablename__ = 'messages'
    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.Integer, db.ForeignKey('chats.id'), nullable=False)
    sender = db.Column(db.String(10), nullable=False)  # 'user' or 'bot'
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    has_suggestions = db.Column(db.Boolean, default=False)
    suggestions = db.Column(db.Text)  # JSON string with suggestions

    def set_suggestions(self, suggestions_list):
        self.suggestions = json.dumps(suggestions_list)
        self.has_suggestions = len(suggestions_list) > 0

    def get_suggestions(self):
        if not self.suggestions:
            return []
        return json.loads(self.suggestions)


class Document(db.Model):
    __tablename__ = 'documents'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text)
    document_type = db.Column(db.String(50))
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class CompanyPage(db.Model):
    __tablename__ = 'company_pages'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(100), nullable=False, unique=True)
    content = db.Column(db.Text, nullable=False)
    meta_description = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    is_published = db.Column(db.Boolean, default=True)


class SystemLog(db.Model):
    __tablename__ = 'system_logs'
    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    ip_address = db.Column(db.String(45))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


class Backup(db.Model):
    __tablename__ = 'backups'
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    backup_type = db.Column(db.String(20), nullable=False)  # 'full', 'chats', etc.
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    filesize = db.Column(db.Integer)  # Size in bytes


class TrainingStats(db.Model):
    __tablename__ = 'training_stats'
    id = db.Column(db.Integer, primary_key=True)
    model_id = db.Column(db.Integer, db.ForeignKey('ai_models.id'), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    accuracy = db.Column(db.Float)
    questions_covered = db.Column(db.Integer)
    test_results = db.Column(db.Text)  # JSON string with test results

    def set_test_results(self, results_dict):
        self.test_results = json.dumps(results_dict)

    def get_test_results(self):
        if not self.test_results:
            return {}
        return json.loads(self.test_results)