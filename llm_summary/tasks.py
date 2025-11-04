"""
Celery tasks for hierarchical summarization
"""
from celery import shared_task
from django.utils import timezone
from datetime import timedelta
from .hierarchical_summarization import HierarchicalSummarizationService
import logging

logger = logging.getLogger(__name__)

@shared_task
def generate_weekly_summaries():
    """Generate weekly summaries for the past week for all users"""
    try:
        service = HierarchicalSummarizationService()
        
        # Get all users
        from django.contrib.auth import get_user_model
        User = get_user_model()
        users = User.objects.all()
        
        results = []
        for user in users:
            # Get last week's date range
            end_date = timezone.now().date()
            start_date = end_date - timedelta(days=7)
            
            weekly_summary = service.generate_weekly_summary(user, start_date, end_date)
            
            if weekly_summary:
                logger.info(f"✅ Generated weekly summary for user {user.id} from {start_date} to {end_date}")
                results.append(f"Weekly summary generated for user {user.id}")
            else:
                logger.warning(f"⚠️ No weekly summary generated for user {user.id} from {start_date} to {end_date}")
        
        if results:
            return f"Generated {len(results)} weekly summaries"
        else:
            return "No weekly summaries generated"
            
    except Exception as e:
        logger.error(f"❌ Error generating weekly summary: {e}")
        raise

@shared_task
def generate_biweekly_summaries():
    """Generate bi-weekly summaries when two weekly summaries are available for each user"""
    try:
        service = HierarchicalSummarizationService()
        
        # Get all users
        from django.contrib.auth import get_user_model
        User = get_user_model()
        users = User.objects.all()
        
        results = []
        for user in users:
            # Get the two most recent weekly summaries for this user
            from .hierarchical_models import WeeklySummary
            
            weekly_summaries = WeeklySummary.objects.filter(
                user=user,
                is_processed=True
            ).order_by('-start_date')[:2]
            
            if len(weekly_summaries) >= 2:
                biweekly_summary = service.generate_biweekly_summary(
                    user,
                    weekly_summaries[1],  # Older week
                    weekly_summaries[0]   # Newer week
                )
            
                if biweekly_summary:
                    logger.info(f"✅ Generated bi-weekly summary for user {user.id} from {biweekly_summary.start_date} to {biweekly_summary.end_date}")
                    results.append(f"Bi-weekly summary generated for user {user.id}")
                else:
                    logger.warning(f"⚠️ No bi-weekly summary generated for user {user.id}")
            else:
                logger.info(f"ℹ️ Not enough weekly summaries for user {user.id} for bi-weekly generation")
        
        if results:
            return f"Generated {len(results)} bi-weekly summaries"
        else:
            return "No bi-weekly summaries generated"
            
    except Exception as e:
        logger.error(f"❌ Error generating bi-weekly summary: {e}")
        raise

@shared_task
def generate_monthly_summaries():
    """Generate monthly summaries when two bi-weekly summaries are available for each user"""
    try:
        service = HierarchicalSummarizationService()
        
        # Get all users
        from django.contrib.auth import get_user_model
        User = get_user_model()
        users = User.objects.all()
        
        results = []
        for user in users:
            # Get the two most recent bi-weekly summaries for this user
            from .hierarchical_models import BiWeeklySummary
            
            biweekly_summaries = BiWeeklySummary.objects.filter(
                user=user,
                is_processed=True
            ).order_by('-start_date')[:2]
            
            if len(biweekly_summaries) >= 2:
                monthly_summary = service.generate_monthly_summary(
                    user,
                    biweekly_summaries[1],  # Older bi-weekly
                    biweekly_summaries[0]   # Newer bi-weekly
                )
            
                if monthly_summary:
                    logger.info(f"✅ Generated monthly summary for user {user.id} from {monthly_summary.start_date} to {monthly_summary.end_date}")
                    results.append(f"Monthly summary generated for user {user.id}")
                else:
                    logger.warning(f"⚠️ No monthly summary generated for user {user.id}")
            else:
                logger.info(f"ℹ️ Not enough bi-weekly summaries for user {user.id} for monthly generation")
        
        if results:
            return f"Generated {len(results)} monthly summaries"
        else:
            return "No monthly summaries generated"
            
    except Exception as e:
        logger.error(f"❌ Error generating monthly summary: {e}")
        raise

@shared_task
def auto_generate_hierarchical_summaries():
    """Automatically generate all hierarchical summaries for all users"""
    try:
        service = HierarchicalSummarizationService()
        
        # Get all users
        from django.contrib.auth import get_user_model
        User = get_user_model()
        users = User.objects.all()
        
        results = []
        for user in users:
            result = service.auto_generate_hierarchical_summaries(user)
            
            if result:
                logger.info(f"✅ Auto-generated hierarchical summaries for user {user.id}")
                results.append(f"Hierarchical summaries generated for user {user.id}")
            else:
                logger.warning(f"⚠️ No hierarchical summaries auto-generated for user {user.id}")
        
        if results:
            return f"Auto-generated hierarchical summaries for {len(results)} users"
        else:
            return "No hierarchical summaries auto-generated"
            
    except Exception as e:
        logger.error(f"❌ Error auto-generating hierarchical summaries: {e}")
        raise
