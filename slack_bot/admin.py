from django.contrib import admin
from .models import SlackWorkspace, SlackHuddle, SlackHuddleTranscript, SlackHuddleBot, SlackWebhookLog
from .huddle_summary_models import SlackHuddleSummary, SlackHuddleInsight


@admin.register(SlackWorkspace)
class SlackWorkspaceAdmin(admin.ModelAdmin):
    list_display = [
        'team_name', 'team_domain', 'user', 'is_active', 
        'auto_transcribe_huddles', 'installed_at'
    ]
    list_filter = ['is_active', 'auto_transcribe_huddles', 'installed_at']
    search_fields = ['team_name', 'team_domain', 'team_id', 'user__email']
    readonly_fields = [
        'team_id', 'team_name', 'team_domain', 'bot_user_id', 
        'bot_scopes', 'installed_at', 'updated_at'
    ]
    fieldsets = [
        ('Workspace Info', {
            'fields': ['user', 'team_id', 'team_name', 'team_domain', 'bot_user_id']
        }),
        ('OAuth Tokens', {
            'fields': ['bot_access_token', 'user_access_token', 'bot_scopes'],
            'classes': ['collapse']
        }),
        ('Settings', {
            'fields': ['is_active', 'auto_transcribe_huddles']
        }),
        ('Metadata', {
            'fields': ['installed_at', 'updated_at'],
            'classes': ['collapse']
        }),
    ]


