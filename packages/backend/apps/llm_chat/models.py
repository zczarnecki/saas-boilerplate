from django.db import models
from django.conf import settings
import uuid


class AgentScenario(models.Model):
    """
    Represents a defined LangGraph scenario.
    """
    name = models.CharField(max_length=255, unique=True, help_text="Unique name for the agent scenario.")
    description = models.TextField(blank=True, null=True, help_text="Optional description of the scenario.")
    graph_definition = models.JSONField(help_text="JSON definition of the LangGraph structure (nodes, edges).")
    
    # Assuming you have a custom User model defined in settings.AUTH_USER_MODEL
    # If not, and you want to use the default Django User, import:
    # from django.contrib.auth.models import User
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, # Or models.CASCADE if scenarios should be deleted with user
        null=True, # Allow scenarios created by system or anonymous
        blank=True,
        related_name="agent_scenarios",
        help_text="User who created this scenario."
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Agent Scenario"
        verbose_name_plural = "Agent Scenarios"
        ordering = ['-created_at']


class AgentState(models.Model):
    """
    Represents the persisted state of an agent graph execution for a specific session.
    Optional for now, but useful for long-running or stateful interactions.
    """
    scenario = models.ForeignKey(
        AgentScenario,
        on_delete=models.CASCADE,
        related_name="states",
        help_text="The scenario this state belongs to."
    )
    session_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, help_text="Unique ID for the chat session.")
    # Could also be models.CharField(max_length=100, unique=True) if UUID is not strictly needed.
    
    current_state = models.JSONField(help_text="Current state of the graph execution (e.g., values of state keys).")
    # This would store the LangGraph state dictionary.
    
    last_updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"State for {self.scenario.name} - Session {self.session_id}"

    class Meta:
        verbose_name = "Agent State"
        verbose_name_plural = "Agent States"
        ordering = ['-last_updated_at']
        # To quickly find the latest state for a given scenario and session
        indexes = [
            models.Index(fields=['scenario', 'session_id', '-last_updated_at']),
        ]
