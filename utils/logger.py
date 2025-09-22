import os
import logging
from datetime import datetime
from flask import request, g
from models import db, SystemLog


# Configure logging
def setup_logger(app):
    log_folder = app.config.get('LOG_FOLDER', 'logs')
    if not os.path.exists(log_folder):
        os.makedirs(log_folder)

    log_level = getattr(logging, app.config.get('LOG_LEVEL', 'INFO'))
    log_format = app.config.get('LOG_FORMAT', '%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    log_file = app.config.get('LOG_FILE', os.path.join(log_folder, 'app.log'))

    handler = logging.FileHandler(log_file)
    handler.setFormatter(logging.Formatter(log_format))

    app_logger = logging.getLogger(app.name)
    app_logger.setLevel(log_level)
    app_logger.addHandler(handler)

    return app_logger


# Log system action
def log_action(action, description=None, user_id=None):
    """
    Log an action to both the file logger and the database

    Args:
        action (str): The action being performed
        description (str, optional): Description of the action
        user_id (int, optional): ID of the user performing the action
    """
    try:
        # Get user_id from session if not provided and user is logged in
        if user_id is None and hasattr(g, 'user') and g.user:
            user_id = g.user.id

        # Create database log entry
        log_entry = SystemLog(
            action=action,
            description=description,
            user_id=user_id,
            ip_address=request.remote_addr if request else None,
            timestamp=datetime.utcnow()
        )

        db.session.add(log_entry)
        db.session.commit()

        # Also log to file
        logger = logging.getLogger('app')
        logger.info(f"[{action}] {description} | User: {user_id} | IP: {request.remote_addr if request else 'N/A'}")

        return True
    except Exception as e:
        # Fallback to file logging if database logging fails
        logger = logging.getLogger('app')
        logger.error(f"Failed to log action to database: {str(e)}")
        logger.info(f"[{action}] {description} | User: {user_id} | IP: {request.remote_addr if request else 'N/A'}")

        return False


# Get recent logs
def get_recent_logs(limit=100):
    """
    Get recent system logs

    Args:
        limit (int): Maximum number of logs to return

    Returns:
        list: List of SystemLog objects
    """
    return SystemLog.query.order_by(SystemLog.timestamp.desc()).limit(limit).all()


# Get user activity logs
def get_user_logs(user_id, limit=50):
    """
    Get logs for a specific user

    Args:
        user_id (int): User ID
        limit (int): Maximum number of logs to return

    Returns:
        list: List of SystemLog objects for the user
    """
    return SystemLog.query.filter_by(user_id=user_id).order_by(SystemLog.timestamp.desc()).limit(limit).all()