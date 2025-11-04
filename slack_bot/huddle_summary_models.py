"""
Slack Huddle Summary Models
Separate from regular meeting summaries to handle huddle-specific features
"""
from django.db import models
from django.utils import timezone
from datetime import timedelta
from django.conf import settings


class SlackHuddleSummary(models.Model):
    """LLM-generated summary specifically for Slack huddles"""
    
    HUDDLE_TYPES = [
        ('brainstorming', 'Brainstorming'),
        ('standup', 'Stand-up'),
        ('quick_sync', 'Quick Sync'),
        ('problem_solving', 'Problem Solving'),
        ('creative', 'Creative Discussion'),
        ('decision_making', 'Decision Making'),
        ('informal', 'Informal Chat'),
        ('other', 'Other'),
    ]
    
    # Link to the Slack huddle bot
    huddle_bot = models.OneToOneField(
        'recall.MeetingBot', 
        on_delete=models.CASCADE,
        related_name='slack_huddle_summary'
    )
    
    # Workspace and Channel Information
    workspace_id = models.CharField(max_length=20, blank=True, help_text="Slack workspace ID (e.g., T02JB2YRJAY)")
    workspace_name = models.CharField(max_length=100, blank=True, help_text="Slack workspace name")
    channel_id = models.CharField(max_length=20, blank=True, help_text="Slack channel ID")
    channel_name = models.CharField(max_length=100, blank=True, help_text="Slack channel name")
    huddle_id = models.CharField(max_length=50, blank=True, help_text="Slack huddle ID")
    
    # Summary content
    summary_text = models.TextField(help_text="Main summary of the huddle")
    huddle_type = models.CharField(max_length=20, choices=HUDDLE_TYPES, default='other')
    
    # Participants (extracted from transcript)
    participants = models.JSONField(
        default=list,
        help_text="List of participants with speaking time and details"
    )
    participant_count = models.IntegerField(default=0)
    
    # Key insights
    key_topics = models.JSONField(default=list, help_text="Main topics discussed")
    detailed_topics = models.JSONField(default=list, help_text="Detailed topics with context")
    conversation_flow = models.TextField(blank=True, help_text="Step-by-step conversation progression")
    key_discussions = models.JSONField(default=list, help_text="Detailed discussion points")
    outcomes = models.JSONField(default=list, help_text="What was decided or concluded")
    action_items = models.JSONField(default=list, help_text="Action items identified")
    decisions_made = models.JSONField(default=list, help_text="Decisions made during huddle")
    questions_raised = models.JSONField(default=list, help_text="Questions raised")
    technical_issues = models.JSONField(default=list, help_text="Technical problems discussed")
    conversation_end = models.TextField(blank=True, help_text="How the conversation concluded")
    
    # Huddle-specific metrics
    huddle_duration_minutes = models.FloatField(null=True, blank=True)
    dominant_language = models.CharField(max_length=10, default='en')
    languages_detected = models.JSONField(default=list, help_text="Languages spoken")
    
    # Sentiment and engagement
    overall_sentiment = models.CharField(
        max_length=10,
        choices=[('positive', 'Positive'), ('neutral', 'Neutral'), ('negative', 'Negative')],
        default='neutral'
    )
    engagement_level = models.CharField(
        max_length=10,
        choices=[('high', 'High'), ('medium', 'Medium'), ('low', 'Low')],
        default='medium'
    )
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    llm_model_used = models.CharField(max_length=50, default='gpt-4o-mini')
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField()
    
    def save(self, *args, **kwargs):
        if not self.expires_at:
            # Set expiration based on DATA_RETENTION_DAYS setting
            retention_days = getattr(settings, 'DATA_RETENTION_DAYS', 30)
            self.expires_at = timezone.now() + timedelta(days=retention_days)
        super().save(*args, **kwargs)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Slack Huddle Summary'
        verbose_name_plural = 'Slack Huddle Summaries'
    
    def __str__(self):
        return f"Huddle Summary: {self.huddle_bot.meeting_title[:50]}"
    
    @property
    def is_expired(self):
        """Check if summary has expired"""
        return timezone.now() > self.expires_at
    
    @property
    def primary_speaker(self):
        """Get the participant who spoke the most"""
        if not self.participants:
            return None
        return max(self.participants, key=lambda p: p.get('speaking_time_seconds', 0))
    
    @property
    def speaking_time_distribution(self):
        """Get speaking time distribution as percentages"""
        if not self.participants:
            return {}
        
        total_time = sum(p.get('speaking_time_seconds', 0) for p in self.participants)
        if total_time == 0:
            return {}
        
        return {
            p['name']: round((p.get('speaking_time_seconds', 0) / total_time) * 100, 1)
            for p in self.participants
        }


class SlackHuddleInsight(models.Model):
    """Additional insights and analytics for Slack huddles"""
    
    huddle_summary = models.OneToOneField(
        SlackHuddleSummary,
        on_delete=models.CASCADE,
        related_name='insights'
    )
    
    # Advanced analytics
    topic_transitions = models.JSONField(
        default=list,
        help_text="How topics flowed during the conversation"
    )
    
    interruption_count = models.IntegerField(default=0)
    silence_periods = models.JSONField(default=list, help_text="Periods of silence")
    
    # Collaboration metrics
    collaboration_score = models.FloatField(
        null=True, 
        blank=True,
        help_text="Score from 0-10 indicating collaboration level"
    )
    
    idea_generation_count = models.IntegerField(default=0)
    problem_solving_instances = models.IntegerField(default=0)
    
    # Follow-up suggestions
    suggested_next_steps = models.JSONField(default=list)
    recommended_attendees = models.JSONField(default=list)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = 'Slack Huddle Insight'
        verbose_name_plural = 'Slack Huddle Insights'
    
    def __str__(self):
        return f"Insights: {self.huddle_summary.huddle_bot.meeting_title[:50]}"
