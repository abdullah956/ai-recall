"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from slack_bot import views as slack_views

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # API endpoints
    path('api/v1/', include('recall.urls')),
    path('api/v1/llm-summary/', include('llm_summary.urls')),
    path('api/v1/slack-bot/', include('slack_bot.urls')),
    
    # Direct webhook endpoints (for easier external access)
    path('api/v1/webhooks/slack/events/', slack_views.slack_events_webhook, name='slack-events-webhook-direct'),
    path('api/v1/webhooks/recall/slack-team/', slack_views.recall_slack_team_webhook, name='recall-slack-team-webhook-direct'), 
    path('api/v1/webhooks/recall/huddle/', slack_views.recall_huddle_webhook, name='recall-huddle-webhook-direct'),
    
    # OpenAPI 3 documentation with drf-spectacular
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('swagger/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]
