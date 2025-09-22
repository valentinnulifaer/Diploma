from datetime import datetime, timedelta
from models import (
    db,
    Chat,
    Message,
    AIModel,
    CompanyPage,
    KnowledgeBase
)
from utils.ai_utils import get_ai_response, build_context_for_chat, generate_suggestions

from datetime import datetime
from models import db, Chat


def create_chat(user_id, title="Новый чат", ai_model_id=None):
    """
    Создание нового чата для пользователя

    Args:
        user_id (int): ID пользователя
        title (str, optional): Название чата
        ai_model_id (int или None, optional): ID ИИ-модели

    Returns:
        Chat: Созданный объект чата
    """
    # Исправление: Убеждаемся, что пустая строка будет преобразована в None
    if ai_model_id == '':
        ai_model_id = None

    chat = Chat(
        user_id=user_id,
        title=title,
        ai_model_id=ai_model_id,
        created_at=datetime.utcnow()
    )
    db.session.add(chat)
    db.session.commit()
    return chat


def archive_chat(chat_id, user_id=None):
    """
    Archive or unarchive a chat

    Args:
        chat_id (int): Chat ID
        user_id (int, optional): User ID for permission check

    Returns:
        dict: Status result
    """
    chat = Chat.query.get(chat_id)

    if not chat:
        return {"success": False, "message": "Chat not found"}

    # If user_id provided, verify ownership
    if user_id and chat.user_id != user_id:
        return {"success": False, "message": "Permission denied"}

    # Toggle the archive status
    chat.is_archived = not chat.is_archived
    db.session.commit()

    message = "Chat unarchived successfully" if not chat.is_archived else "Chat archived successfully"
    return {"success": True, "message": message}


def get_user_chats(user_id, include_archived=False, page=1, per_page=10):
    """
    Get chats for a user

    Args:
        user_id (int): User ID
        include_archived (bool): Whether to include archived chats
        page (int): Page number for pagination
        per_page (int): Items per page

    Returns:
        list: List of Chat objects
    """
    query = Chat.query.filter_by(user_id=user_id)

    if not include_archived:
        query = query.filter_by(is_archived=False)

    return query.order_by(Chat.updated_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )


def get_chat_messages(chat_id, user_id=None, page=1, per_page=50):
    """
    Get messages for a chat

    Args:
        chat_id (int): Chat ID
        user_id (int, optional): User ID for permission check
        page (int): Page number for pagination
        per_page (int): Items per page

    Returns:
        list or dict: List of Message objects or error dict
    """
    chat = Chat.query.get(chat_id)

    if not chat:
        return {"success": False, "message": "Chat not found"}

    # If user_id provided, verify ownership
    if user_id and chat.user_id != user_id:
        return {"success": False, "message": "Permission denied"}

    return Message.query.filter_by(chat_id=chat_id).order_by(
        Message.created_at
    ).paginate(page=page, per_page=per_page, error_out=False)


