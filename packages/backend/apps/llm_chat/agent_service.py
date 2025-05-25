from typing import List, Optional, Dict, Any, Type
import json
from django.db.models import QuerySet
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, ValidationError

from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver # Example, can be replaced with Django-based saver

from .models import AgentScenario, AgentState # Assuming AgentState might be used later
from .rag_service import RAGService
from packages.backend.apps.integrations.openai.client import OpenAIClient

User = get_user_model()

# --- Define State for the Graph ---
class BaseAgentGraphState(Dict[str, Any]):
    input_query: str
    documents: Optional[List[str]] = None
    llm_response: Optional[str] = None
    # Add other relevant state fields here
    messages: Optional[List[BaseMessage]] = None # For chat history if needed


# --- Node Functions ---
# These functions will be mapped to node names in the graph_definition.
# They should operate on the state object.

# Initialize services that nodes might use
# These should ideally be injected or managed in a cleaner way for larger apps
rag_service_instance = RAGService()
openai_client_instance = OpenAIClient()


def retrieve_documents_node(state: BaseAgentGraphState) -> BaseAgentGraphState:
    print("---NODE: Retrieving documents---")
    query = state.get("input_query")
    if not query:
        # If no query, maybe it's an error or an initial state setting step.
        # For now, let's assume query is essential for document retrieval.
        # We could also allow a passthrough if query is missing and graph handles it.
        print("Warning: input_query is missing in state for retrieve_documents_node.")
        return {**state, "documents": [], "error": "Input query is missing for document retrieval."}


    # Example: If documents are passed directly in the input, use them.
    # Otherwise, use RAG service. This logic can be part of the graph design.
    current_documents = state.get("documents") # Documents might be pre-loaded into state

    if not current_documents:
        # If no documents are directly provided in the state,
        # we might try to fetch them using the query with RAG from a broader corpus.
        # This part depends on how RAGService is designed.
        # Let's assume RAGService.query_with_context needs some initial docs to work with,
        # or it's meant to answer based on a general knowledge base if docs are empty.
        # For this node, let's assume it's about retrieving *new* context.
        # If RAGService can find docs from a general source:
        # docs_from_rag = rag_service_instance.find_relevant_docs(query) # Fictional method
        # For now, we use query_with_context which implies some docs are given.
        # This node might be better named "answer_query_with_initial_docs" if used this way.
        # Let's simulate it by providing some dummy docs if none are in state.
        # This is a placeholder for actual document retrieval logic.
        print("Warning: No initial documents in state for retrieve_documents_node. Using placeholder context generation.")
        try:
            # This usage of query_with_context is more like generating an initial answer
            # that then becomes the "document" or context.
            context_from_rag = rag_service_instance.query_with_context(
                query, 
                ["Placeholder document: LangGraph allows building stateful LLM applications."]
            )
            return {**state, "documents": [context_from_rag]}
        except Exception as e:
            print(f"Error in retrieve_documents_node (placeholder context gen): {e}")
            return {**state, "error": str(e), "documents": []}
    else:
        # If documents are already in the state, this node might refine them,
        # or it's assumed they are the context.
        # For this example, let's assume RAG is used to get an answer from these docs.
        # This means the "documents" here are the context for the LLM.
        print(f"Using provided documents for RAG: {len(current_documents)} docs.")
        try:
            # The output of RAG is an answer. We'll treat this as the "refined context"
            refined_context = rag_service_instance.query_with_context(query, current_documents)
            return {**state, "documents": [refined_context]} # Storing the generated context as a single "document"
        except Exception as e:
            print(f"Error in retrieve_documents_node (using provided docs): {e}")
            return {**state, "error": str(e)}


def generate_llm_response_node(state: BaseAgentGraphState) -> BaseAgentGraphState:
    print("---NODE: Generating LLM response---")
    query = state.get("input_query")
    context_docs = state.get("documents") # These are now refined contexts from retrieve_documents_node

    if not query:
        print("Warning: input_query is missing in state for generate_llm_response_node.")
        return {**state, "llm_response": "Input query is missing.", "error": "Input query is missing."}

    prompt_messages = []
    if context_docs:
        # Assuming context_docs is a list of strings (refined contexts)
        context_str = "\n".join(context_docs)
        prompt_messages.append({"role": "system", "content": f"Based on the following information, answer the user's query:\n\n{context_str}"})
    else:
        prompt_messages.append({"role": "system", "content": "You are a helpful assistant."})
        
    prompt_messages.append({"role": "user", "content": query})
    
    try:
        response_content = openai_client_instance.get_chat_completion(messages=prompt_messages)
        # Update messages history if it exists in state
        updated_messages = state.get("messages", [])
        updated_messages.append(HumanMessage(content=query))
        updated_messages.append(BaseMessage(type="ai", content=response_content)) # Or AIMessage if available and preferred
        return {**state, "llm_response": response_content, "messages": updated_messages}
    except Exception as e:
        print(f"Error in generate_llm_response_node: {e}")
        return {**state, "error": str(e), "llm_response": "Sorry, I couldn't generate a response."}


