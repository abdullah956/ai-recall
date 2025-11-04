from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import timedelta

# Import the huddle summary models
from .huddle_summary_models import SlackHuddleSummary, SlackHuddleInsight


class SlackWorkspace(models.Model):
    """Slack workspace integration"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name='slack_workspaces'
    )
    
    # Slack workspace details
    team_id = models.CharField(max_length=50, unique=True, help_text="Slack Team ID")
    team_name = models.CharField(max_length=255, help_text="Slack Workspace Name")
    team_domain = models.CharField(max_length=255, blank=True, help_text="Slack Workspace Domain")
    
    # OAuth tokens
    bot_access_token = models.CharField(max_length=255, help_text="Bot User OAuth Token")
    user_access_token = models.CharField(max_length=255, blank=True, help_text="User OAuth Token")
    
    # Bot details
    bot_user_id = models.CharField(max_length=50, help_text="Bot User ID")
    bot_scopes = models.TextField(help_text="Comma-separated list of bot scopes")
    
    # Integration settings
    is_active = models.BooleanField(default=True)
    auto_transcribe_huddles = models.BooleanField(default=True, help_text="Auto-transcribe huddles")
    
    # Metadata
    installed_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Slack Workspace"
        verbose_name_plural = "Slack Workspaces"
    
    def __str__(self):
        return f"{self.team_name} ({self.team_domain})"


class SlackHuddle(models.Model):
    """Slack huddle session"""
    workspace = models.ForeignKey(
        SlackWorkspace, 
        on_delete=models.CASCADE, 
        related_name='huddles'
    )
    
    # Slack huddle details
    huddle_id = models.CharField(max_length=255, unique=True, help_text="Slack Huddle ID")
    channel_id = models.CharField(max_length=50, help_text="Slack Channel ID")
    channel_name = models.CharField(max_length=255, blank=True, help_text="Slack Channel Name")
    
    # Huddle timing
    started_at = models.DateTimeField(help_text="When the huddle started")
    ended_at = models.DateTimeField(null=True, blank=True, help_text="When the huddle ended")
    duration = models.DurationField(null=True, blank=True, help_text="Huddle duration")
    
    # Participants
    participant_count = models.IntegerField(default=0)
    participants = models.JSONField(default=list, help_text="List of participant user IDs")
    
    # Recall.ai integration
    recall_bot = models.ForeignKey(
        'recall.MeetingBot', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='slack_huddle'
    )
    bot_creation_attempted = models.BooleanField(default=False)
    bot_creation_error = models.TextField(blank=True)
    
    # Status
    status = models.CharField(
        max_length=20,
        choices=[
            ('active', 'Active'),
            ('ended', 'Ended'),
            ('transcribing', 'Transcribing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='active'
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Slack Huddle"
        verbose_name_plural = "Slack Huddles"
        ordering = ['-started_at']
    
    def __str__(self):
        return f"Huddle in #{self.channel_name} - {self.started_at}"
    
    @property
    def is_active(self):
        """Check if huddle is currently active"""
        return self.status == 'active' and not self.ended_at
    
    @property
    def has_transcript(self):
        """Check if huddle has a transcript"""
        return hasattr(self, 'transcript') and self.transcript is not None


class SlackHuddleTranscript(models.Model):
    """Transcript from a Slack huddle via Recall.ai"""
    huddle = models.OneToOneField(
        SlackHuddle, 
        on_delete=models.CASCADE, 
        related_name='transcript'
    )
    
    # Transcript data
    transcript_text = models.TextField(help_text="Full transcript text")
    transcript_data = models.JSONField(help_text="Structured transcript data from Recall.ai")
    
    # Analysis
    summary = models.TextField(blank=True, help_text="AI-generated summary")
    action_items = models.JSONField(default=list, help_text="Extracted action items")
    key_points = models.JSONField(default=list, help_text="Key discussion points")
    participants_analysis = models.JSONField(default=dict, help_text="Speaker analytics")
    
    # Metadata
    processing_status = models.CharField(
        max_length=20,
        choices=[
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='processing'
    )
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "Slack Huddle Transcript"
        verbose_name_plural = "Slack Huddle Transcripts"
    
    def __str__(self):
        return f"Transcript for {self.huddle}"


class SlackHuddleBot(models.Model):
    """Recall.ai bot specifically for Slack huddles"""
    huddle = models.OneToOneField(
        SlackHuddle, 
        on_delete=models.CASCADE, 
        related_name='bot_details'
    )
    
    # Recall.ai bot details
    recall_bot_id = models.CharField(max_length=255, help_text="Recall.ai Bot ID")
    recall_bot_uuid = models.UUIDField(blank=True, null=True, help_text="Recall.ai Bot UUID for tracking")
    bot_email = models.EmailField(help_text="Bot email for Slack invite")
    
    # Bot configuration
    bot_config = models.JSONField(default=dict, help_text="Bot configuration sent to Recall.ai")
    
    # Status tracking
    invite_sent = models.BooleanField(default=False)
    invite_sent_at = models.DateTimeField(null=True, blank=True)
    bot_joined = models.BooleanField(default=False)
    bot_joined_at = models.DateTimeField(null=True, blank=True)
    
    # Recording details
    recording_started = models.BooleanField(default=False)
    recording_started_at = models.DateTimeField(null=True, blank=True)
    recording_ended = models.BooleanField(default=False)
    recording_ended_at = models.DateTimeField(null=True, blank=True)
    
    # Error tracking
    last_error = models.TextField(blank=True)
    error_count = models.IntegerField(default=0)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Slack Huddle Bot"
        verbose_name_plural = "Slack Huddle Bots"
    
    def __str__(self):
        return f"Bot for {self.huddle}"


class SlackWebhookLog(models.Model):
    """Log of Slack webhook events"""
    workspace = models.ForeignKey(
        SlackWorkspace, 
        on_delete=models.CASCADE, 
        related_name='webhook_logs',
        null=True, 
        blank=True
    )
    
    # Event details
    event_type = models.CharField(max_length=100, help_text="Slack event type")
    event_subtype = models.CharField(max_length=100, blank=True, help_text="Slack event subtype")
    
    # Payload
    payload = models.JSONField(help_text="Full webhook payload")
    headers = models.JSONField(default=dict, help_text="Request headers")
    
    # Processing
    processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    
    # Metadata
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        verbose_name = "Slack Webhook Log"
        verbose_name_plural = "Slack Webhook Logs"
        ordering = ['-received_at']
    
    def __str__(self):
        return f"{self.event_type} - {self.received_at}"

