from rest_framework import serializers
from .models import SlackWorkspace, SlackHuddle, SlackHuddleTranscript, SlackHuddleBot


class SlackWorkspaceSerializer(serializers.ModelSerializer):
    """
    Serializer for Slack workspace integrations
    
    This endpoint allows you to manage Slack workspace connections.
    Users can connect their Slack workspaces to enable automatic huddle transcription.
    """
    
    class Meta:
        model = SlackWorkspace
        fields = [
            'id', 'team_id', 'team_name', 'team_domain', 'bot_user_id',
            'is_active', 'auto_transcribe_huddles', 'installed_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'team_id', 'team_name', 'team_domain', 'bot_user_id',
            'installed_at', 'updated_at'
        ]
    
    def to_representation(self, instance):
        """Add computed fields for better API documentation"""
        data = super().to_representation(instance)
        data['workspace_url'] = f"https://{instance.team_domain}.slack.com" if instance.team_domain else None
        return data


class SlackHuddleBotSerializer(serializers.ModelSerializer):
    """Serializer for Slack huddle bots"""
    
    class Meta:
        model = SlackHuddleBot
        fields = [
            'id', 'recall_bot_id', 'bot_email', 'invite_sent', 'invite_sent_at',
            'bot_joined', 'bot_joined_at', 'recording_started', 'recording_started_at',
            'recording_ended', 'recording_ended_at', 'last_error', 'error_count'
        ]
        read_only_fields = ['id']


class SlackHuddleTranscriptSerializer(serializers.ModelSerializer):
    """Serializer for Slack huddle transcripts"""
    huddle_info = serializers.SerializerMethodField()
    
    class Meta:
        model = SlackHuddleTranscript
        fields = [
            'id', 'transcript_text', 'summary', 'action_items', 'key_points',
            'participants_analysis', 'processing_status', 'processed_at',
            'created_at', 'huddle_info'
        ]
        read_only_fields = ['id', 'created_at', 'huddle_info']
    
    def get_huddle_info(self, obj):
        return {
            'huddle_id': obj.huddle.huddle_id,
            'channel_name': obj.huddle.channel_name,
            'started_at': obj.huddle.started_at,
            'duration': str(obj.huddle.duration) if obj.huddle.duration else None,
            'participant_count': obj.huddle.participant_count
        }


class SlackHuddleSerializer(serializers.ModelSerializer):
    """Serializer for Slack huddles"""
    workspace_name = serializers.CharField(source='workspace.team_name', read_only=True)
    bot_details = SlackHuddleBotSerializer(read_only=True)
    transcript = SlackHuddleTranscriptSerializer(read_only=True)
    duration_str = serializers.SerializerMethodField()
    
    class Meta:
        model = SlackHuddle
        fields = [
            'id', 'huddle_id', 'channel_id', 'channel_name', 'started_at',
            'ended_at', 'duration', 'duration_str', 'participant_count',
            'participants', 'status', 'workspace_name', 'bot_details',
            'transcript', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'huddle_id', 'created_at', 'updated_at', 'workspace_name',
            'bot_details', 'transcript', 'duration_str'
        ]
    
    def get_duration_str(self, obj):
        if obj.duration:
            return str(obj.duration).split('.')[0]  # Remove microseconds
        return None


class SlackOAuthInitSerializer(serializers.Serializer):
    """Serializer for initiating Slack OAuth"""
    redirect_uri = serializers.URLField(required=False)
    state = serializers.CharField(required=False, max_length=255)