@admin.register(SlackHuddle)
class SlackHuddleAdmin(admin.ModelAdmin):
    list_display = [
        'huddle_id', 'channel_name', 'workspace', 'started_at', 
        'duration', 'participant_count', 'status', 'has_transcript'
    ]
    list_filter = ['status', 'workspace', 'started_at']
    search_fields = ['huddle_id', 'channel_name', 'channel_id']
    readonly_fields = [
        'huddle_id', 'channel_id', 'started_at', 'ended_at', 
        'duration', 'created_at', 'updated_at'
    ]
    date_hierarchy = 'started_at'
    
    fieldsets = [
        ('Huddle Info', {
            'fields': ['workspace', 'huddle_id', 'channel_id', 'channel_name']
        }),
        ('Timing', {
            'fields': ['started_at', 'ended_at', 'duration']
        }),
        ('Participants', {
            'fields': ['participant_count', 'participants']
        }),
        ('Bot Integration', {
            'fields': ['recall_bot', 'bot_creation_attempted', 'bot_creation_error'],
            'classes': ['collapse']
        }),
        ('Status', {
            'fields': ['status']
        }),
        ('Metadata', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    ]
    
    def has_transcript(self, obj):
        return hasattr(obj, 'transcript') and obj.transcript is not None
    has_transcript.boolean = True
    has_transcript.short_description = 'Has Transcript'


@admin.register(SlackHuddleTranscript)
class SlackHuddleTranscriptAdmin(admin.ModelAdmin):
    list_display = [
        'huddle', 'processing_status', 'processed_at', 'created_at',
        'has_summary', 'action_items_count'
    ]
    list_filter = ['processing_status', 'processed_at', 'created_at']
    search_fields = [
        'huddle__huddle_id', 'huddle__channel_name', 'transcript_text', 'summary'
    ]
    readonly_fields = ['huddle', 'processed_at', 'created_at']
    date_hierarchy = 'created_at'
    
    fieldsets = [
        ('Huddle Info', {
            'fields': ['huddle']
        }),
        ('Transcript', {
            'fields': ['transcript_text', 'transcript_data'],
            'classes': ['collapse']
        }),
        ('Analysis', {
            'fields': ['summary', 'action_items', 'key_points', 'participants_analysis']
        }),
        ('Processing', {
            'fields': ['processing_status', 'processed_at', 'created_at']
        }),
    ]
    
    def has_summary(self, obj):
        return bool(obj.summary)
    has_summary.boolean = True
    has_summary.short_description = 'Has Summary'
    
    def action_items_count(self, obj):
        return len(obj.action_items) if obj.action_items else 0
    action_items_count.short_description = 'Action Items'


@admin.register(SlackHuddleBot)
class SlackHuddleBotAdmin(admin.ModelAdmin):
    list_display = [
        'huddle', 'recall_bot_id', 'invite_sent', 'bot_joined',
        'recording_started', 'recording_ended', 'error_count'
    ]
    list_filter = [
        'invite_sent', 'bot_joined', 'recording_started', 'recording_ended',
        'created_at'
    ]
    search_fields = ['recall_bot_id', 'bot_email', 'huddle__huddle_id']
    readonly_fields = [
        'huddle', 'recall_bot_id', 'bot_email', 'bot_config',
        'created_at', 'updated_at'
    ]
    
    fieldsets = [
        ('Bot Info', {
            'fields': ['huddle', 'recall_bot_id', 'bot_email', 'bot_config']
        }),
        ('Invite Status', {
            'fields': ['invite_sent', 'invite_sent_at', 'bot_joined', 'bot_joined_at']
        }),
        ('Recording Status', {
            'fields': [
                'recording_started', 'recording_started_at',
                'recording_ended', 'recording_ended_at'
            ]
        }),
        ('Error Tracking', {
            'fields': ['last_error', 'error_count'],
            'classes': ['collapse']
        }),
        ('Metadata', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    ]


@admin.register(SlackWebhookLog)
class SlackWebhookLogAdmin(admin.ModelAdmin):
    list_display = [
        'event_type', 'event_subtype', 'workspace', 'processed',
        'received_at', 'processed_at'
    ]
    list_filter = ['event_type', 'processed', 'received_at', 'workspace']
    search_fields = ['event_type', 'event_subtype', 'payload']
    readonly_fields = [
        'event_type', 'event_subtype', 'payload', 'headers',
        'received_at', 'processed_at'
    ]
    date_hierarchy = 'received_at'
    
    fieldsets = [
        ('Event Info', {
            'fields': ['workspace', 'event_type', 'event_subtype']
        }),
        ('Processing', {
            'fields': ['processed', 'processing_error', 'processed_at']
        }),
        ('Data', {
            'fields': ['payload', 'headers'],
            'classes': ['collapse']
        }),
        ('Metadata', {
            'fields': ['received_at']
        }),
    ]
    
    # Show recent logs first
    ordering = ['-received_at']


@admin.register(SlackHuddleSummary)
class SlackHuddleSummaryAdmin(admin.ModelAdmin):
    list_display = [
        'huddle_bot', 'workspace_name', 'channel_name', 'huddle_type', 'participant_count', 
        'overall_sentiment', 'engagement_level', 'is_processed', 'created_at'
    ]
    list_filter = [
        'workspace_name', 'huddle_type', 'overall_sentiment', 'engagement_level', 
        'is_processed', 'dominant_language', 'created_at'
    ]
    search_fields = ['huddle_bot__meeting_title', 'summary_text']
    readonly_fields = [
        'huddle_bot', 'processing_time_seconds', 'llm_model_used', 
        'created_at', 'updated_at', 'expires_at'
    ]
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Basic Info', {
            'fields': ('huddle_bot', 'huddle_type', 'is_processed')
        }),
        ('Workspace & Channel', {
            'fields': ('workspace_id', 'workspace_name', 'channel_id', 'channel_name', 'huddle_id')
        }),
        ('Summary Content', {
            'fields': ('summary_text', 'key_topics', 'action_items', 'decisions_made', 'questions_raised')
        }),
        ('Participants', {
            'fields': ('participants', 'participant_count'),
            'description': 'Detailed participant analysis with speaking time and word counts'
        }),
        ('Language & Metrics', {
            'fields': ('dominant_language', 'languages_detected', 'huddle_duration_minutes')
        }),
        ('Sentiment & Engagement', {
            'fields': ('overall_sentiment', 'engagement_level')
        }),
        ('Processing Info', {
            'fields': ('processing_time_seconds', 'llm_model_used', 'processing_error'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at', 'expires_at'),
            'classes': ('collapse',)
        })
    )
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('huddle_bot')


@admin.register(SlackHuddleInsight)
class SlackHuddleInsightAdmin(admin.ModelAdmin):
    list_display = [
        'huddle_summary', 'collaboration_score', 'idea_generation_count', 
        'problem_solving_instances', 'created_at'
    ]
    list_filter = ['collaboration_score', 'created_at']
    search_fields = ['huddle_summary__huddle_bot__meeting_title']
    readonly_fields = ['huddle_summary', 'created_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Basic Info', {
            'fields': ('huddle_summary', 'collaboration_score')
        }),
        ('Analytics', {
            'fields': ('idea_generation_count', 'problem_solving_instances', 'interruption_count')
        }),
        ('Advanced Insights', {
            'fields': ('topic_transitions', 'silence_periods'),
            'classes': ('collapse',)
        }),
        ('Suggestions', {
            'fields': ('suggested_next_steps', 'recommended_attendees')
        }),
        ('Timestamps', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        })
    )

