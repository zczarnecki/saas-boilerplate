import graphene
from graphene_django import DjangoObjectType
from graphql import GraphQLError # For error handling

from .models import AgentScenario, AgentState
from .agent_service import AgentService
from .rag_service import RAGService

# Initialize services - consider dependency injection for larger apps
agent_service = AgentService()
rag_service = RAGService()


# --- Graphene Types for Models ---
class AgentScenarioNode(DjangoObjectType):
    class Meta:
        model = AgentScenario
        fields = ("id", "name", "description", "creator", "created_at", "updated_at")
        # Excluded 'graph_definition' for now, can be added if needed safely.
        # Consider using interfaces if you have common fields across types (e.g., Node interface for Relay)

    # If you need to resolve 'creator' to a specific UserType, you'd define UserType
    # and potentially add a resolver here if the default DjangoObjectType behavior isn't enough.


class AgentStateNode(DjangoObjectType):
    class Meta:
        model = AgentState
        fields = ("id", "scenario", "session_id", "current_state", "last_updated_at")
        # 'current_state' is JSON, graphene_django handles it as GenericScalar or JSONString.


# --- GraphQL Queries ---
class Query(graphene.ObjectType):
    agent_scenario = graphene.Field(AgentScenarioNode, id=graphene.ID(required=True))
    all_agent_scenarios = graphene.List(AgentScenarioNode)
    
    agent_state = graphene.Field(AgentStateNode, session_id=graphene.String(required=True))
    # Add scenario_id if session_id is not globally unique, but unique per scenario
    # agent_state = graphene.Field(AgentStateNode, scenario_id=graphene.ID(required=True), session_id=graphene.String(required=True))


    def resolve_agent_scenario(self, info, id):
        try:
            # Convert GraphQL ID to Django model PK type if necessary (usually int)
            scenario_pk = int(id)
            return agent_service.get_agent_scenario(scenario_id=scenario_pk)
        except ValueError:
            raise GraphQLError(f"Invalid ID format for AgentScenario: {id}")
        except AgentScenario.DoesNotExist: # Or whatever exception get_agent_scenario throws
            raise GraphQLError(f"AgentScenario with ID {id} not found.")
        except Exception as e:
            # Log error e
            raise GraphQLError(f"Error retrieving AgentScenario: {str(e)}")


    def resolve_all_agent_scenarios(self, info):
        try:
            return agent_service.list_agent_scenarios()
        except Exception as e:
            # Log error e
            raise GraphQLError(f"Error retrieving AgentScenarios: {str(e)}")


    def resolve_agent_state(self, info, session_id: str):
        # This resolver assumes AgentState has a unique session_id across all scenarios,
        # or that you have a way to fetch it uniquely.
        # If session_id is only unique *within* a scenario, you'll need scenario_id too.
        try:
            # The AgentState model has 'scenario' as a ForeignKey.
            # If session_id is globally unique (as per current AgentState.session_id unique=True),
            # then a direct lookup is fine.
            return AgentState.objects.get(session_id=session_id)
        except AgentState.DoesNotExist:
            raise GraphQLError(f"AgentState with session_id {session_id} not found.")
        except Exception as e:
            # Log error e
            raise GraphQLError(f"Error retrieving AgentState: {str(e)}")


# --- GraphQL Mutations ---

# Mutation for Creating AgentScenario
class CreateAgentScenario(graphene.Mutation):
    class Arguments:
        name = graphene.String(required=True)
        description = graphene.String()
        graph_definition = graphene.JSONString(required=True) # Handles JSON input

    agent_scenario = graphene.Field(AgentScenarioNode)
    success = graphene.Boolean()
    errors = graphene.List(graphene.String)

    def mutate(self, info, name, graph_definition, description=None):
        try:
            # Assuming creator is handled by the service or not set via GraphQL directly for now
            # If creator needs to be set from info.context.user:
            # user = info.context.user
            # if not user.is_authenticated:
            #     return CreateAgentScenario(success=False, errors=["User not authenticated"])
            # scenario = agent_service.create_agent_scenario(
            #     name=name, 
            #     graph_definition=graph_definition, # agent_service expects dict
            #     description=description,
            #     creator=user
            # )
            # For now, let's assume creator is optional or handled by a default in the service
            
            # graphene.JSONString provides a string, but service might expect dict.
            # Ensure AgentService's create_agent_scenario handles JSON string or parse it here.
            # Based on agent_service.py, graph_definition is expected as a dict.
            import json
            if isinstance(graph_definition, str):
                try:
                    graph_definition_dict = json.loads(graph_definition)
                except json.JSONDecodeError:
                    return CreateAgentScenario(success=False, errors=["Invalid JSON in graph_definition."])
            else: # Already a dict (Graphene might parse it depending on version/setup)
                graph_definition_dict = graph_definition

            # TODO: Get current user for 'creator' field if required by your logic
            # For now, passing None for creator, assuming service handles it or it's nullable.
            # user = info.context.user if info.context.user.is_authenticated else None
            scenario = agent_service.create_agent_scenario(
                name=name,
                graph_definition=graph_definition_dict,
                description=description,
                creator=None # Replace with actual user from info.context if auth is set up
            )
            return CreateAgentScenario(agent_scenario=scenario, success=True)
        except Exception as e: # Catch specific validation errors from service if possible
            # Log error e
            return CreateAgentScenario(success=False, errors=[str(e)])


