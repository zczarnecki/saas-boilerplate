from django.apps import AppConfig


class LlmChatConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.llm_chat" # Changed from packages.backend.apps.llm_chat
