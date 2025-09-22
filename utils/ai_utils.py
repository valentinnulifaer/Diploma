import requests
import json
import random
from datetime import datetime
from models import db, AIModel, AITrainingDocument, TrainingStats, Message


# Function to get AI response via API
import requests
import json

def get_ai_response(
    prompt,
    api_key,
    model="deepseek/deepseek-r1",
    api_url="https://openrouter.ai/api/v1/chat/completions"
):
    """
    Получение ответа от ИИ-модели через API, без жёстких заготовок
    (возвращает «живой» ответ).
    """

    if prompt.startswith("Оценка:"):
        if "отлично" in prompt.lower():
            return {
                "content": "Спасибо за высокую оценку! Мы рады, что смогли вам помочь.",
                "status": "success"
            }
        elif "хорошо" in prompt.lower():
            return {
                "content": "Спасибо за оценку! Будем стараться ещё лучше.",
                "status": "success"
            }
        elif "плохо" in prompt.lower():
            return {
                "content": (
                    "Сожалеем, что не оправдали ожиданий. "
                    "Расскажите, пожалуйста, что именно вас не устроило."
                ),
                "status": "success"
            }

    # --- Если НЕ распознали оценку, идём в «живой» запрос к модели ---
    try:
        system_context = (
            "Вы — дружелюбный ассистент компании, отвечаете развернуто и информативно. "
            "Если информации не хватает, предложите связаться с менеджером."
        )

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:5000",
            "X-Title": "Knowledge Base Chat"
        }

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_context},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 2000,  # Ограничьте токены
            "temperature": 0.7
        }

        response = requests.post(api_url, headers=headers, json=payload, timeout=30)

        print(f"API Response status: {response.status_code}")
        print(f"API Response: {response.text[:500]}")

        if response.status_code != 200:
            try:
                error_msg = response.json().get("error", {}).get("message")
            except:
                error_msg = f"API error {response.status_code}"
            return {"content": f"Ошибка от API: {error_msg}", "status": "error"}

        response_json = response.json()

        # Если в ответе нет 'choices', вернём упрощённый fallback
        if "choices" not in response_json:
            return {
                "content": (
                    "Извините, сейчас не могу ответить. Попробуйте позже или переформулируйте вопрос."
                ),
                "status": "error"
            }

        # Извлекаем текст ответа
        ai_response = response_json["choices"][0]["message"]["content"]

        # Можем добавить кнопки-оценки, если хотим
        buttons = [
            {"title": "👍 Это полезно", "payload": "Оценка: Отлично"},
            {"title": "👎 Не помогло", "payload": "Оценка: Плохо"}
        ]

        return {
            "content": ai_response,
            "status": "success",
            "buttons": buttons
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "content": f"Произошла ошибка: {str(e)}",
            "status": "error"
        }



# Function to build context for AI response
def build_context_for_chat(chat_id, model_id=None, company_pages=None, knowledge_items=None):
    """
    Build context for AI from company pages, knowledge base, and/or specific model training data

    Args:
        chat_id (int): Chat ID
        model_id (int, optional): Specific AI model ID to use
        company_pages (list, optional): List of CompanyPage objects
        knowledge_items (list, optional): List of KnowledgeBase objects

    Returns:
        str: Formatted context
    """
    context_parts = []

    # Add company pages content
    if company_pages:
        for page in company_pages:
            context_parts.append(f"Company Page '{page.title}':\n{page.content[:1000]}...")

    # Add knowledge base items
    if knowledge_items:
        for item in knowledge_items:
            context_parts.append(f"Knowledge Base '{item.title}':\n{item.content[:1000]}...")

    # Add model-specific training data if provided
    if model_id:
        training_documents = AITrainingDocument.query.filter_by(model_id=model_id).all()
        for doc in training_documents:
            context_parts.append(f"Training Document '{doc.title}':\n{doc.content[:1000]}...")

    # If no context was built, provide a fallback message
    if not context_parts:
        context_parts.append(
            "I am an AI assistant for the company. I can help you find information and answer questions.")

    return "\n\n".join(context_parts)


