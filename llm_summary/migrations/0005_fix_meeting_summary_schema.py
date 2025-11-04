# Generated manually to fix MeetingSummary schema mismatch

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('llm_summary', '0004_make_user_required'),
    ]

    operations = [
        # Add missing columns to MeetingSummary
        migrations.AddField(
            model_name='meetingsummary',
            name='bot',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, to='recall.meetingbot'),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='summary_data',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='meeting_title',
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='meeting_url',
            field=models.URLField(blank=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='participants',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='decisions_made',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='questions_raised',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='sentiment',
            field=models.CharField(blank=True, max_length=20, default='neutral'),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='meeting_type',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='llm_model_used',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='processing_cost',
            field=models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='processing_time_seconds',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='meetingsummary',
            name='processing_error',
            field=models.TextField(blank=True),
        ),
    ]