def process_message(chat_id, user_message, api_key, app_config=None):
    """
    Process a user message and get AI response

    Args:
        chat_id (int): Chat ID
        user_message (str): User's message text
        api_key (str): AI API key
        app_config (dict): Application configuration

    Returns:
        dict: Processing result
    """
    try:
        # Get chat
        chat = Chat.query.get(chat_id)
        if not chat:
            return {"success": False, "message": "Чат не найден"}

        # Save user message
        user_msg = Message(
            chat_id=chat.id,
            sender="user",
            content=user_message,
            created_at=datetime.utcnow()
        )
        db.session.add(user_msg)
        db.session.commit()

        # Get AI model
        model_name = app_config.get('DEFAULT_MODEL', 'deepseek/deepseek-r1')
        if chat.ai_model_id:
            try:
                ai_model = AIModel.query.get(chat.ai_model_id)
                if ai_model and ai_model.is_active:
                    # Не используем объект модели напрямую, а используем только идентификатор модели
                    # Вместо: model_name = ai_model
                    model_name = model_name  # Используем дефолтную модель
            except Exception as e:
                # Log the error but continue with default model
                print(f"Error getting model: {str(e)}")
                # Don't return error, just continue with default model

        # Get context information
        company_pages = CompanyPage.query.filter_by(is_published=True).all()
        knowledge_items = KnowledgeBase.query.filter_by(is_active=True).all()

        # Build context
        context = build_context_for_chat(
            chat_id,
            model_id=chat.ai_model_id,
            company_pages=company_pages,
            knowledge_items=knowledge_items
        )

        # Create prompt
        prompt = f"""Вы помощник на сайте компании. Помогите пользователю, предоставив информацию из базы знаний компании. Используйте следующую информацию:

{context}

Запрос пользователя: {user_message}

Дайте краткий и полезный ответ. Если вы не знаете ответа на основе предоставленной информации, предложите, что пользователь может проверить вместо этого.
"""

        # Get AI response
        api_url = app_config.get('OPENROUTER_API_URL', 'https://openrouter.ai/api/v1/chat/completions')
        ai_response = get_ai_response(prompt, api_key, model=model_name, api_url=api_url)

        if ai_response['status'] != 'success':
            return {"success": False, "message": ai_response['content']}

        # Generate suggestions
        suggestions = generate_suggestions(user_message, ai_response['content'], company_pages)

        # Save bot message
        bot_msg = Message(
            chat_id=chat.id,
            sender="bot",
            content=ai_response['content'],
            created_at=datetime.utcnow()
        )

        # Add suggestions if any
        if suggestions:
            bot_msg.set_suggestions(suggestions)

        db.session.add(bot_msg)

        # Update chat's updated_at timestamp
        chat.updated_at = datetime.utcnow()

        db.session.commit()

        return {
            "success": True,
            "message_id": bot_msg.id,
            "content": bot_msg.content,
            "suggestions": suggestions
        }

    except Exception as e:
        db.session.rollback()
        import traceback
        print(f"Error in process_message: {str(e)}")
        print(traceback.format_exc())
        return {"success": False, "message": f"Ошибка обработки сообщения: {str(e)}"}


def update_chat_title(chat_id, new_title, user_id=None):
    """
    Update a chat's title

    Args:
        chat_id (int): Chat ID
        new_title (str): New title for the chat
        user_id (int, optional): User ID for permission check

    Returns:
        dict: Status result
    """
    chat = Chat.query.get(chat_id)

    if not chat:
        return {"success": False, "message": "Chat not found"}

    # If user_id provided, verify ownership
    if user_id and chat.user_id != user_id:
        return {"success": False, "message": "Permission denied"}

    chat.title = new_title
    db.session.commit()

    return {"success": True, "message": "Chat title updated successfully"}


def delete_chat(chat_id, user_id=None):
    """
    Delete a chat and all its messages

    Args:
        chat_id (int): Chat ID
        user_id (int, optional): User ID for permission check

    Returns:
        dict: Status result
    """
    chat = Chat.query.get(chat_id)

    if not chat:
        return {"success": False, "message": "Chat not found"}

    # If user_id provided, verify ownership
    if user_id and chat.user_id != user_id:
        return {"success": False, "message": "Permission denied"}

    # Delete all messages (cascade should handle this, but just to be safe)
    Message.query.filter_by(chat_id=chat_id).delete()

    # Delete chat
    db.session.delete(chat)
    db.session.commit()

    return {"success": True, "message": "Chat deleted successfully"}


def get_popular_questions(limit=10):
    """
    Get most popular user questions

    Args:
        limit (int): Maximum number of questions to return

    Returns:
        list: List of (question, count) tuples
    """
    user_messages = Message.query.filter_by(sender="user").all()
    question_counts = {}

    for msg in user_messages:
        # Simple normalization - lowercase and strip
        question = msg.content.lower().strip()

        # Skip very short questions
        if len(question.split()) <= 2:
            continue

        question_counts[question] = question_counts.get(question, 0) + 1

    # Sort by count (descending) and limit
    popular_questions = sorted(question_counts.items(), key=lambda x: x[1], reverse=True)[:limit]

    return popular_questions


def search_chat_messages(user_id, search_query, include_archived=False):
    """
    Search through a user's chat messages

    Args:
        user_id (int): User ID
        search_query (str): Search terms
        include_archived (bool): Whether to include archived chats

    Returns:
        list: List of Message objects matching search
    """
    # Get all chat IDs for the user
    chat_query = Chat.query.filter_by(user_id=user_id)
    if not include_archived:
        chat_query = chat_query.filter_by(is_archived=False)

    chat_ids = [chat.id for chat in chat_query.all()]

    if not chat_ids:
        return []

    # Search messages in those chats
    return Message.query.filter(
        Message.chat_id.in_(chat_ids),
        Message.content.ilike(f"%{search_query}%")
    ).order_by(Message.created_at.desc()).all()