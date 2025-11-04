from django.apps import AppConfig


class SlackBotConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'slack_bot'
    verbose_name = 'Slack Bot Integration'

