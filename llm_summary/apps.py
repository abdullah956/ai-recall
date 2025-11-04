"""
LLM Summary app configuration
"""
from django.apps import AppConfig

class LlmSummaryConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'llm_summary'
    
    def ready(self):
        # Import models to register them
        from . import hierarchical_models