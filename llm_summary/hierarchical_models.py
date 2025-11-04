"""
Models for Hierarchical Meeting Summarization
Weekly → Bi-Weekly → Monthly → etc.
"""
from django.db import models
from django.utils import timezone
from django.contrib.auth import get_user_model

User = get_user_model()

class WeeklySummary(models.Model):
    """7-day period summary"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="User who owns this summary")
    start_date = models.DateField()
    end_date = models.DateField()
    summary_data = models.JSONField(help_text="Complete weekly summary in JSON format")
    meeting_count = models.IntegerField(default=0, help_text="Number of meetings in this week")
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-start_date']
        unique_together = ['start_date', 'end_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Weekly Summary: {self.start_date} to {self.end_date}"

class BiWeeklySummary(models.Model):
    """14-day period summary"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="User who owns this summary")
    start_date = models.DateField()
    end_date = models.DateField()
    summary_data = models.JSONField(help_text="Complete bi-weekly summary in JSON format")
    
    # References to weekly summaries
    week1_summary = models.ForeignKey(WeeklySummary, on_delete=models.CASCADE, related_name='week1_biweekly')
    week2_summary = models.ForeignKey(WeeklySummary, on_delete=models.CASCADE, related_name='week2_biweekly')
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-start_date']
        unique_together = ['start_date', 'end_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Bi-Weekly Summary: {self.start_date} to {self.end_date}"

class MonthlySummary(models.Model):
    """28-day period summary"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="User who owns this summary")
    start_date = models.DateField()
    end_date = models.DateField()
    summary_data = models.JSONField(help_text="Complete monthly summary in JSON format")
    
    # References to bi-weekly summaries
    first_biweekly = models.ForeignKey(BiWeeklySummary, on_delete=models.CASCADE, related_name='first_monthly')
    second_biweekly = models.ForeignKey(BiWeeklySummary, on_delete=models.CASCADE, related_name='second_monthly')
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-start_date']
        unique_together = ['start_date', 'end_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Monthly Summary: {self.start_date} to {self.end_date}"

class BiMonthlySummary(models.Model):
    """60-day period summary (bi-monthly)"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="User who owns this summary")
    start_date = models.DateField()
    end_date = models.DateField()
    summary_data = models.JSONField(help_text="Complete bi-monthly summary in JSON format")
    
    # References to monthly summaries
    first_monthly = models.ForeignKey(MonthlySummary, on_delete=models.CASCADE, related_name='first_bimonthly')
    second_monthly = models.ForeignKey(MonthlySummary, on_delete=models.CASCADE, related_name='second_bimonthly')
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-start_date']
        unique_together = ['start_date', 'end_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Bi-Monthly Summary: {self.start_date} to {self.end_date}"

class QuarterlySummary(models.Model):
    """90-day period summary (quarterly - 3 months)"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, help_text="User who owns this summary")
    start_date = models.DateField()
    end_date = models.DateField()
    summary_data = models.JSONField(help_text="Complete quarterly summary in JSON format")
    
    # References to monthly summaries (3 months)
    first_monthly = models.ForeignKey(MonthlySummary, on_delete=models.CASCADE, related_name='first_quarterly')
    second_monthly = models.ForeignKey(MonthlySummary, on_delete=models.CASCADE, related_name='second_quarterly')
    third_monthly = models.ForeignKey(MonthlySummary, on_delete=models.CASCADE, related_name='third_quarterly')
    
    # Processing metadata
    is_processed = models.BooleanField(default=False)
    processing_time_seconds = models.FloatField(null=True, blank=True)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-start_date']
        unique_together = ['start_date', 'end_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date']),
            models.Index(fields=['is_processed']),
        ]
    
    def __str__(self):
        return f"Quarterly Summary: {self.start_date} to {self.end_date}"

