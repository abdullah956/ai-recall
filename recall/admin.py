from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth import get_user_model
from .models import (
    CalendarIntegration, MeetingBot, 
    MeetingTranscript, WebhookLog, DataRetentionLog
)

User = get_user_model()


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ['email', 'first_name', 'last_name', 'is_active', 'is_staff', 'date_joined']
    list_filter = ['is_active', 'is_staff', 'date_joined']
    search_fields = ['email', 'first_name', 'last_name']
    ordering = ['email']
    
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
        ('Recall.ai Integration', {'fields': ('google_access_token', 'google_refresh_token', 'google_token_expires_at', 'recall_ai_preferences')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'password1', 'password2'),
        }),
    )
    
    readonly_fields = ['date_joined', 'last_login']


@admin.register(CalendarIntegration)
class CalendarIntegrationAdmin(admin.ModelAdmin):
    list_display = ['user', 'calendar_name', 'is_active', 'auto_record_meetings', 'created_at']
    list_filter = ['is_active', 'auto_record_meetings', 'created_at']
    search_fields = ['user__email', 'calendar_name', 'calendar_id']


@admin.register(MeetingBot)
class MeetingBotAdmin(admin.ModelAdmin):
    list_display = ['recall_bot_id', 'user', 'meeting_title', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['recall_bot_id', 'meeting_title', 'user__email']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(MeetingTranscript)
class MeetingTranscriptAdmin(admin.ModelAdmin):
    list_display = ['bot', 'participant_count', 'meeting_duration', 'created_at', 'expires_at', 'is_expired']
    list_filter = ['created_at', 'expires_at']
    search_fields = ['bot__meeting_title', 'bot__recall_bot_id']
    readonly_fields = ['created_at', 'is_expired']


@admin.register(WebhookLog)
class WebhookLogAdmin(admin.ModelAdmin):
    list_display = ['event_type', 'processed', 'created_at', 'error_message']
    list_filter = ['event_type', 'processed', 'created_at']
    readonly_fields = ['created_at']


@admin.register(DataRetentionLog)
class DataRetentionLogAdmin(admin.ModelAdmin):
    list_display = ['operation_type', 'records_deleted', 'executed_at']
    list_filter = ['operation_type', 'executed_at']
    readonly_fields = ['executed_at']