def human_feedback_node(state: BaseAgentGraphState) -> BaseAgentGraphState:
    print("---NODE: Human feedback (placeholder)---")
    # In a real system, this node would pause graph execution and await external input.
    # LangGraph handles this with `Interrupt` and `UpdateState`.
    # For this example, it's a passthrough, perhaps logging the need for feedback.
    print(f"State for human review: LLM Response: '{state.get('llm_response')}', Query: '{state.get('input_query')}'")
    # Simulate that feedback was processed (e.g., by an external system)
    return {**state, "human_feedback_processed_flag": True}


# --- AgentService ---
class AgentService:
    def __init__(self, state_class: Type[BaseAgentGraphState] = BaseAgentGraphState):
        self.node_mapping = {
            "retrieve_documents": retrieve_documents_node,
            "generate_llm_response": generate_llm_response_node,
            "human_feedback": human_feedback_node,
            # Add other pre-defined node functions here
        }
        self.state_class = state_class


    def _validate_graph_definition(self, graph_definition: dict):
        if not isinstance(graph_definition, dict):
            raise ValidationError("Graph definition must be a dictionary.")
        if "nodes" not in graph_definition or not isinstance(graph_definition["nodes"], list):
            raise ValidationError("Graph definition must contain a list of 'nodes'.")
        if "edges" not in graph_definition or not isinstance(graph_definition["edges"], list):
            raise ValidationError("Graph definition must contain a list of 'edges'.")
        
        # Validate node definitions and actions
        defined_node_ids = []
        for node_spec in graph_definition["nodes"]:
            if isinstance(node_spec, str): # Simple node ID string
                node_id = node_spec
                node_action = node_spec 
            elif isinstance(node_spec, dict) and "id" in node_spec: # Node spec as dict
                node_id = node_spec["id"]
                node_action = node_spec.get("action", node_id) # 'action' maps to function in node_mapping
            else:
                raise ValidationError("Each node must be a string (ID) or a dict with an 'id' key.")
            
            if node_action not in self.node_mapping:
                raise ValidationError(f"Node action '{node_action}' for node '{node_id}' is not defined in AgentService's node_mapping.")
            defined_node_ids.append(node_id)

        # Validate edges
        for edge in graph_definition["edges"]:
            if not isinstance(edge, dict) or "source" not in edge or "target" not in edge:
                raise ValidationError("Each edge must be a dictionary with 'source' and 'target'.")
            
            # START and END are special keywords in LangGraph
            if edge["source"] != START and edge["source"] not in defined_node_ids:
                 raise ValidationError(f"Edge source '{edge['source']}' not found in defined nodes.")
            if edge["target"] != END and edge["target"] not in defined_node_ids:
                 raise ValidationError(f"Edge target '{edge['target']}' not found in defined nodes.")

            # Basic check for conditional edges - target should be a dict if condition_key is present
            if "condition_key" in edge and not isinstance(edge["target"], dict):
                raise ValidationError(f"Target for conditional edge from '{edge['source']}' must be a dictionary of target nodes.")


    def create_agent_scenario(
        self, name: str, graph_definition: dict, description: Optional[str] = None, creator: Optional[User] = None # Changed creator_id to creator
    ) -> AgentScenario:
        self._validate_graph_definition(graph_definition)
        
        scenario = AgentScenario(
            name=name,
            graph_definition=graph_definition,
            description=description,
            creator=creator, # Use the User object directly
        )
        scenario.full_clean() # Django model validation
        scenario.save()
        return scenario

    def get_agent_scenario(self, scenario_id: int) -> AgentScenario: # scenario_id is typically int (PK)
        try:
            return AgentScenario.objects.get(pk=scenario_id)
        except ObjectDoesNotExist:
            # Consider logging this error
            raise ObjectDoesNotExist(f"AgentScenario with id {scenario_id} not found.")

    def list_agent_scenarios(self) -> QuerySet[AgentScenario]:
        return AgentScenario.objects.all().order_by('-created_at')

    def _compile_graph_from_definition(self, graph_definition: dict, checkpoint_saver: Optional[BaseCheckpointSaver] = None):
        workflow = StateGraph(self.state_class)

        # Add nodes
        for node_spec in graph_definition["nodes"]:
            node_id = node_spec if isinstance(node_spec, str) else node_spec["id"]
            action_name = node_spec if isinstance(node_spec, str) else node_spec.get("action", node_id)
            
            node_function = self.node_mapping.get(action_name)
            if not node_function: # Should have been caught by validation, but good to double check
                raise ValueError(f"Node action '{action_name}' for node '{node_id}' not found in pre-defined node functions.")
            workflow.add_node(node_id, node_function)

        # Add edges
        for edge in graph_definition["edges"]:
            source_node = edge["source"]
            target_node = edge["target"]
            conditional_key = edge.get("condition_key") # Key in state that determines the branch for conditional edges

            if conditional_key:
                # This implies target_node is a dictionary mapping condition values to actual target node IDs
                # The function associated with `conditional_key` (a node itself or a special condition evaluator)
                # would return a string that is a key in the `target_node` dict.
                # For StateGraph, the conditional edge source node's output (or a part of it) dictates the path.
                # The `conditional_key` should be a function that returns the branch name.
                # Let's assume for now `conditional_key` refers to a key in the state that holds the branch name.
                # This is a simplification. LangGraph's add_conditional_edges takes a function.
                # For this example, we'll assume condition_key is a string that maps to a function
                # or that the source node's output is the condition value.
                # This part requires careful implementation of the conditional logic.
                # A common pattern: source_node's return value is the name of the next branch.
                # The target_node is a map: {'branch_name1': 'target_node1', 'branch_name2': 'target_node2'}
                
                # The actual condition function is usually the source_node itself or a dedicated function
                # that returns a string matching one of the keys in the target_node map.
                # For StateGraph, `add_conditional_edges` takes the source node, a path mapping function, and the path map.
                # The path mapping function receives the state and returns the key for the path map.
                
                # Let's assume the `conditional_key` is a function name in `node_mapping` that acts as the condition.
                condition_func = self.node_mapping.get(conditional_key)
                if not condition_func:
                    raise ValueError(f"Conditional logic function '{conditional_key}' not found in node_mapping.")

                if not isinstance(target_node, dict):
                     raise ValueError(f"Target for conditional edge from '{source_node}' must be a dictionary mapping condition outcomes to target nodes.")

                workflow.add_conditional_edges(
                    source_node,
                    condition_func, # This function must return a key present in target_node
                    target_node 
                )
            else:
                workflow.add_edge(source_node, target_node)
        
        # Set entry point
        # LangGraph requires the entry point to be explicitly set.
        # It defaults to the node named START if you add an edge from START.
        # Otherwise, you must call set_entry_point.
        entry_point_defined = False
        for edge in graph_definition.get("edges", []):
            if edge.get("source") == START:
                # Entry point is implicitly defined by an edge from START
                entry_point_defined = True
                break
        
        if not entry_point_defined:
            # If no edge from START, set entry point to the first node in the definition,
            # or a specified one.
            explicit_entry_point = graph_definition.get("entry_point")
            if explicit_entry_point:
                workflow.set_entry_point(explicit_entry_point)
            elif graph_definition.get("nodes"):
                first_node_id = graph_definition["nodes"][0]
                first_node_id = first_node_id if isinstance(first_node_id, str) else first_node_id["id"]
                workflow.set_entry_point(first_node_id)
            else:
                raise ValueError("Graph has no nodes or entry point defined.")

        # Compilation
        return workflow.compile(checkpointer=checkpoint_saver)


    def execute_agent_scenario(
        self, scenario_id: int, initial_input: dict, session_id: Optional[str] = None # scenario_id type changed to int
    ) -> dict:
        scenario = self.get_agent_scenario(scenario_id)
        graph_definition = scenario.graph_definition

        checkpoint_saver = MemorySaver() if session_id else None
        
        compiled_graph = self._compile_graph_from_definition(graph_definition, checkpoint_saver)
        
        # Ensure initial_input is an instance of the state class
        # The keys in initial_input should match fields in BaseAgentGraphState
        try:
            state_input = self.state_class(**initial_input)
        except TypeError as e:
            raise ValidationError(f"Initial input dictionary does not match expected state fields: {e}")


        if session_id:
            config = {"configurable": {"thread_id": session_id}}
            # For streaming outputs:
            # final_output = {}
            # for event_chunk in compiled_graph.stream(state_input, config=config):
            #     # Process event_chunk, which could be output from multiple nodes
            #     # The final output might be the last event or aggregated from events
            #     final_output.update(event_chunk) # Simplistic update
            # return final_output
            # For invoke (simpler, gets final state):
            final_state = compiled_graph.invoke(state_input, config=config)

            # If AgentState model is to be used for persistence:
            # AgentState.objects.update_or_create(
            #     scenario=scenario, session_id=session_id, # Ensure session_id is unique for scenario if needed
            #     defaults={'current_state': final_state}
            # )
            return final_state
        else: # Stateless execution
            final_state = compiled_graph.invoke(state_input)
            return final_state

