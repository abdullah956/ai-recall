from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import (
    CalendarIntegration, MeetingBot, 
    MeetingTranscript, WebhookLog, DataRetentionLog
)

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """User serializer"""
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'is_google_token_valid', 'recall_ai_preferences']
        read_only_fields = ['id', 'is_google_token_valid']


class UserRegistrationSerializer(serializers.ModelSerializer):
    """User registration serializer"""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['email', 'first_name', 'last_name', 'password', 'password_confirm']
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError("Passwords don't match")
        return attrs
    
    def create(self, validated_data):
        validated_data.pop('password_confirm')
        user = User.objects.create_user(**validated_data)
        return user


class UserLoginSerializer(serializers.Serializer):
    """User login serializer"""
    email = serializers.EmailField()
    password = serializers.CharField()


class CalendarIntegrationSerializer(serializers.ModelSerializer):
    """Calendar integration serializer"""
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = CalendarIntegration
        fields = [
            'id', 'user', 'calendar_id', 'calendar_name', 'is_active',
            'auto_record_meetings', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']


class MeetingBotSerializer(serializers.ModelSerializer):
    """Meeting bot serializer"""
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = MeetingBot
        fields = [
            'id', 'user', 'recall_bot_id', 'recall_bot_uuid', 'meeting_url', 'meeting_title',
            'status', 'calendar_event_id', 'bot_config', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'user', 'recall_bot_id', 'recall_bot_uuid', 'created_at', 'updated_at']


class MeetingTranscriptSerializer(serializers.ModelSerializer):
    """Meeting transcript serializer"""
    bot = MeetingBotSerializer(read_only=True)
    is_expired = serializers.ReadOnlyField()
    
    class Meta:
        model = MeetingTranscript
        fields = [
            'id', 'bot', 'transcript_data', 'transcript_text', 'meeting_duration',
            'participant_count', 'recording_url', 'created_at', 'expires_at', 'is_expired'
        ]
        read_only_fields = ['id', 'created_at', 'expires_at', 'is_expired']


class WebhookLogSerializer(serializers.ModelSerializer):
    """Webhook log serializer"""
    class Meta:
        model = WebhookLog
        fields = [
            'id', 'event_type', 'payload', 'processed', 'error_message', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class DataRetentionLogSerializer(serializers.ModelSerializer):
    """Data retention log serializer"""
    class Meta:
        model = DataRetentionLog
        fields = [
            'id', 'operation_type', 'records_deleted', 'executed_at', 'details'
        ]
        read_only_fields = ['id', 'executed_at']


# Webhook payload serializers
class RecallWebhookSerializer(serializers.Serializer):
    """Recall.ai webhook payload serializer"""
    bot_id = serializers.CharField()
    event_type = serializers.CharField()
    data = serializers.JSONField()
    timestamp = serializers.DateTimeField()


class CalendarWebhookSerializer(serializers.Serializer):
    """Calendar webhook payload serializer"""
    calendar_id = serializers.CharField()
    event_id = serializers.CharField()
    event_type = serializers.CharField()
    event_data = serializers.JSONField()


# Request/Response serializers
class BotCreateRequestSerializer(serializers.Serializer):
    """Bot creation request serializer"""
    meeting_url = serializers.URLField()
    meeting_title = serializers.CharField(max_length=500, required=False, allow_blank=True)
    calendar_event_id = serializers.CharField(max_length=255, required=False, allow_blank=True)
    bot_config = serializers.JSONField(required=False, default=dict)


class GoogleOAuthCallbackSerializer(serializers.Serializer):
    """Google OAuth callback serializer"""
    code = serializers.CharField()
    state = serializers.CharField(required=False)


class UserPreferencesSerializer(serializers.Serializer):
    """User preferences serializer"""
    auto_record_meetings = serializers.BooleanField(default=True)
    recording_quality = serializers.ChoiceField(
        choices=['high', 'medium', 'low'], 
        default='medium'
    )
    transcript_language = serializers.CharField(max_length=10, default='en')
    notification_settings = serializers.JSONField(default=dict)
