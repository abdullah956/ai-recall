# Generated manually to add back missing fields that are needed

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('recall', '0014_add_user_field_back'),
    ]

    operations = [
        # Add back calendar_event_id field
        migrations.AddField(
            model_name='meetingbot',
            name='calendar_event_id',
            field=models.CharField(blank=True, max_length=255),
        ),
        
        # Add back bot_config field
        migrations.AddField(
            model_name='meetingbot',
            name='bot_config',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
