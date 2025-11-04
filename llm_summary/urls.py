from django.urls import path
from .views import (
    create_meeting_summary,
    get_meeting_summary,
    list_meeting_summaries,
    get_meeting_analytics,
)

urlpatterns = [
    path('create/', create_meeting_summary, name='create-meeting-summary'),
    path('list/', list_meeting_summaries, name='list-meeting-summaries'),
    path('<str:bot_id>/', get_meeting_summary, name='get-meeting-summary'),
    path('<str:bot_id>/analytics/', get_meeting_analytics, name='get-meeting-analytics'),
]
