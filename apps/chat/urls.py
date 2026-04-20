from django.urls import path
from apps.chat.views import (
    ConversationListView,
    CreateConversationView,
    ChatAskView,
    ChatUIView,
    ConversationHistoryView,
)

app_name = "chat"

urlpatterns = [
    path("conversations/", ConversationListView.as_view(), name="conversations"),
    path("create/", CreateConversationView.as_view(), name="create"),
    path("ask/", ChatAskView.as_view(), name="ask"),
    path("messages/<int:conversation_id>/", ConversationHistoryView.as_view(), name="messages"),
    path("ui/", ChatUIView.as_view(), name="ui"),
]