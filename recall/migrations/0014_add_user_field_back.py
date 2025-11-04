# Generated manually to add user field back to MeetingBot

from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):

    dependencies = [
        ('recall', '0009_populate_recall_bot_uuid'),
    ]

    operations = [
        # Add user field back to MeetingBot
        migrations.AddField(
            model_name='meetingbot',
            name='user',
            field=models.ForeignKey(
                settings.AUTH_USER_MODEL, 
                on_delete=models.CASCADE, 
                related_name='meeting_bots',
                null=True,  # Allow null temporarily
                blank=True
            ),
        ),
    ]
