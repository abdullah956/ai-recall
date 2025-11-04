from django.db import models
from django.conf import settings
from django.utils import timezone

class MeetingSummary(models.Model):
    """LLM-generated meeting summaries with structured data"""
    
    # Link to the original meeting bot
    bot = models.OneToOneField('recall.MeetingBot', on_delete=models.CASCADE, related_name='llm_summary')
    
    # Structured summary data matching the requested schema
    summary_data = models.JSONField(help_text="Complete structured summary in JSON format")
    
    # Individual fields for easier querying
    meeting_title = models.CharField(max_length=500)
    meeting_url = models.URLField()
    summary_text = models.TextField(help_text="Main summary text")
    participants = models.JSONField(default=list, help_text="List of participant names")
    
    # Additional LLM analysis
    key_topics = models.JSONField(default=list, help_text="Main topics discussed")
    action_items = models.JSONField(default=list, help_text="Action items extracted")
    decisions_made = models.JSONField(default=list, help_text="Decisions made in meeting")
    questions_raised = models.JSONField(default=list, help_text="Questions raised")
    sentiment = models.CharField(max_length=20, default='neutral', help_text="Overall meeting sentiment")
    meeting_type = models.CharField(max_length=50, default='discussion', help_text="Type of meeting")
    
    # Processing metadata
    llm_model_used = models.CharField(max_length=50, default='gpt-4o-mini')
    processing_cost = models.DecimalField(max_digits=10, decimal_places=6, null=True, blank=True)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    
    # Status
    is_processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['meeting_title']),
            models.Index(fields=['sentiment']),
            models.Index(fields=['meeting_type']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Summary: {self.meeting_title}"
    
    @property
    def participant_count(self):
        """Get number of participants"""
        return len(self.participants) if self.participants else 0
    
    def get_formatted_summary(self):
        """Get the summary in the requested format"""
        return {
            "bot_id": self.bot.recall_bot_id,
            "meeting_title": self.meeting_title,
            "meeting_url": self.meeting_url,
            "summary": self.summary_text,
            "participants_name": self.participants
        }