from django.db import models
from django.utils import timezone
from django.conf import settings
from datetime import timedelta


class CalendarIntegration(models.Model):
    """Calendar integration settings"""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='calendar_integrations')
    calendar_id = models.CharField(max_length=255)
    calendar_name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    auto_record_meetings = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['user', 'calendar_id']

    def __str__(self):
        return f"{self.user.email} - {self.calendar_name}"


class MeetingBot(models.Model):
    """Recall.ai bot instances for meetings"""
    STATUS_CHOICES = [
        ('created', 'Created'),
        ('joining', 'Joining'),
        ('in_call', 'In Call'),
        ('call_ended', 'Call Ended'),
        ('done', 'Done'),
        ('error', 'Error'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='meeting_bots')
    recall_bot_id = models.CharField(max_length=255, unique=True)
    recall_bot_uuid = models.UUIDField(blank=True, null=True, help_text="Recall.ai Bot UUID for tracking")
    meeting_url = models.URLField()
    meeting_title = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='created')
    calendar_event_id = models.CharField(max_length=255, blank=True)
    bot_config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Bot {self.recall_bot_id} - {self.meeting_title}"


class MeetingTranscript(models.Model):
    """Meeting transcriptions and AI analysis from Recall.ai"""
    bot = models.OneToOneField(MeetingBot, on_delete=models.CASCADE, related_name='transcript')
    
    # Basic transcript data
    transcript_data = models.JSONField()
    transcript_text = models.TextField(blank=True)
    meeting_duration = models.DurationField(blank=True, null=True)
    participant_count = models.IntegerField(default=0)
    recording_url = models.URLField(blank=True)
    
    # AI-generated content
    ai_summary = models.JSONField(blank=True, null=True)
    action_items = models.JSONField(blank=True, null=True)
    key_points = models.JSONField(blank=True, null=True)
    meeting_highlights = models.JSONField(blank=True, null=True)
    speaker_analytics = models.JSONField(blank=True, null=True)
    sentiment_analysis = models.JSONField(blank=True, null=True)
    decisions_made = models.JSONField(blank=True, null=True)
    questions_asked = models.JSONField(blank=True, null=True)
    
    # Processing status
    ai_processing_complete = models.BooleanField(default=False)
    ai_processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    ai_processed_at = models.DateTimeField(blank=True, null=True)

    def save(self, *args, **kwargs):
        if not self.expires_at:
            # Set expiration based on DATA_RETENTION_DAYS setting
            retention_days = getattr(settings, 'DATA_RETENTION_DAYS', 30)
            self.expires_at = timezone.now() + timedelta(days=retention_days)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Transcript for {self.bot.meeting_title}"

    @property
    def is_expired(self):
        """Check if transcript has expired"""
        return timezone.now() > self.expires_at


class WebhookLog(models.Model):
    """Log of webhook events from Recall.ai and Google Calendar"""
    EVENT_TYPES = [
        # Official bot status events from Recall.ai documentation
        ('bot.joining_call', 'Bot Joining Call'),
        ('bot.in_waiting_room', 'Bot In Waiting Room'),
        ('bot.in_call_not_recording', 'Bot In Call Not Recording'),
        ('bot.recording_permission_allowed', 'Recording Permission Allowed'),
        ('bot.recording_permission_denied', 'Recording Permission Denied'),
        ('bot.in_call_recording', 'Bot In Call Recording'),
        ('bot.call_ended', 'Bot Call Ended'),
        ('bot.done', 'Bot Done'),
        ('bot.fatal', 'Bot Fatal Error'),
        # Legacy and transcript events
        ('bot.status_change', 'Bot Status Change'),
        ('transcript.ready', 'Transcript Ready'),
        ('transcript.done', 'Transcript Done'),
        ('transcript.processing', 'Transcript Processing'),
        ('transcript.failed', 'Transcript Failed'),
        ('transcript.deleted', 'Transcript Deleted'),
        # Google Calendar webhook events
        ('calendar.sync', 'Calendar Sync'),
        ('calendar.event.created', 'Calendar Event Created'),
        ('calendar.event.updated', 'Calendar Event Updated'),
        ('calendar.event.cancelled', 'Calendar Event Cancelled'),
        ('calendar.event.deleted', 'Calendar Event Deleted'),
        ('calendar.channel.sync', 'Calendar Channel Sync'),
        ('calendar.channel.stop', 'Calendar Channel Stop'),
    ]

    event_type = models.CharField(max_length=50, choices=EVENT_TYPES)
    payload = models.JSONField()
    processed = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.event_type} - {self.created_at}"


class CalendarEventTracker(models.Model):
    """Track calendar events and their associated bots for change detection"""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='calendar_events')
    calendar_integration = models.ForeignKey(CalendarIntegration, on_delete=models.CASCADE, related_name='tracked_events')
    
    # Google Calendar event details
    google_event_id = models.CharField(max_length=255)
    event_title = models.CharField(max_length=500, blank=True)
    event_start_time = models.DateTimeField()
    event_end_time = models.DateTimeField()
    meeting_url = models.URLField(blank=True)
    
    # Event state tracking
    event_status = models.CharField(max_length=50, default='confirmed')  # confirmed, cancelled, tentative
    last_updated = models.DateTimeField()
    event_etag = models.CharField(max_length=255, blank=True)  # Google's ETag for change detection
    
    # Associated bot tracking
    meeting_bot = models.ForeignKey(MeetingBot, on_delete=models.SET_NULL, null=True, blank=True, related_name='calendar_event')
    bot_action_needed = models.CharField(max_length=50, blank=True)  # cancel, reschedule, create
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['user', 'google_event_id']
        indexes = [
            models.Index(fields=['event_start_time']),
            models.Index(fields=['event_status']),
            models.Index(fields=['bot_action_needed']),
        ]

    def __str__(self):
        return f"{self.event_title} - {self.event_start_time} ({self.event_status})"

    @property
    def has_meeting_url(self):
        """Check if event has a meeting URL"""
        return bool(self.meeting_url)

    @property
    def is_upcoming(self):
        """Check if event is upcoming (within next 24 hours)"""
        from django.utils import timezone
        from datetime import timedelta
        now = timezone.now()
        # Only consider meetings that are in the future (not past)
        return now < self.event_start_time <= now + timedelta(hours=24)

    def needs_bot_action(self):
        """Determine what bot action is needed based on event changes"""
        if self.event_status == 'cancelled' and self.meeting_bot:
            return 'cancel'
        elif self.event_status == 'confirmed' and self.has_meeting_url and self.is_upcoming:
            if not self.meeting_bot:
                # Check if there's already a bot for this meeting URL
                from django.apps import apps
                MeetingBot = apps.get_model('recall', 'MeetingBot')
                existing_bot = MeetingBot.objects.filter(
                    user=self.user,
                    meeting_url=self.meeting_url,
                    status__in=['created', 'joining', 'in_call', 'call_ended']
                ).first()
                
                if existing_bot:
                    # Link the existing bot to this event tracker
                    self.meeting_bot = existing_bot
                    self.save()
                    return None  # No action needed, bot already exists
                
                return 'create'
            elif self.meeting_bot and self.bot_action_needed == 'reschedule':
                return 'reschedule'
        return None


class DataRetentionLog(models.Model):
    """Log of data cleanup operations"""
    operation_type = models.CharField(max_length=50)
    records_deleted = models.IntegerField(default=0)
    executed_at = models.DateTimeField(auto_now_add=True)
    details = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.operation_type} - {self.records_deleted} records - {self.executed_at}"
