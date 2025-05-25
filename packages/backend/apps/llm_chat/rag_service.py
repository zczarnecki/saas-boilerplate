from typing import List, Optional

from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chains import create_retrieval_chain
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.documents import Document

from config import settings


class RAGService:
    def __init__(self, openai_api_key: Optional[str] = None):
        self.api_key = openai_api_key or settings.OPENAI_API_KEY
        if not self.api_key:
            raise ValueError("OpenAI API key is required for RAGService.")

        self.embeddings_model = OpenAIEmbeddings(api_key=self.api_key)
        # Default chat model, can be overridden in methods
        self.default_chat_model_name = getattr(settings, "OPENAI_CHAT_MODEL", "gpt-3.5-turbo")

    def _get_chat_model(self, model_name: Optional[str] = None) -> ChatOpenAI:
        """Helper to get a ChatOpenAI instance."""
        selected_model_name = model_name or self.default_chat_model_name
        return ChatOpenAI(api_key=self.api_key, model=selected_model_name)

    def query_with_context(self, query: str, documents: List[str], model_name: Optional[str] = None) -> str:
        """
        Answers a query using a list of documents as context using a RAG chain.
        """
        if not documents:
            # Fallback or error if no documents are provided?
            # For now, let's try to proceed, but FAISS might complain.
            # Or, handle this by returning a specific message or raising an error.
            # Raising an error might be cleaner.
            raise ValueError("At least one document is required for context.")

        try:
            # Convert string documents to Langchain Document objects
            langchain_documents = [Document(page_content=doc) for doc in documents]

            # Create FAISS vector store from documents
            vector_store = FAISS.from_documents(langchain_documents, self.embeddings_model)
            retriever = vector_store.as_retriever()

            # Get the chat model
            chat_model = self._get_chat_model(model_name)

            # Define the prompt template
            # Using a generic prompt, can be customized.
            prompt_template = ChatPromptTemplate.from_messages(
                [
                    ("system", "Answer the user's questions based on the below context:\n\n{context}"),
                    ("user", "{input}"),
                ]
            )

            # Create the document chain
            document_chain = create_stuff_documents_chain(chat_model, prompt_template)

            # Create the retrieval chain
            retrieval_chain = create_retrieval_chain(retriever, document_chain)

            # Invoke the chain with the query
            response = retrieval_chain.invoke({"input": query})
            
            return response.get("answer", "No answer could be generated.")

        except Exception as e:
            # Log the exception e
            # For now, re-raising a generic error, but can be more specific
            # Consider creating custom exceptions for RAGService
            raise RuntimeError(f"Error during RAG processing: {e}") from e

# Example Usage (for testing purposes, normally this would be in a test file or called by other services/views)
if __name__ == '__main__':
    # This assumes OPENAI_API_KEY is set in your environment or Django settings
    # and accessible via config.settings.OPENAI_API_KEY
    # For local testing, you might need to load .env or set it manually:
    # from dotenv import load_dotenv
    # load_dotenv()
    # import os
    # settings.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") # Or directly pass if settings not fully configured
    
    if not settings.OPENAI_API_KEY:
        print("Error: OPENAI_API_KEY not found in settings. Please ensure it's set.")
    else:
        rag_service = RAGService()
        sample_query = "What is the capital of France?"
        sample_docs = [
            "France is a country in Western Europe.",
            "Its capital is Paris, known for the Eiffel Tower.",
            "Berlin is the capital of Germany."
        ]
        
        another_query = "Tell me about Langchain."
        langchain_docs = [
            "Langchain is a framework for developing applications powered by language models.",
            "It provides tools for managing prompts, chains, memory, and indexes.",
            "FAISS is a library for efficient similarity search and clustering of dense vectors."
        ]

        try:
            print(f"Query: {sample_query}")
            answer = rag_service.query_with_context(sample_query, sample_docs)
            print(f"Answer: {answer}\n")

            print(f"Query: {another_query}")
            answer_lc = rag_service.query_with_context(another_query, langchain_docs)
            print(f"Answer: {answer_lc}\n")
            
            print(f"Query with specific model: {another_query}")
            # Ensure you have access and credits for gpt-4 if you test this
            # answer_lc_gpt4 = rag_service.query_with_context(another_query, langchain_docs, model_name="gpt-4")
            # print(f"Answer (GPT-4): {answer_lc_gpt4}\n")

        except ValueError as ve:
            print(f"Configuration Error: {ve}")
        except RuntimeError as re:
            print(f"Runtime Error: {re}")
        except Exception as ex:
            print(f"An unexpected error occurred: {ex}")
