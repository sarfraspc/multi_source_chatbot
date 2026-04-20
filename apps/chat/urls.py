from django.urls import path
from apps.chat.views import (
    ConversationListView,
    CreateConversationView,
    ChatAskView,
)

app_name = "chat"

urlpatterns = [
    path("conversations/", ConversationListView.as_view(), name="conversations"),
    path("create/", CreateConversationView.as_view(), name="create"),
    path("ask/", ChatAskView.as_view(), name="ask"),
]