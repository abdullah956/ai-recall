from rest_framework import serializers
from .models import MeetingSummary

class MeetingSummarySerializer(serializers.ModelSerializer):
    """Serializer for meeting summaries"""
    
    bot_id = serializers.SerializerMethodField()
    participant_count = serializers.SerializerMethodField()
    formatted_summary = serializers.SerializerMethodField()
    
    class Meta:
        model = MeetingSummary
        fields = [
            'id', 'bot_id', 'meeting_title', 'meeting_url', 'summary_text',
            'participants', 'participant_count', 'key_topics', 'action_items',
            'decisions_made', 'questions_raised', 'sentiment', 'meeting_type',
            'llm_model_used', 'processing_time_seconds', 'is_processed',
            'created_at', 'updated_at', 'formatted_summary'
        ]
        read_only_fields = fields
    
    def get_bot_id(self, obj):
        return obj.bot.recall_bot_id if obj.bot else None
    
    def get_participant_count(self, obj):
        return obj.participant_count
    
    def get_formatted_summary(self, obj):
        return obj.get_formatted_summary()

class MeetingSummaryCreateSerializer(serializers.Serializer):
    """Serializer for creating meeting summaries"""
    
    bot_id = serializers.CharField(help_text="Recall.ai bot ID")
    force_regenerate = serializers.BooleanField(default=False, help_text="Force regenerate if summary exists")

class MeetingSummaryResponseSerializer(serializers.Serializer):
    """Response serializer matching the requested schema"""
    
    bot_id = serializers.CharField()
    meeting_title = serializers.CharField()
    meeting_url = serializers.URLField()
    summary = serializers.CharField()
    participants_name = serializers.ListField(child=serializers.CharField())