# Mutation for Executing AgentScenario
class ExecuteAgentScenario(graphene.Mutation):
    class Arguments:
        scenario_id = graphene.ID(required=True)
        initial_input = graphene.JSONString(required=True) # Expects a JSON string for input state
        session_id = graphene.String() # Optional session_id for stateful execution

    output = graphene.JSONString() # The final state or result from the agent
    session_id = graphene.String() # Return session_id if it was used/generated
    agent_state = graphene.Field(AgentStateNode) # Return the final agent state if applicable

    success = graphene.Boolean()
    errors = graphene.List(graphene.String)

    def mutate(self, info, scenario_id, initial_input, session_id=None):
        try:
            import json
            # Convert scenario_id to int
            try:
                s_id = int(scenario_id)
            except ValueError:
                 return ExecuteAgentScenario(success=False, errors=["Invalid scenario_id format."])

            # Parse initial_input from JSON string to dict
            try:
                input_dict = json.loads(initial_input)
                if not isinstance(input_dict, dict):
                    raise ValueError("Initial input must be a JSON object.")
            except (json.JSONDecodeError, ValueError) as e:
                return ExecuteAgentScenario(success=False, errors=[f"Invalid JSON for initial_input: {e}"])

            execution_result = agent_service.execute_agent_scenario(
                scenario_id=s_id,
                initial_input=input_dict,
                session_id=session_id
            )
            
            # If session_id was used and state is persisted, fetch and return AgentState
            current_agent_state = None
            if session_id:
                try:
                    # This assumes execute_agent_scenario doesn't return the state object directly,
                    # or if it does, you might use that.
                    # If AgentState model is updated by execute_agent_scenario (e.g., via checkpoint), query it.
                    # For now, let's assume execute_agent_scenario returns the state dict, not the model instance.
                    # We might need a get_or_create_agent_state in service.
                    # For simplicity, if a session_id is active, we try to fetch its state.
                    current_agent_state = AgentState.objects.filter(session_id=session_id, scenario_id=s_id).order_by('-last_updated_at').first()
                except Exception as e:
                    # Log this error, but don't fail the whole mutation if state retrieval fails
                    print(f"Warning: Could not retrieve agent state for session {session_id}: {e}")


            return ExecuteAgentScenario(
                output=json.dumps(execution_result), # Ensure output is JSON string
                session_id=session_id,
                agent_state=current_agent_state,
                success=True
            )
        except Exception as e:
            # Log error e
            return ExecuteAgentScenario(success=False, errors=[str(e)])


# Mutation for Direct RAG Interaction
class SendMessageToRAG(graphene.Mutation):
    class Arguments:
        query = graphene.String(required=True)
        documents = graphene.List(graphene.String, required=True)
        model_name = graphene.String()

    answer = graphene.String()
    success = graphene.Boolean()
    errors = graphene.List(graphene.String)

    def mutate(self, info, query, documents, model_name=None):
        try:
            # RAGService is already instantiated as rag_service
            result_answer = rag_service.query_with_context(
                query=query,
                documents=documents,
                model_name=model_name
            )
            return SendMessageToRAG(answer=result_answer, success=True)
        except Exception as e:
            # Log error e
            return SendMessageToRAG(success=False, errors=[str(e)])


# --- Root Mutation ---
class Mutation(graphene.ObjectType):
    create_agent_scenario = CreateAgentScenario.Field()
    execute_agent_scenario = ExecuteAgentScenario.Field()
    send_message_to_rag = SendMessageToRAG.Field()


# --- Schema Definition ---
# This schema can be imported into the main project schema.
schema = graphene.Schema(query=Query, mutation=Mutation)

# Example of how this might be integrated into a project-level schema.py:
#
# In project/schema.py:
# import graphene
# import apps.llm_chat.schema as llm_chat_schema
#
# class Query(llm_chat_schema.Query, other_app_schema.Query, graphene.ObjectType):
#     pass
#
# class Mutation(llm_chat_schema.Mutation, other_app_schema.Mutation, graphene.ObjectType):
#     pass
#
# schema = graphene.Schema(query=Query, mutation=Mutation)
#
# This assumes that Query and Mutation classes from different apps can be mixed like this.
# A common pattern is to namespace them:
#
# class Query(graphene.ObjectType):
#     llm_chat = graphene.Field(llm_chat_schema.Query)
#     other_app = graphene.Field(other_app_schema.Query)
#
#     def resolve_llm_chat(self, info):
#         return llm_chat_schema.Query()
#     ...
# Similar for Mutation. The exact integration method depends on the project's setup.
# The subtask only asks to develop the schema.py for llm_chat.
# The `schema = graphene.Schema(query=Query, mutation=Mutation)` line here is mostly
# for self-contained validation/testing of this app's schema. The project's root schema
# will be responsible for the final composition.The Graphene types, queries, and mutations for the `llm_chat` app have been defined in `packages/backend/apps/llm_chat/schema.py`. This includes:
-   `AgentScenarioNode` and `AgentStateNode` for model representation.
-   Queries: `agent_scenario`, `all_agent_scenarios`, `agent_state`.
-   Mutations: `CreateAgentScenario`, `ExecuteAgentScenario`, `SendMessageToRAG`.
-   Basic error handling using `GraphQLError` and success/errors fields in mutations.
-   Parsing for JSON string arguments where necessary.

The next step is to integrate this app-specific schema into the main project schema located at `packages/backend/config/schema.py`.

First, I'll read the content of the main schema file to understand its current structure.
