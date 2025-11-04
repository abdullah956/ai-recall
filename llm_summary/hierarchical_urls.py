"""
URL patterns for hierarchical meeting summaries
"""
from django.urls import path
from . import hierarchical_views

app_name = 'hierarchical'

urlpatterns = [
    # Weekly summaries
    path('weekly/', hierarchical_views.WeeklySummariesListView.as_view(), name='weekly_list'),
    path('weekly/<int:summary_id>/', hierarchical_views.WeeklySummaryDetailView.as_view(), name='weekly_detail'),
    
    # Bi-weekly summaries
    path('biweekly/', hierarchical_views.BiWeeklySummariesListView.as_view(), name='biweekly_list'),
    path('biweekly/<int:summary_id>/', hierarchical_views.BiWeeklySummaryDetailView.as_view(), name='biweekly_detail'),
    
    # Monthly summaries
    path('monthly/', hierarchical_views.MonthlySummariesListView.as_view(), name='monthly_list'),
    path('monthly/<int:summary_id>/', hierarchical_views.MonthlySummaryDetailView.as_view(), name='monthly_detail'),
    
    # Dashboard
    path('dashboard/', hierarchical_views.HierarchicalSummaryDashboardView.as_view(), name='dashboard'),
]