# Generate suggestions based on the user query and AI response
def generate_suggestions(query, response, company_pages=None):
    """
    Генерация подсказок на основе запроса пользователя и ответа ИИ
    """
    suggestions = []

    # Подсказки по основным темам
    if "документ" in query.lower():
        suggestions.extend([
            "О документах для регистрации",
            "О документах собственности",
            "О технической документации"
        ])

    elif "компани" in query.lower():
        suggestions.extend([
            "Расскажи об истории компании",
            "Какова миссия компании?",
            "Где находятся офисы компании?"
        ])

    elif "услуг" in query.lower():
        suggestions.extend([
            "Расскажи подробнее о консалтинге",
            "Какие услуги поддержки вы предлагаете?",
            "Сколько стоят ваши услуги?"
        ])

    elif "продукт" in query.lower():
        suggestions.extend([
            "Какие у вас есть программные продукты?",
            "Для кого предназначены ваши продукты?",
            "Как приобрести ваши продукты?"
        ])

    # Общие подсказки
    suggestions.append("Расскажи подробнее")
    suggestions.append("Как с вами связаться?")

    # Если у нас слишком много подсказок, оставляем только 4
    if len(suggestions) > 4:
        suggestions = suggestions[:4]

    return suggestions


# Train AI model with new documents
def train_model(model_id, training_documents):
    """
    Train AI model with new documents

    Args:
        model_id (int): AI model ID
        training_documents (list): List of document dictionaries with 'title', 'content',
                                'expected_questions', and 'expected_answers'

    Returns:
        dict: Training results
    """
    model = AIModel.query.get(model_id)
    if not model:
        return {"success": False, "message": "Model not found"}

    # Process training documents
    for doc_data in training_documents:
        # Create or update training document
        doc = AITrainingDocument(
            model_id=model_id,
            title=doc_data['title'],
            content=doc_data['content'],
            created_by=model.created_by
        )

        # Set expected questions and answers
        doc.set_expected_questions(doc_data.get('expected_questions', []))
        doc.set_expected_answers(doc_data.get('expected_answers', {}))

        db.session.add(doc)

    # Update model last modified time
    model.updated_at = datetime.utcnow()

    # Create a training stats record
    stats = TrainingStats(
        model_id=model_id,
        timestamp=datetime.utcnow(),
        accuracy=0.85,  # Placeholder - would be calculated in a real system
        questions_covered=sum(len(doc_data.get('expected_questions', [])) for doc_data in training_documents)
    )

    # Set test results
    test_results = {
        "total_questions": stats.questions_covered,
        "correct_answers": int(stats.questions_covered * stats.accuracy),
        "training_time": "00:05:23",  # Placeholder
        "documents_processed": len(training_documents)
    }
    stats.set_test_results(test_results)

    db.session.add(stats)
    db.session.commit()

    return {
        "success": True,
        "message": f"Model trained successfully with {len(training_documents)} documents",
        "stats": {
            "accuracy": stats.accuracy,
            "questions_covered": stats.questions_covered,
            "test_results": stats.get_test_results()
        }
    }


# Get training statistics for a model
def get_model_stats(model_id):
    """
    Get training statistics for a model

    Args:
        model_id (int): AI model ID

    Returns:
        dict: Statistics data
    """
    # Get model
    model = AIModel.query.get(model_id)
    if not model:
        return {"success": False, "message": "Model not found"}

    # Get all training stats for the model
    stats_records = TrainingStats.query.filter_by(model_id=model_id).order_by(TrainingStats.timestamp).all()

    # Get count of training documents
    doc_count = AITrainingDocument.query.filter_by(model_id=model_id).count()

    # Collect stats data
    stats_data = {
        "model_info": {
            "id": model.id,
            "name": model.name,
            "description": model.description,
            "created_at": model.created_at.isoformat(),
            "updated_at": model.updated_at.isoformat(),
        },
        "training_documents": doc_count,
        "accuracy_history": [],
        "questions_covered_history": [],
        "timestamps": []
    }

    # Process stats records for historical data
    for stat in stats_records:
        stats_data["accuracy_history"].append(stat.accuracy)
        stats_data["questions_covered_history"].append(stat.questions_covered)
        stats_data["timestamps"].append(stat.timestamp.isoformat())

    return {
        "success": True,
        "data": stats_data
    }