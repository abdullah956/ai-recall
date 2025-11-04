from django.contrib import admin
from .models import MeetingSummary

@admin.register(MeetingSummary)
class MeetingSummaryAdmin(admin.ModelAdmin):
    list_display = (
        'meeting_title', 'bot', 'participant_count', 'sentiment', 
        'meeting_type', 'is_processed', 'processing_time_seconds', 'created_at'
    )
    list_filter = ('is_processed', 'sentiment', 'meeting_type', 'llm_model_used')
    search_fields = ('meeting_title', 'summary_text', 'bot__recall_bot_id')
    readonly_fields = ('created_at', 'updated_at', 'processing_time_seconds', 'summary_data')
    
    fieldsets = (
        ('Meeting Info', {
            'fields': ('bot', 'meeting_title', 'meeting_url', 'participants')
        }),
        ('Summary', {
            'fields': ('summary_text', 'summary_data')
        }),
        ('Analysis', {
            'fields': ('key_topics', 'action_items', 'decisions_made', 'questions_raised', 'sentiment', 'meeting_type')
        }),
        ('Processing', {
            'fields': ('llm_model_used', 'processing_time_seconds', 'processing_cost', 'is_processed', 'processing_error')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )
    
    def participant_count(self, obj):
        return obj.participant_count
    participant_count.short_description = "Participants"