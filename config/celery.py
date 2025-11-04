import os
from celery import Celery
from django.conf import settings

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('tenex_recall_integration')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()

# Celery beat schedule for periodic tasks
app.conf.beat_schedule = {
    'cleanup-expired-transcripts': {
        'task': 'recall.tasks.cleanup_expired_transcripts',
        'schedule': 86400.0,  # Run daily (24 hours)
    },
    'cleanup-old-webhook-logs': {
        'task': 'recall.tasks.cleanup_old_webhook_logs',
        'schedule': 86400.0,  # Run daily
    },
    'cleanup-completed-bots': {
        'task': 'recall.tasks.cleanup_completed_bots',
        'schedule': 86400.0,  # Run daily
    },
    'process-webhook-queue': {
        'task': 'recall.tasks.process_webhook_queue',
        'schedule': 300.0,  # Run every 5 minutes
    },
    'health-check-recall-service': {
        'task': 'recall.tasks.health_check_recall_service',
        'schedule': 1800.0,  # Run every 30 minutes
    },
    'sync-all-user-calendars': {
        'task': 'recall.tasks.sync_all_user_calendars',
        'schedule': 120.0,  # Run every 2 minutes to check for new meetings
    },
    'auto-monitor-huddles': {
        'task': 'slack_bot.tasks.auto_monitor_huddles',
        'schedule': 120.0,  # Every 2 minutes - automatically detect and transcribe huddles
    },
    'generate-weekly-summaries': {
        'task': 'llm_summary.tasks.generate_weekly_summaries',
        'schedule': 604800.0,  # Run every 7 days (604800 seconds)
    },
    'generate-biweekly-summaries': {
        'task': 'llm_summary.tasks.generate_biweekly_summaries',
        'schedule': 86400.0,  # Run daily to check if 2 weekly summaries exist
    },
    'generate-monthly-summaries': {
        'task': 'llm_summary.tasks.generate_monthly_summaries',
        'schedule': 86400.0,  # Run daily to check if 2 bi-weekly summaries exist
    },
}

app.conf.timezone = 'UTC'


@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
