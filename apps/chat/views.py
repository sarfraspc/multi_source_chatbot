import json
import logging

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.views import View
from django.views.generic import TemplateView

from apps.chat.models import Conversation
from apps.chat.services.conversation_service import create_conversation_for_user
from apps.chat.services.rag_service import process_user_query


logger = logging.getLogger(__name__)


class ConversationListView(LoginRequiredMixin, View):
    """
    Retrieve a list of all conversations belonging to the authenticated user.
    Method: GET
    """

    def get(self, request, *args, **kwargs):
        conversations = (
            Conversation.objects.filter(user=request.user)
            .order_by('-updated_at')
        )

        data = [
            {
                "id": conv.id,
                "title": conv.title,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            }
            for conv in conversations
        ]

        return JsonResponse({"conversations": data}, status=200)


class CreateConversationView(LoginRequiredMixin, View):
    """
    Create a new conversation for the authenticated user.
    Accepts both JSON and standard Form POST payloads.
    Method: POST
    """

    def post(self, request, *args, **kwargs):
        try:
            if "application/json" in request.content_type:
                data = json.loads(request.body)
                title = (data.get('title') or "").strip()[:200]
                source_ids = data.get('source_ids', [])
            else:
                data = request.POST
                title = (data.get('title') or "").strip()[:200]
                source_ids = (
                    data.getlist('source_ids') or 
                    data.getlist('source_ids[]', [])
                )

            conversation = create_conversation_for_user(
                user=request.user,
                title=title,
                source_ids=source_ids
            )

            return JsonResponse({
                "id": conversation.id,
                "title": conversation.title
            }, status=201)

        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        except ValueError as ve:
            logger.warning(
                "Validation or access error in CreateConversationView: %s", 
                str(ve)
            )
            return JsonResponse({"error": str(ve)}, status=403)

        except Exception as e:
            logger.error(
                "Unexpected error in CreateConversationView: %s", 
                str(e), 
                exc_info=True
            )
            return JsonResponse(
                {
                    "error": "An internal server error occurred while "
                             "creating the conversation."
                },
                status=500
            )


class ChatAskView(LoginRequiredMixin, View):
    """
    Handle user question submissions to the RAG pipeline.
    Accepts both JSON and standard Form POST payloads.
    Method: POST
    """

    def post(self, request, *args, **kwargs):
        try:
            if "application/json" in request.content_type:
                data = json.loads(request.body)
            else:
                data = request.POST

            conversation_id_raw = data.get('conversation_id')
            question = data.get('question')

            if not conversation_id_raw or not question:
                return JsonResponse(
                    {
                        "error": "Missing required fields: 'conversation_id' "
                                 "and 'question'."
                    },
                    status=400
                )

            try:
                conversation_id = int(conversation_id_raw)
            except (TypeError, ValueError):
                return JsonResponse(
                    {"error": "Invalid conversation_id. Must be an integer."},
                    status=400
                )

            try:
                conversation = Conversation.objects.get(
                    id=conversation_id, 
                    user=request.user
                )
            except Conversation.DoesNotExist:
                return JsonResponse(
                    {"error": "Conversation not found or access denied."},
                    status=404
                )

            result = process_user_query(
                user=request.user, 
                conversation=conversation, 
                question=question
            )

            return JsonResponse(result, status=200)

        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        except ValueError as ve:
            logger.warning("Validation or access error in ChatAskView: %s", str(ve))
            return JsonResponse({"error": str(ve)}, status=403)

        except Exception as e:
            logger.error(
                "Unexpected error in ChatAskView: %s", 
                str(e), 
                exc_info=True
            )
            return JsonResponse(
                {
                    "error": "An internal server error occurred while "
                             "processing your request."
                },
                status=500
            )


class ConversationHistoryView(LoginRequiredMixin, View):
    def get(self, request, conversation_id):
        try:
            conversation = Conversation.objects.prefetch_related("messages").get(
                id=conversation_id,
                user=request.user
            )
        except Conversation.DoesNotExist:
            return JsonResponse(
                {"error": "Conversation not found or access denied."},
                status=404
            )

        messages = [
            {
                "role": msg.role,
                "content": msg.content,
                "citations": msg.citations_json,
            }
            for msg in conversation.messages.all()
        ]

        return JsonResponse({"messages": messages})


class ChatUIView(LoginRequiredMixin, TemplateView):
    """
    Render the minimal single-page frontend.
    Method: GET
    """
    template_name = "chat/ui.html"