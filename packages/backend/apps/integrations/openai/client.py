from typing import Optional, List, Dict
import openai
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage

from config import settings
from .types import OpenAICompletionResponse # This might need to be updated or removed
from .exceptions import OpenAIClientException

# openai.api_key = settings.OPENAI_API_KEY # No longer needed directly for langchain

OPEN_AI_API_ERROR_MSG = "OpenAI service is currently unavailable. Please try again in a couple seconds."


class OpenAIClient:
    def __init__(self):
        self.default_model_name = getattr(settings, "OPENAI_CHAT_MODEL", "gpt-3.5-turbo")
        self.api_key = settings.OPENAI_API_KEY
        # Initialize a default client, but we might create a new one if model_name is specified in methods
        self.chat_client = ChatOpenAI(api_key=self.api_key, model=self.default_model_name)

    def _get_chat_client(self, model_name: Optional[str] = None) -> ChatOpenAI:
        if model_name and model_name != self.default_model_name:
            return ChatOpenAI(api_key=self.api_key, model=model_name)
        return self.chat_client

    def get_chat_completion(self, messages: List[Dict[str, str]], model_name: Optional[str] = None) -> str:
        chat = self._get_chat_client(model_name)
        
        langchain_messages: List[BaseMessage] = []
        for message_data in messages:
            role = message_data.get("role", "user")
            content = message_data.get("content", "")
            if role == "user":
                langchain_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                langchain_messages.append(AIMessage(content=content))
            elif role == "system":
                langchain_messages.append(SystemMessage(content=content))
            # else:
                # Potentially raise an error for unknown roles or handle default
                # For now, skipping unknown roles

        try:
            response = chat.invoke(langchain_messages)
            return response.content
        except Exception as error: # Broad Langchain/OpenAI API exception
            # TODO: Refine exception handling based on langchain's specific exceptions
            raise OpenAIClientException(OPEN_AI_API_ERROR_MSG) from error

    def get_saas_ideas(self, keywords: list[str]) -> str: # Return type changed to str
        prompt_content = f"Get me 3-5 {', '.join(keywords)} saas ideas"
        messages = [{"role": "user", "content": prompt_content}]
        
        # For SAAS ideas, we might not need a specific model, so default is fine.
        # Using the new get_chat_completion method
        try:
            # The response is now a direct string. 
            # If OpenAICompletionResponse was used for specific parsing of choices,
            # that logic needs to be adapted or the type needs to be more generic.
            # For now, returning the raw string content.
            response_content = self.get_chat_completion(messages)
            return response_content
        except OpenAIClientException as e: # Catching our own exception type
            raise e # Re-raise it
        except Exception as error: # Catch any other unexpected errors
            raise OpenAIClientException(OPEN_AI_API_ERROR_MSG) from error
