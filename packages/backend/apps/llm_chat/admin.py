from django.contrib import admin
from .models import AgentScenario, AgentState

@admin.register(AgentScenario)
class AgentScenarioAdmin(admin.ModelAdmin):
    list_display = ('name', 'creator', 'created_at', 'updated_at')
    search_fields = ('name', 'description', 'creator__username') # Assuming username field on User model
    list_filter = ('creator', 'created_at')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        (None, {
            'fields': ('name', 'description', 'creator')
        }),
        ('Graph Definition', {
            'fields': ('graph_definition',),
            'classes': ('collapse',), # Make it collapsible as JSON can be large
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    # If you want to display graph_definition in a more readable way,
    # you might need a custom widget or a method to pretty-print JSON,
    # but for now, the default JSONField widget will be used.

@admin.register(AgentState)
class AgentStateAdmin(admin.ModelAdmin):
    list_display = ('scenario', 'session_id', 'last_updated_at')
    search_fields = ('scenario__name', 'session_id')
    list_filter = ('scenario', 'last_updated_at')
    readonly_fields = ('last_updated_at',)

    # Add more configurations as needed, for example, filtering by user if states are user-specific.

# If you don't need a custom admin class immediately, you can also do:
# admin.site.register(AgentScenario)
# admin.site.register(AgentState)
