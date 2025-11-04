from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    SlackWorkspaceViewSet,
    SlackHuddleViewSet,
    SlackHuddleTranscriptViewSet,
    SlackHuddleBotListView,
    slack_events_webhook,
    recall_huddle_webhook,
    recall_slack_team_webhook,
    slack_oauth_callback
)
from .slash_commands import handle_slash_command, handle_interactive_component

# Create router and register viewsets
router = DefaultRouter()
router.register(r'workspaces', SlackWorkspaceViewSet, basename='slack-workspace')
router.register(r'huddles', SlackHuddleViewSet, basename='slack-huddle')
router.register(r'transcripts', SlackHuddleTranscriptViewSet, basename='slack-transcript')
router.register(r'huddle-bots', SlackHuddleBotListView, basename='slack-huddle-bots')

app_name = 'slack_bot'

urlpatterns = [
    # API endpoints
    path('', include(router.urls)),
    
    # Webhook endpoints
    path('webhooks/slack/events/', slack_events_webhook, name='slack-events-webhook'),
    path('webhooks/slack/commands/', handle_slash_command, name='slack-slash-commands'),
    path('webhooks/slack/interactive/', handle_interactive_component, name='slack-interactive'),
    path('webhooks/recall/huddle/', recall_huddle_webhook, name='recall-huddle-webhook'),
    path('webhooks/recall/slack-team/', recall_slack_team_webhook, name='recall-slack-team-webhook'),
    
    # OAuth endpoints
    path('oauth/callback/', slack_oauth_callback, name='slack-oauth-callback'),
]
