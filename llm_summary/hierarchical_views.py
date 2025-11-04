"""
API views for hierarchical meeting summaries
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.utils import timezone
from datetime import timedelta
from .hierarchical_models import WeeklySummary, BiWeeklySummary, MonthlySummary

class WeeklySummariesListView(APIView):
    """List all weekly summaries"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        summaries = WeeklySummary.objects.filter(
            user=request.user,
            is_processed=True
        ).order_by('-start_date')
        
        summary_data = []
        for summary in summaries:
            summary_dict = {
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'meeting_count': summary.meeting_count,
                'theme': summary.summary_data.get('week_theme', ''),
                'executive_summary': summary.summary_data.get('executive_summary', []),
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            }
            summary_data.append(summary_dict)
        
        return Response({
            'weekly_summaries': summary_data,
            'total_count': len(summary_data)
        })

class WeeklySummaryDetailView(APIView):
    """Get detailed weekly summary"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, summary_id):
        try:
            summary = WeeklySummary.objects.get(
                id=summary_id,
                user=request.user,
                is_processed=True
            )
            
            return Response({
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'meeting_count': summary.meeting_count,
                'summary_data': summary.summary_data,
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            })
        except WeeklySummary.DoesNotExist:
            return Response(
                {'error': 'Weekly summary not found'},
                status=status.HTTP_404_NOT_FOUND
            )

class BiWeeklySummariesListView(APIView):
    """List all bi-weekly summaries"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        summaries = BiWeeklySummary.objects.filter(
            user=request.user,
            is_processed=True
        ).order_by('-start_date')
        
        summary_data = []
        for summary in summaries:
            summary_dict = {
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'theme': summary.summary_data.get('period_theme', ''),
                'executive_summary': summary.summary_data.get('executive_summary', []),
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            }
            summary_data.append(summary_dict)
        
        return Response({
            'biweekly_summaries': summary_data,
            'total_count': len(summary_data)
        })

class BiWeeklySummaryDetailView(APIView):
    """Get detailed bi-weekly summary"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, summary_id):
        try:
            summary = BiWeeklySummary.objects.get(
                id=summary_id,
                user=request.user,
                is_processed=True
            )
            
            return Response({
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'summary_data': summary.summary_data,
                'week1_summary_id': summary.week1_summary.id,
                'week2_summary_id': summary.week2_summary.id,
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            })
        except BiWeeklySummary.DoesNotExist:
            return Response(
                {'error': 'Bi-weekly summary not found'},
                status=status.HTTP_404_NOT_FOUND
            )

class MonthlySummariesListView(APIView):
    """List all monthly summaries"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        summaries = MonthlySummary.objects.filter(
            user=request.user,
            is_processed=True
        ).order_by('-start_date')
        
        summary_data = []
        for summary in summaries:
            summary_dict = {
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'theme': summary.summary_data.get('month_theme', ''),
                'executive_summary': summary.summary_data.get('executive_summary', []),
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            }
            summary_data.append(summary_dict)
        
        return Response({
            'monthly_summaries': summary_data,
            'total_count': len(summary_data)
        })

class MonthlySummaryDetailView(APIView):
    """Get detailed monthly summary"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, summary_id):
        try:
            summary = MonthlySummary.objects.get(
                id=summary_id,
                user=request.user,
                is_processed=True
            )
            
            return Response({
                'id': summary.id,
                'start_date': summary.start_date,
                'end_date': summary.end_date,
                'summary_data': summary.summary_data,
                'first_biweekly_id': summary.first_biweekly.id,
                'second_biweekly_id': summary.second_biweekly.id,
                'created_at': summary.created_at,
                'is_processed': summary.is_processed
            })
        except MonthlySummary.DoesNotExist:
            return Response(
                {'error': 'Monthly summary not found'},
                status=status.HTTP_404_NOT_FOUND
            )

class HierarchicalSummaryDashboardView(APIView):
    """Dashboard view showing all hierarchical summaries"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        # Get recent summaries
        recent_weekly = WeeklySummary.objects.filter(
            is_processed=True
        ).order_by('-start_date')[:4]
        
        recent_biweekly = BiWeeklySummary.objects.filter(
            is_processed=True
        ).order_by('-start_date')[:2]
        
        recent_monthly = MonthlySummary.objects.filter(
            is_processed=True
        ).order_by('-start_date')[:1]
        
        # Format data
        weekly_data = []
        for summary in recent_weekly:
            weekly_data.append({
                'id': summary.id,
                'period': f"{summary.start_date} to {summary.end_date}",
                'theme': summary.summary_data.get('week_theme', ''),
                'meeting_count': summary.meeting_count,
                'created_at': summary.created_at
            })
        
        biweekly_data = []
        for summary in recent_biweekly:
            biweekly_data.append({
                'id': summary.id,
                'period': f"{summary.start_date} to {summary.end_date}",
                'theme': summary.summary_data.get('period_theme', ''),
                'created_at': summary.created_at
            })
        
        monthly_data = []
        for summary in recent_monthly:
            monthly_data.append({
                'id': summary.id,
                'period': f"{summary.start_date} to {summary.end_date}",
                'theme': summary.summary_data.get('month_theme', ''),
                'created_at': summary.created_at
            })
        
        return Response({
            'weekly_summaries': weekly_data,
            'biweekly_summaries': biweekly_data,
            'monthly_summaries': monthly_data,
            'totals': {
                'weekly_count': len(weekly_data),
                'biweekly_count': len(biweekly_data),
                'monthly_count': len(monthly_data)
            }
        })