# Example Usage (conceptual, would be in a view, test, or management command)
# async def main():
#     service = AgentService()
#     # ... (define graph_def) ...
#     # user = await User.objects.aget(username="someuser") # Requires Django async setup
#     # scenario = service.create_agent_scenario("Test RAG", graph_def, creator=user)
#     # result = service.execute_agent_scenario(scenario.id, {"input_query": "Hello?"})
#     # print(result)
# 
# # If running in Django context:
# # from django.contrib.auth.models import User
# # from .models import AgentScenario
# # from .agent_service import AgentService
# #
# # def test_service():
# #     service = AgentService()
# #     graph_def = {
# #         "nodes": ["retrieve_documents", "generate_llm_response"],
# #         "edges": [
# #             {"source": START, "target": "retrieve_documents"},
# #             {"source": "retrieve_documents", "target": "generate_llm_response"},
# #             {"source": "generate_llm_response", "target": END}
# #         ]
# #     }
# #     # Create a dummy user or fetch one if users exist
# #     user, _ = User.objects.get_or_create(username="testuser_agent_service")
# #     try:
# #         scenario = service.create_agent_scenario("Simple RAG Agent", graph_def, "Test scenario", creator=user)
# #         print(f"Scenario created: {scenario.name} (ID: {scenario.id})")
# #         initial_data = {"input_query": "What is LangGraph?"}
# #         # Test stateless execution
# #         result_stateless = service.execute_agent_scenario(scenario.id, initial_data)
# #         print(f"Stateless execution result: {result_stateless}")
# #         # Test stateful execution
# #         session_id = "test_session_123"
# #         result_stateful_1 = service.execute_agent_scenario(scenario.id, initial_data, session_id=session_id)
# #         print(f"Stateful execution result (run 1): {result_stateful_1}")
# #         # To show statefulness, run again with potentially modified input or just to see if state is loaded
# #         # (MemorySaver will load based on thread_id)
# #         # For a second run in the same session, you might provide different input or expect continuation
# #         # This depends on how the graph is designed to handle ongoing conversations
# #         # For this simple graph, re-running with same input will yield same result but use the checkpoint.
# #         # A more complex graph might take `messages` from state and append to them.
# #         next_input = {"input_query": "Tell me more about its state management."}
# #         # If the graph uses 'messages' from state, then this would be a follow-up
# #         # For this example, the state is simple, so it's like starting a new sub-flow in the session
# #         result_stateful_2 = service.execute_agent_scenario(scenario.id, next_input, session_id=session_id)
# #         print(f"Stateful execution result (run 2): {result_stateful_2}")
# #
# #     except ValidationError as ve:
# #         print(f"Validation Error: {ve}")
# #     except ObjectDoesNotExist as dne:
# #         print(f"Error: {dne}")
# #     except Exception as e:
# #         print(f"An unexpected error occurred: {e}")
# #
# # # To run this test_service() in Django shell:
# # # from packages.backend.apps.llm_chat.agent_service import test_service
# # # test_service()
# # # Ensure OPENAI_API_KEY is set in your environment/settings for RAGService and OpenAIClient to work.
# # # Ensure rag_service.py containing RAGService is in the same directory or correctly pathed.
# # # Ensure models.py containing AgentScenario is in the same directory.
# # # Ensure integrations.openai.client.OpenAIClient is correctly pathed and configured.
# # # Ensure you've run migrations for the llm_chat app.
# # # python packages/backend/manage.py makemigrations llm_chat
# # # python packages/backend/manage.py migrate
