from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from . import views

# Create router for viewsets (if needed later)
router = DefaultRouter()

app_name = 'recall'

urlpatterns = [
    # Health check
    path('health/', views.HealthCheckView.as_view(), name='health_check'),
    
    # Authentication endpoints
    path('auth/register/', views.UserRegistrationView.as_view(), name='user_register'),
    path('auth/login/', views.UserLoginView.as_view(), name='user_login'),
    path('auth/logout/', views.UserLogoutView.as_view(), name='user_logout'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    
    # Google OAuth endpoints
    path('auth/google/', views.GoogleOAuthInitiateView.as_view(), name='google_oauth_initiate'),
    path('auth/google/callback/', views.GoogleOAuthCallbackView.as_view(), name='google_oauth_callback'),
    
    # Webhook endpoints (both singular and plural for compatibility)
    path('webhook/recall/', views.RecallWebhookView.as_view(), name='recall_webhook'),
    path('webhooks/recall/', views.RecallWebhookView.as_view(), name='recall_webhook_plural'),
    path('webhooks/calendar/', views.CalendarWebhookView.as_view(), name='calendar_webhook'),
    
    # User profile
    path('profile/', views.UserProfileView.as_view(), name='user_profile'),
    
    # Meeting bots
    path('bots/', views.MeetingBotListView.as_view(), name='meeting_bots'),
    path('bots/uuid/<str:bot_uuid>/', views.BotByUUIDView.as_view(), name='bot_by_uuid'),
    path('bots/<uuid:bot_id>/', views.BotDeleteView.as_view(), name='delete_bot'),
    path('bots/<uuid:bot_id>/status/', views.BotStatusView.as_view(), name='bot_status'),
    path('bots/<uuid:bot_id>/transcript/', views.BotTranscriptView.as_view(), name='bot_transcript'),
    path('bots/<uuid:bot_id>/summary/', views.BotAISummaryView.as_view(), name='bot_ai_summary'),
    path('bots/<uuid:bot_id>/action-items/', views.BotActionItemsView.as_view(), name='bot_action_items'),
    path('bots/<uuid:bot_id>/highlights/', views.BotHighlightsView.as_view(), name='bot_highlights'),
    
    # Calendar integration
    path('calendar/events/', views.CalendarEventsView.as_view(), name='calendar_events'),
    path('calendar/setup-webhook/', views.SetupCalendarWebhookView.as_view(), name='setup_calendar_webhook'),
    
    # Include router URLs
    path('', include(router.urls)),
]
