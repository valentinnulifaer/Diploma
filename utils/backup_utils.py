import os
import json
import shutil
import zipfile
import tempfile
import datetime
from sqlalchemy import inspect
from flask import current_app
from models import db, Backup, User, Chat, Message, Document, KnowledgeBase


def create_backup(backup_type, user_id):
    """
    Create a system backup

    Args:
        backup_type (str): Type of backup ('full', 'chats', 'knowledge', 'documents')
        user_id (int): ID of user creating the backup

    Returns:
        dict: Result with success status, message, and filename if successful
    """
    try:
        # Create backup folder if it doesn't exist
        backup_folder = current_app.config.get('BACKUP_FOLDER', 'static/backups')
        if not os.path.exists(backup_folder):
            os.makedirs(backup_folder)

        # Generate backup filename
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{backup_type}_backup_{timestamp}.zip"
        filepath = os.path.join(backup_folder, filename)

        # Create temporary directory for backup files
        with tempfile.TemporaryDirectory() as temp_dir:
            # Export data based on backup type
            if backup_type == 'full':
                backup_data = _export_all_data()
            elif backup_type == 'chats':
                backup_data = _export_chats_data()
            elif backup_type == 'knowledge':
                backup_data = _export_knowledge_data()
            elif backup_type == 'documents':
                backup_data = _export_documents_data()
            else:
                return {"success": False, "message": f"Unknown backup type: {backup_type}"}

            # Write backup data to JSON file
            with open(os.path.join(temp_dir, 'backup.json'), 'w', encoding='utf-8') as f:
                json.dump(backup_data, f, ensure_ascii=False, indent=2)

            # If document backup, also copy document files
            if backup_type in ['full', 'documents']:
                _backup_document_files(temp_dir)

            # Create ZIP archive
            with zipfile.ZipFile(filepath, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, _, files in os.walk(temp_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        zipf.write(file_path, os.path.relpath(file_path, temp_dir))

        # Calculate filesize
        filesize = os.path.getsize(filepath)

        # Record backup in database
        backup = Backup(
            filename=filename,
            backup_type=backup_type,
            created_by=user_id,
            filesize=filesize
        )
        db.session.add(backup)
        db.session.commit()

        return {
            "success": True,
            "message": f"{backup_type.capitalize()} backup created successfully",
            "filename": filename,
            "filesize": filesize
        }
    except Exception as e:
        return {"success": False, "message": f"Backup failed: {str(e)}"}


def restore_backup(filename, user_id):
    """
    Restore system from a backup

    Args:
        filename (str): Name of the backup file
        user_id (int): ID of user performing the restore

    Returns:
        dict: Result with success status and message
    """
    try:
        # Verify file exists
        backup_folder = current_app.config.get('BACKUP_FOLDER', 'static/backups')
        filepath = os.path.join(backup_folder, filename)

        if not os.path.exists(filepath):
            return {"success": False, "message": "Файл резервной копии не найден"}

        # Create temporary directory for extraction
        with tempfile.TemporaryDirectory() as temp_dir:
            # Extract ZIP file
            with zipfile.ZipFile(filepath, 'r') as zipf:
                zipf.extractall(temp_dir)

            # Check if backup.json exists
            backup_json_path = os.path.join(temp_dir, 'backup.json')
            if not os.path.exists(backup_json_path):
                return {"success": False, "message": "Неверный формат резервной копии: отсутствует файл backup.json"}

            # Load backup data
            with open(backup_json_path, 'r', encoding='utf-8') as f:
                try:
                    backup_data = json.load(f)
                except json.JSONDecodeError:
                    return {"success": False, "message": "Неверный формат JSON в файле резервной копии"}

            # Detect backup type
            backup_type = _determine_backup_type(backup_data)
            if not backup_type or backup_type == 'unknown':
                return {"success": False, "message": "Не удалось определить тип резервной копии"}

            # Validate backup data structure
            if not _validate_backup_data(backup_data, backup_type):
                return {"success": False, "message": "Повреждённые данные или неверная структура резервной копии"}

            # Restore data based on type
            if backup_type == 'full':
                result = _restore_all_data(backup_data, temp_dir)
            elif backup_type == 'chats':
                result = _restore_chats_data(backup_data)
            elif backup_type == 'knowledge':
                result = _restore_knowledge_data(backup_data)
            elif backup_type == 'documents':
                result = _restore_documents_data(backup_data, temp_dir)
            else:
                return {"success": False, "message": "Неподдерживаемый тип резервной копии"}

            if not result["success"]:
                return result

            # Log the successful restore
            try:
                log_action = getattr(current_app, 'log_action', None)
                if log_action and callable(log_action):
                    log_action("admin_restore_backup", f"Admin restored from backup: {filename}", user_id)
            except Exception as e:
                print(f"Failed to log backup restore: {str(e)}")

            return {
                "success": True,
                "message": f"Данные {backup_type} успешно восстановлены из резервной копии",
                "details": result.get("details", {})
            }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "message": f"Ошибка восстановления: {str(e)}"}


def _validate_backup_data(backup_data, backup_type):
    """Validate backup data structure based on type"""
    try:
        # Check basic structure
        if 'metadata' not in backup_data:
            return False

        metadata = backup_data.get('metadata', {})
        if 'type' not in metadata or 'timestamp' not in metadata:
            return False

        # Check specific data based on type
        if backup_type == 'full':
            required_keys = ['users', 'chats', 'messages', 'documents', 'knowledge_base']
        elif backup_type == 'chats':
            required_keys = ['chats', 'messages']
        elif backup_type == 'knowledge':
            required_keys = ['knowledge_base']
        elif backup_type == 'documents':
            required_keys = ['documents']
        else:
            return False

        # Check if all required data sections exist
        for key in required_keys:
            if key not in backup_data:
                return False

        return True
    except Exception:
        return False


def _restore_all_data(backup_data, temp_dir):
    """Restore all data from backup"""
    try:
        # Use a transaction so we can roll back if there's an error
        db.session.begin_nested()

        # Restore users (except admin users to prevent locking out)
        admin_ids = [user.id for user in User.query.filter_by(role='admin').all()]
        restored_users = 0

        # Keep track of original ID to new ID mapping for foreign keys
        id_mapping = {'users': {}, 'chats': {}, 'documents': {}, 'knowledge_base': {}}

        # Create or update users
        for user_data in backup_data.get('users', []):
            if user_data['id'] not in admin_ids:
                original_id = user_data['id']
                restored_user = _restore_record(User, user_data)

                if restored_user and hasattr(restored_user, 'id'):
                    id_mapping['users'][original_id] = restored_user.id
                    restored_users += 1

        # Restore chats with updated user_id references
        restored_chats = 0
        for chat_data in backup_data.get('chats', []):
            original_id = chat_data['id']

            # Update foreign key references
            if 'user_id' in chat_data and chat_data['user_id'] in id_mapping['users']:
                chat_data['user_id'] = id_mapping['users'][chat_data['user_id']]

            restored_chat = _restore_record(Chat, chat_data)

            if restored_chat and hasattr(restored_chat, 'id'):
                id_mapping['chats'][original_id] = restored_chat.id
                restored_chats += 1

        # Restore messages with updated chat_id references
        restored_messages = 0
        for message_data in backup_data.get('messages', []):
            if 'chat_id' in message_data and message_data['chat_id'] in id_mapping['chats']:
                message_data['chat_id'] = id_mapping['chats'][message_data['chat_id']]

                # Only restore message if we have a valid chat reference
                _restore_record(Message, message_data)
                restored_messages += 1

        # Restore knowledge base
        restored_kb = 0
        for kb_data in backup_data.get('knowledge_base', []):
            original_id = kb_data['id']

            # Update creator reference if needed
            if 'created_by' in kb_data and kb_data['created_by'] in id_mapping['users']:
                kb_data['created_by'] = id_mapping['users'][kb_data['created_by']]

            restored_kb_item = _restore_record(KnowledgeBase, kb_data)

            if restored_kb_item and hasattr(restored_kb_item, 'id'):
                id_mapping['knowledge_base'][original_id] = restored_kb_item.id
                restored_kb += 1

        # Restore documents and files
        documents_dir = os.path.join(temp_dir, 'documents')
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/uploads')
        os.makedirs(upload_folder, exist_ok=True)

        restored_docs = 0
        restored_files = 0

        for doc_data in backup_data.get('documents', []):
            original_id = doc_data['id']

            # Update uploader reference if needed
            if 'uploaded_by' in doc_data and doc_data['uploaded_by'] in id_mapping['users']:
                doc_data['uploaded_by'] = id_mapping['users'][doc_data['uploaded_by']]

            restored_doc = _restore_record(Document, doc_data)

            if restored_doc and hasattr(restored_doc, 'id'):
                id_mapping['documents'][original_id] = restored_doc.id
                restored_docs += 1

                # Copy document file if it exists in backup
                if os.path.exists(documents_dir):
                    source_path = os.path.join(documents_dir, doc_data['filename'])
                    if os.path.exists(source_path):
                        dest_path = os.path.join(upload_folder, doc_data['filename'])
                        try:
                            shutil.copy2(source_path, dest_path)
                            restored_files += 1
                        except Exception as e:
                            print(f"Failed to copy file {doc_data['filename']}: {str(e)}")

        # Commit the transaction
        db.session.commit()

        return {
            "success": True,
            "details": {
                "users": restored_users,
                "chats": restored_chats,
                "messages": restored_messages,
                "knowledge_items": restored_kb,
                "documents": restored_docs,
                "files": restored_files
            }
        }
    except Exception as e:
        # Rollback in case of error
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return {"success": False, "message": f"Ошибка восстановления данных: {str(e)}"}


def _restore_record(model, record_data):
    """Restore a single record to the database with better error handling"""
    try:
        # Make a copy of the data so we don't modify the original
        data = record_data.copy()
        record_id = data.get('id')

        # Check if record already exists
        existing = model.query.get(record_id)

        if existing:
            # Update existing record
            for key, value in data.items():
                if key != 'id' and hasattr(existing, key):
                    try:
                        setattr(existing, key, value)
                    except Exception as e:
                        print(f"Error setting {key}={value} on {model.__name__}: {str(e)}")
            return existing
        else:
            # Create new record
            record = model()
            for key, value in data.items():
                if hasattr(record, key):
                    try:
                        setattr(record, key, value)
                    except Exception as e:
                        print(f"Error setting {key}={value} on {model.__name__}: {str(e)}")

            db.session.add(record)
            return record
    except Exception as e:
        print(f"Error restoring {model.__name__} record: {str(e)}")
        return None


def list_backups():
    """
    Get list of available backups

    Returns:
        list: List of Backup objects
    """
    return Backup.query.order_by(Backup.created_at.desc()).all()


def delete_backup(backup_id):
    """
    Delete a backup file and record

    Args:
        backup_id (int): ID of the backup to delete

    Returns:
        dict: Result with success status and message
    """
    backup = Backup.query.get(backup_id)
    if not backup:
        return {"success": False, "message": "Backup not found"}

    try:
        # Delete file
        backup_folder = current_app.config.get('BACKUP_FOLDER', 'static/backups')
        filepath = os.path.join(backup_folder, backup.filename)
        if os.path.exists(filepath):
            os.remove(filepath)

        # Delete record
        db.session.delete(backup)
        db.session.commit()

        return {"success": True, "message": "Backup deleted successfully"}
    except Exception as e:
        return {"success": False, "message": f"Failed to delete backup: {str(e)}"}


# Helper functions for backup operations
def _export_all_data():
    """Export all database data to a dictionary"""
    data = {
        "metadata": {
            "type": "full",
            "timestamp": datetime.datetime.now().isoformat(),
            "version": "1.0"
        },
        "users": _query_to_dict(User.query.all()),
        "chats": _query_to_dict(Chat.query.all()),
        "messages": _query_to_dict(Message.query.all()),
        "documents": _query_to_dict(Document.query.all()),
        "knowledge_base": _query_to_dict(KnowledgeBase.query.all())
    }
    return data


def _export_chats_data():
    """Export chat-related data to a dictionary"""
    data = {
        "metadata": {
            "type": "chats",
            "timestamp": datetime.datetime.now().isoformat(),
            "version": "1.0"
        },
        "chats": _query_to_dict(Chat.query.all()),
        "messages": _query_to_dict(Message.query.all())
    }
    return data


def _export_knowledge_data():
    """Export knowledge base data to a dictionary"""
    data = {
        "metadata": {
            "type": "knowledge",
            "timestamp": datetime.datetime.now().isoformat(),
            "version": "1.0"
        },
        "knowledge_base": _query_to_dict(KnowledgeBase.query.all())
    }
    return data


def _export_documents_data():
    """Export documents data to a dictionary"""
    data = {
        "metadata": {
            "type": "documents",
            "timestamp": datetime.datetime.now().isoformat(),
            "version": "1.0"
        },
        "documents": _query_to_dict(Document.query.all())
    }
    return data


def _backup_document_files(temp_dir):
    """Copy document files to backup directory"""
    documents_dir = os.path.join(temp_dir, 'documents')
    os.makedirs(documents_dir, exist_ok=True)

    upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/uploads')
    if os.path.exists(upload_folder):
        for doc in Document.query.all():
            source_path = os.path.join(upload_folder, doc.filename)
            if os.path.exists(source_path):
                dest_path = os.path.join(documents_dir, doc.filename)
                shutil.copy2(source_path, dest_path)


def _determine_backup_type(backup_data):
    """Determine the type of backup from the data"""
    metadata = backup_data.get('metadata', {})
    return metadata.get('type', 'unknown')


def _restore_all_data(backup_data, temp_dir):
    """Restore all data from backup"""
    try:
        # Restore users (except admin users to prevent locking out)
        admin_ids = [user.id for user in User.query.filter_by(role='admin').all()]
        for user_data in backup_data.get('users', []):
            if user_data['id'] not in admin_ids:
                _restore_record(User, user_data)

        # Restore chats and messages
        for chat_data in backup_data.get('chats', []):
            _restore_record(Chat, chat_data)

        for message_data in backup_data.get('messages', []):
            _restore_record(Message, message_data)

        # Restore knowledge base
        for kb_data in backup_data.get('knowledge_base', []):
            _restore_record(KnowledgeBase, kb_data)

        # Restore documents and files
        documents_dir = os.path.join(temp_dir, 'documents')
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/uploads')
        os.makedirs(upload_folder, exist_ok=True)

        for doc_data in backup_data.get('documents', []):
            _restore_record(Document, doc_data)

            # Copy document file if it exists in backup
            if os.path.exists(documents_dir):
                source_path = os.path.join(documents_dir, doc_data['filename'])
                if os.path.exists(source_path):
                    dest_path = os.path.join(upload_folder, doc_data['filename'])
                    shutil.copy2(source_path, dest_path)

        db.session.commit()
        return {
            "success": True,
            "details": {
                "users": len(backup_data.get('users', [])),
                "chats": len(backup_data.get('chats', [])),
                "messages": len(backup_data.get('messages', [])),
                "documents": len(backup_data.get('documents', [])),
                "knowledge_items": len(backup_data.get('knowledge_base', []))
            }
        }
    except Exception as e:
        db.session.rollback()
        return {"success": False, "message": f"Failed to restore full backup: {str(e)}"}


def _restore_chats_data(backup_data):
    """Restore chat data from backup"""
    try:
        # Restore chats
        for chat_data in backup_data.get('chats', []):
            _restore_record(Chat, chat_data)

        # Restore messages
        for message_data in backup_data.get('messages', []):
            _restore_record(Message, message_data)

        db.session.commit()
        return {
            "success": True,
            "details": {
                "chats": len(backup_data.get('chats', [])),
                "messages": len(backup_data.get('messages', []))
            }
        }
    except Exception as e:
        db.session.rollback()
        return {"success": False, "message": f"Failed to restore chats: {str(e)}"}


def _restore_knowledge_data(backup_data):
    """Restore knowledge base data from backup"""
    try:
        for kb_data in backup_data.get('knowledge_base', []):
            _restore_record(KnowledgeBase, kb_data)

        db.session.commit()
        return {
            "success": True,
            "details": {
                "knowledge_items": len(backup_data.get('knowledge_base', []))
            }
        }
    except Exception as e:
        db.session.rollback()
        return {"success": False, "message": f"Failed to restore knowledge base: {str(e)}"}


def _restore_documents_data(backup_data, temp_dir):
    """Restore documents data from backup"""
    try:
        documents_dir = os.path.join(temp_dir, 'documents')
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/uploads')
        os.makedirs(upload_folder, exist_ok=True)

        restored_count = 0
        for doc_data in backup_data.get('documents', []):
            _restore_record(Document, doc_data)

            # Copy document file if it exists in backup
            if os.path.exists(documents_dir):
                source_path = os.path.join(documents_dir, doc_data['filename'])
                if os.path.exists(source_path):
                    dest_path = os.path.join(upload_folder, doc_data['filename'])
                    shutil.copy2(source_path, dest_path)
                    restored_count += 1

        db.session.commit()
        return {
            "success": True,
            "details": {
                "documents": len(backup_data.get('documents', [])),
                "files_restored": restored_count
            }
        }
    except Exception as e:
        db.session.rollback()
        return {"success": False, "message": f"Failed to restore documents: {str(e)}"}


def _query_to_dict(query_result):
    """Convert SQLAlchemy query result to list of dictionaries"""
    result = []
    for obj in query_result:
        item = {}
        table = obj.__table__
        for column in table.columns:
            value = getattr(obj, column.name)
            # Convert datetime to ISO format string
            if isinstance(value, datetime.datetime):
                value = value.isoformat()
            item[column.name] = value
        result.append(item)
    return result


def _restore_record(model, record_data):
    """Restore a single record to the database"""
    # Check if record already exists
    existing = model.query.get(record_data['id'])

    if existing:
        # Update existing record
        for key, value in record_data.items():
            if key != 'id' and hasattr(existing, key):
                setattr(existing, key, value)
    else:
        # Create new record
        record = model()
        for key, value in record_data.items():
            if hasattr(record, key):
                setattr(record, key, value)
        db.session.add(record)