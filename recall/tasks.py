from celery import shared_task
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
import logging
import re
from typing import Optional

from .models import MeetingTranscript, DataRetentionLog, MeetingBot, WebhookLog

logger = logging.getLogger(__name__)


def extract_meeting_url(event) -> Optional[str]:
    """
    Extract meeting URL from a calendar event
    
    Args:
        event: Google Calendar event object
        
    Returns:
        Meeting URL if found, None otherwise
    """
    # Common meeting URL patterns
    url_patterns = [
        r'https://meet\.google\.com/[a-z-]+',
        r'https://[\w.-]*zoom\.us/j/\d+[^\s]*',
        r'https://teams\.microsoft\.com/l/meetup-join/[^?\s]+',
        r'https://\w+\.webex\.com/meet/\w+',
        r'https://\w+\.gotomeeting\.com/join/\d+',
        r'https://bluejeans\.com/\d+',
        r'https://whereby\.com/\w+',
    ]
    
    # Check various fields where meeting URLs might be stored
    text_fields = [
        event.get('description', ''),
        event.get('location', ''),
        event.get('summary', ''),
    ]
    
    # Check hangoutLink (Google Meet)
    hangout_link = event.get('hangoutLink')
    if hangout_link:
        return hangout_link
    
    # Check conferenceData
    conference_data = event.get('conferenceData', {})
    entry_points = conference_data.get('entryPoints', [])
    for entry_point in entry_points:
        if entry_point.get('entryPointType') == 'video':
            uri = entry_point.get('uri')
            if uri:
                return uri
    
    # Search for URLs in text fields
    for text in text_fields:
        if text:
            for pattern in url_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    return match.group(0)
    
    return None


def is_meeting_upcoming(event) -> bool:
    """
    Check if a meeting is upcoming (starts within the next 24 hours)
    
    Args:
        event: Google Calendar event object
        
    Returns:
        True if meeting is upcoming, False otherwise
    """
    try:
        start_info = event.get('start', {})
        start_time_str = start_info.get('dateTime') or start_info.get('date')
        
        if not start_time_str:
            return False
        
        # Parse the start time
        from dateutil import parser
        start_time = parser.parse(start_time_str)
        
        # Make timezone aware if needed
        if start_time.tzinfo is None:
            start_time = timezone.make_aware(start_time)
        
        now = timezone.now()
        time_until_meeting = start_time - now
        
        # Consider meetings upcoming if they start within 24 hours and are in the future
        return timedelta(0) < time_until_meeting <= timedelta(hours=24)
        
    except Exception as e:
        logger.warning(f"Error parsing meeting time: {str(e)}")
        return False


def process_calendar_event(user, integration, event) -> bool:
    """
    Process a single calendar event and create bot if needed
    
    Args:
        user: User object
        integration: CalendarIntegration object  
        event: Google Calendar event object
        
    Returns:
        True if event was processed successfully, False otherwise
    """
    try:
        # Skip if auto_record_meetings is disabled
        if not integration.auto_record_meetings:
            return False
        
        event_id = event.get('id')
        event_title = event.get('summary', 'Untitled Meeting')
        
        # Extract meeting URL first
        meeting_url = extract_meeting_url(event)
        if not meeting_url:
            logger.debug(f"No meeting URL found for event: {event_title}")
            return False
        
        # Check if we already have a bot for this event OR meeting URL
        existing_bot = MeetingBot.objects.filter(
            user=user,
            calendar_event_id=event_id
        ).first()
        
        if existing_bot:
            logger.info(f"🚫 Bot already exists for event {event_id} (Bot ID: {existing_bot.id})")
            return False
            
        # Also check by meeting URL to prevent duplicates
        existing_bot_by_url = MeetingBot.objects.filter(
            user=user,
            meeting_url=meeting_url,
            status__in=['created', 'joining', 'in_call', 'call_ended']
        ).first()
        
        if existing_bot_by_url:
            logger.info(f"🚫 Bot already exists for meeting URL: {meeting_url} (Bot ID: {existing_bot_by_url.id})")
            return False
        
        # Check if meeting is upcoming
        if not is_meeting_upcoming(event):
            logger.debug(f"Meeting not upcoming, skipping: {event_title}")
            return False
        
        # Create Recall.ai bot
        logger.info(f"Creating bot for upcoming meeting: {event_title}")
        
        from .services import RecallAIService
        recall_service = RecallAIService()
        
        # Get meeting start time for proper bot scheduling
        meeting_start_time = None
        if 'start' in event and 'dateTime' in event['start']:
            # Convert to ISO format for Recall.ai
            from datetime import datetime, timedelta
            import dateutil.parser
            
            # Debug: Log the raw event data
            logger.info(f"📅 Raw event start data: {event.get('start', {})}")
            
            start_dt = dateutil.parser.parse(event['start']['dateTime'])
            
            # Ensure timezone awareness
            if start_dt.tzinfo is None:
                start_dt = timezone.make_aware(start_dt)
            
            # Add 30 seconds buffer to ensure bot joins on time
            meeting_start_time = (start_dt + timedelta(seconds=30)).isoformat()
            logger.info(f"🕐 Meeting start time: {start_dt.isoformat()}")
            logger.info(f"🕐 Bot will join at: {meeting_start_time}")
            logger.info(f"🕐 Current time: {timezone.now().isoformat()}")
            
            # Calculate time until meeting
            time_until_meeting = (start_dt - timezone.now()).total_seconds()
            logger.info(f"⏱️ Time until meeting: {time_until_meeting:.1f} seconds")
            
            # Check if meeting time is in the past
            now = timezone.now()
            if start_dt < now:
                logger.warning(f"⚠️ Meeting time is in the past! Bot will join immediately.")
            else:
                time_until_meeting = start_dt - now
                logger.info(f"⏰ Meeting starts in: {time_until_meeting}")
                
        else:
            logger.warning("⚠️ No start time found - bot will join immediately!")
            logger.info(f"📅 Event keys available: {list(event.keys()) if event else 'No event data'}")
        
        # Convert to UTC format that Recall.ai expects (Z instead of +00:00)
        if meeting_start_time:
            # Parse the ISO string and convert to UTC format
            from dateutil import parser
            parsed_time = parser.parse(meeting_start_time)
            meeting_start_utc = parsed_time.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
        else:
            meeting_start_utc = None
        
        # Use minimal configuration that works with Recall.ai API
        bot_data = recall_service.create_bot(
            meeting_url=meeting_url,
            user_preferences=None,  # Don't override the default transcript config!
            join_at=meeting_start_utc
        )
        
        if bot_data:
            # Save bot to database
            meeting_bot = MeetingBot.objects.create(
                user=user,
                recall_bot_id=bot_data['id'],
                meeting_url=meeting_url,
                meeting_title=event_title,
                calendar_event_id=event_id,
                bot_config=bot_data,
                status='created'
            )
            
            logger.info(f"✅ Auto-created bot {bot_data['id']} for meeting: {event_title}")
            return True
        else:
            logger.warning(f"Failed to create bot for meeting: {event_title}")
            return False
            
    except Exception as e:
        logger.error(f"Error processing calendar event {event.get('id', 'unknown')}: {str(e)}")
        return False


@shared_task
def cleanup_expired_transcripts():
    """
    Celery task to clean up expired meeting transcripts
    Runs daily to maintain data retention policy
    """
    try:
        # Get expired transcripts
        expired_transcripts = MeetingTranscript.objects.filter(
            expires_at__lt=timezone.now()
        )
        
        count = expired_transcripts.count()
        
        if count > 0:
            # Delete expired transcripts
            deleted_transcripts = list(expired_transcripts.values('id', 'bot__meeting_title'))
            expired_transcripts.delete()
            
            # Log the cleanup operation
            DataRetentionLog.objects.create(
                operation_type='transcript_cleanup',
                records_deleted=count,
                details={
                    'deleted_transcripts': deleted_transcripts,
                    'retention_days': getattr(settings, 'DATA_RETENTION_DAYS', 30)
                }
            )
            
            logger.info(f"Cleaned up {count} expired transcripts")
        else:
            logger.info("No expired transcripts to clean up")
            
        return f"Cleaned up {count} expired transcripts"
        
    except Exception as e:
        logger.error(f"Error cleaning up expired transcripts: {str(e)}")
        raise


@shared_task
def cleanup_old_webhook_logs():
    """
    Celery task to clean up old webhook logs
    Keeps logs for 90 days
    """
    try:
        # Keep webhook logs for 90 days
        cutoff_date = timezone.now() - timedelta(days=90)
        
        old_logs = WebhookLog.objects.filter(created_at__lt=cutoff_date)
        count = old_logs.count()
        
        if count > 0:
            old_logs.delete()
            
            # Log the cleanup operation
            DataRetentionLog.objects.create(
                operation_type='webhook_log_cleanup',
                records_deleted=count,
                details={
                    'cutoff_date': cutoff_date.isoformat(),
                    'retention_days': 90
                }
            )
            
            logger.info(f"Cleaned up {count} old webhook logs")
        else:
            logger.info("No old webhook logs to clean up")
            
        return f"Cleaned up {count} old webhook logs"
        
    except Exception as e:
        logger.error(f"Error cleaning up old webhook logs: {str(e)}")
        raise


@shared_task
def cleanup_completed_bots():
    """
    Celery task to clean up completed meeting bots after 7 days
    """
    try:
        # Clean up completed bots after 7 days
        cutoff_date = timezone.now() - timedelta(days=7)
        
        completed_bots = MeetingBot.objects.filter(
            status__in=['done', 'error'],
            updated_at__lt=cutoff_date
        )
        
        count = completed_bots.count()
        
        if count > 0:
            # Get bot details before deletion
            bot_details = list(completed_bots.values('id', 'recall_bot_id', 'meeting_title', 'status'))
            completed_bots.delete()
            
            # Log the cleanup operation
            DataRetentionLog.objects.create(
                operation_type='completed_bot_cleanup',
                records_deleted=count,
                details={
                    'deleted_bots': bot_details,
                    'retention_days': 7
                }
            )
            
            logger.info(f"Cleaned up {count} completed meeting bots")
        else:
            logger.info("No completed meeting bots to clean up")
            
        return f"Cleaned up {count} completed meeting bots"
        
    except Exception as e:
        logger.error(f"Error cleaning up completed bots: {str(e)}")
        raise


@shared_task
def sync_calendar_events(user_id):
    """
    DEPRECATED: Use sync_calendar_events_with_change_detection instead
    This function is kept for backward compatibility but redirects to new system
    """
    logger.warning(f"⚠️ DEPRECATED: sync_calendar_events called for user {user_id}")
    logger.info(f"🔄 Redirecting to new sync_calendar_events_with_change_detection")
    
    # Redirect to new system
    return sync_calendar_events_with_change_detection(user_id, 'primary')


@shared_task
def process_webhook_queue():
    """
    Celery task to process unprocessed webhooks
    """
    try:
        from .services import RecallAIService
        
        # Get unprocessed webhooks
        unprocessed_webhooks = WebhookLog.objects.filter(
            processed=False,
            error_message=''
        ).order_by('created_at')[:50]  # Process in batches of 50
        
        processed_count = 0
        recall_service = RecallAIService()
        
        for webhook in unprocessed_webhooks:
            try:
                # Process the webhook based on its type
                if webhook.event_type == 'bot.status_change':
                    # Handle bot status change
                    bot_id = webhook.payload.get('bot_id')
                    if bot_id:
                        # Update bot status in database
                        try:
                            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
                            new_status = webhook.payload.get('data', {}).get('status')
                            if new_status:
                                bot.status = new_status
                                bot.save()
                        except MeetingBot.DoesNotExist:
                            pass
                
                elif webhook.event_type in ['transcript.ready', 'transcript.done']:
                    # Handle transcript ready with detailed speaker analysis
                    bot_id = webhook.payload.get('bot_id')
                    if bot_id:
                        try:
                            # Get the bot from database
                            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
                            
                            # Fetch comprehensive transcript data
                            transcript_data = recall_service.get_transcript(bot_id)
                            ai_summary = recall_service.get_ai_summary(bot_id)
                            action_items = recall_service.get_action_items(bot_id)
                            highlights = recall_service.get_meeting_highlights(bot_id)
                            speaker_analytics = recall_service.get_speaker_analytics(bot_id)
                            
                            if transcript_data:
                                from .models import MeetingTranscript
                                
                                # Extract transcript text properly
                                transcript_text = ''
                                parsed_transcript = None
                                participant_count = 0
                                participants = set()
                                
                                if isinstance(transcript_data, dict) and 'transcript' in transcript_data:
                                    transcript_json = transcript_data['transcript']
                                    if isinstance(transcript_json, str):
                                        try:
                                            import json
                                            parsed_transcript = json.loads(transcript_json)
                                        except json.JSONDecodeError:
                                            transcript_text = transcript_json
                                    else:
                                        parsed_transcript = transcript_json
                                
                                # Extract text from parsed structure
                                if parsed_transcript and isinstance(parsed_transcript, list):
                                    for item in parsed_transcript:
                                        if isinstance(item, dict) and 'participant' in item and 'words' in item:
                                            participant_info = item['participant']
                                            participant_name = participant_info.get('name', 'Unknown')
                                            participants.add(participant_name)
                                            
                                            words = item['words']
                                            for word in words:
                                                if isinstance(word, dict) and 'text' in word:
                                                    transcript_text += word['text'] + ' '
                                    
                                    participant_count = len(participants)
                                
                                # Create comprehensive transcript record
                                transcript = MeetingTranscript.objects.create(
                                    bot=bot,
                                    transcript_data=parsed_transcript if parsed_transcript else transcript_data,
                                    transcript_text=transcript_text.strip(),
                                    participant_count=participant_count,
                                    ai_summary=ai_summary,
                                    action_items=action_items,
                                    meeting_highlights=highlights,
                                    speaker_analytics=speaker_analytics,
                                    ai_processing_complete=True
                                )
                                
                                logger.info(f"✅ Stored detailed transcript for bot {bot_id}")
                                logger.info(f"   - Speakers: {len(speaker_analytics.get('speakers', []))} identified")
                                logger.info(f"   - Action items: {len(action_items) if action_items else 0}")
                                logger.info(f"   - Highlights: {len(highlights.get('highlights', [])) if highlights else 0}")
                                
                                # AUTOMATICALLY GENERATE LLM SUMMARY IN CELERY TASK TOO
                                logger.info(f"🤖 Starting automatic LLM summarization in Celery for bot {bot_id}")
                                try:
                                    from llm_summary.services import LLMSummaryService
                                    llm_service = LLMSummaryService()
                                    llm_summary = llm_service.create_meeting_summary(bot, transcript_text)
                                    
                                    if llm_summary.is_processed:
                                        logger.info(f"✅ Celery LLM summary generated for bot {bot_id}")
                                        logger.info(f"   - Summary: {llm_summary.summary_text[:100]}...")
                                    else:
                                        logger.warning(f"⚠️ Celery LLM summary failed for bot {bot_id}: {llm_summary.processing_error}")
                                except Exception as llm_error:
                                    logger.error(f"❌ Celery LLM summarization error for bot {bot_id}: {str(llm_error)}")
                                
                        except MeetingBot.DoesNotExist:
                            logger.warning(f"Bot {bot_id} not found in database")
                        except Exception as e:
                            logger.error(f"Error processing transcript for bot {bot_id}: {str(e)}")
                
                # Mark webhook as processed
                webhook.processed = True
                webhook.save()
                processed_count += 1
                
            except Exception as e:
                # Mark webhook with error
                webhook.error_message = str(e)
                webhook.save()
                logger.error(f"Error processing webhook {webhook.id}: {str(e)}")
        
        logger.info(f"Processed {processed_count} webhooks from queue")
        return f"Processed {processed_count} webhooks"
        
    except Exception as e:
        logger.error(f"Error processing webhook queue: {str(e)}")
        raise


@shared_task
def health_check_recall_service():
    """
    Celery task to perform health check on Recall.ai service
    """
    try:
        from .services import RecallAIService
        
        recall_service = RecallAIService()
        
        # Try to make a simple API call to check service health
        # This is a placeholder - implement based on actual Recall.ai API
        response = recall_service.get_bot_status('health_check_bot_id')
        
        if response is not None:
            logger.info("Recall.ai service health check passed")
            return "Recall.ai service is healthy"
        else:
            logger.warning("Recall.ai service health check failed")
            return "Recall.ai service health check failed"
            
    except Exception as e:
        logger.error(f"Error during Recall.ai health check: {str(e)}")
        return f"Health check error: {str(e)}"


@shared_task
def sync_all_user_calendars():
    """
    Celery task to sync calendar events for all users with active integrations
    This should run every 15-30 minutes to check for new meetings
    """
    try:
        from django.contrib.auth import get_user_model
        from .models import CalendarIntegration
        
        User = get_user_model()
        
        # Get all users with active calendar integrations AND valid Google tokens
        active_integrations = CalendarIntegration.objects.filter(
            is_active=True
        ).select_related('user')
        
        # Filter users who have valid Google tokens
        valid_users = []
        for integration in active_integrations:
            user = integration.user
            if hasattr(user, 'is_google_token_valid') and user.is_google_token_valid:
                valid_users.append(user.id)
            else:
                logger.debug(f"Skipping user {user.email} - no valid Google token")
        
        if not valid_users:
            logger.info("No users with active calendar integrations and valid Google tokens found")
            return "No users to sync"
        
        # Trigger sync for each valid user
        synced_users = 0
        for user_id in valid_users:
            try:
                # Use delay() to run sync_calendar_events_with_change_detection asynchronously
                sync_calendar_events_with_change_detection.delay(user_id, 'primary')
                synced_users += 1
            except Exception as e:
                logger.error(f"Error triggering sync for user {user_id}: {str(e)}")
                continue
        
        logger.info(f"Triggered calendar sync for {synced_users} users")
        return f"Triggered sync for {synced_users} users"
        
    except Exception as e:
        logger.error(f"Error in sync_all_user_calendars: {str(e)}")
        raise


@shared_task
def sync_calendar_events_with_change_detection(user_id, calendar_id='primary'):
    """
    Enhanced calendar sync with change detection and bot management
    
    Args:
        user_id: User ID
        calendar_id: Calendar ID to sync
    """
    try:
        from django.contrib.auth import get_user_model
        from .models import CalendarIntegration, CalendarEventTracker
        from .services import GoogleCalendarService
        from dateutil import parser
        
        User = get_user_model()
        user = User.objects.get(id=user_id)
        
        # Check if user has valid Google token
        if not (hasattr(user, 'is_google_token_valid') and user.is_google_token_valid):
            logger.warning(f"⚠️ User {user.email} has no valid Google token, skipping sync")
            return "No valid Google token"
        
        logger.info(f"🔄 Starting enhanced calendar sync for user {user.email}")
        
        # Get calendar integration
        integration = CalendarIntegration.objects.filter(
            user=user,
            calendar_id=calendar_id,
            is_active=True
        ).first()
        
        if not integration:
            logger.warning(f"No active calendar integration found for user {user.email}")
            return "No active calendar integration"
        
        # Initialize Google Calendar service
        calendar_service = GoogleCalendarService(user)
        
        # Get current events from Google Calendar
        events_data = calendar_service.get_calendar_events(calendar_id=calendar_id)
        if not events_data or 'items' not in events_data:
            logger.warning(f"No calendar events found for user {user.email}")
            return "No calendar events found"
        
        events = events_data['items']
        processed_events = 0
        bot_actions_taken = 0
        
        logger.info(f"📊 Found {len(events)} events to process")
        
        for event in events:
            try:
                event_id = event.get('id')
                if not event_id:
                    continue
                
                # Parse event details
                event_title = event.get('summary', 'Untitled Meeting')
                event_status = event.get('status', 'confirmed')
                event_updated = event.get('updated')
                event_etag = event.get('etag', '')
                
                # Parse event times
                start_info = event.get('start', {})
                end_info = event.get('end', {})
                
                start_time_str = start_info.get('dateTime') or start_info.get('date')
                end_time_str = end_info.get('dateTime') or end_info.get('date')
                
                if not start_time_str:
                    continue
                
                start_time = parser.parse(start_time_str)
                end_time = parser.parse(end_time_str) if end_time_str else start_time
                
                # Make timezone aware if needed
                if start_time.tzinfo is None:
                    start_time = timezone.make_aware(start_time)
                if end_time.tzinfo is None:
                    end_time = timezone.make_aware(end_time)
                
                last_updated = parser.parse(event_updated) if event_updated else timezone.now()
                if last_updated.tzinfo is None:
                    last_updated = timezone.make_aware(last_updated)
                
                # Extract meeting URL
                meeting_url = extract_meeting_url(event)
                
                # Get or create event tracker
                event_tracker, created = CalendarEventTracker.objects.get_or_create(
                    user=user,
                    google_event_id=event_id,
                    defaults={
                        'calendar_integration': integration,
                        'event_title': event_title,
                        'event_start_time': start_time,
                        'event_end_time': end_time,
                        'meeting_url': meeting_url or '',
                        'event_status': event_status,
                        'last_updated': last_updated,
                        'event_etag': event_etag
                    }
                )
                
                # Check if event has changed
                event_changed = False
                if not created:
                    # Compare key fields to detect changes
                    changes = []
                    if event_tracker.event_title != event_title:
                        changes.append(f"title: {event_tracker.event_title} -> {event_title}")
                        event_tracker.event_title = event_title
                        event_changed = True
                    
                    if event_tracker.event_start_time != start_time:
                        changes.append(f"start_time: {event_tracker.event_start_time} -> {start_time}")
                        event_tracker.event_start_time = start_time
                        event_changed = True
                        # Mark for rescheduling if bot exists
                        if event_tracker.meeting_bot:
                            event_tracker.bot_action_needed = 'reschedule'
                    
                    if event_tracker.event_status != event_status:
                        changes.append(f"status: {event_tracker.event_status} -> {event_status}")
                        event_tracker.event_status = event_status
                        event_changed = True
                        # Mark for cancellation if cancelled
                        if event_status == 'cancelled' and event_tracker.meeting_bot:
                            event_tracker.bot_action_needed = 'cancel'
                    
                    if event_tracker.meeting_url != (meeting_url or ''):
                        changes.append(f"meeting_url: {event_tracker.event_status} -> {meeting_url}")
                        event_tracker.meeting_url = meeting_url or ''
                        event_changed = True
                    
                    if event_changed:
                        logger.info(f"📝 Event changed: {event_title}")
                        for change in changes:
                            logger.info(f"   - {change}")
                        
                        event_tracker.last_updated = last_updated
                        event_tracker.event_etag = event_etag
                        event_tracker.save()
                
                # Handle bot actions
                action_needed = event_tracker.needs_bot_action()
                if action_needed:
                    logger.info(f"🤖 Bot action needed for event {event_title}: {action_needed}")
                    
                    if action_needed == 'cancel':
                        success = _cancel_meeting_bot(event_tracker)
                        if success:
                            bot_actions_taken += 1
                            # Clear action flag only on success
                            event_tracker.bot_action_needed = ''
                            event_tracker.save()
                    
                    elif action_needed == 'reschedule':
                        success = _reschedule_meeting_bot(event_tracker)
                        if success:
                            bot_actions_taken += 1
                            # Clear action flag only on success
                            event_tracker.bot_action_needed = ''
                            event_tracker.save()
                    
                    elif action_needed == 'create':
                        success = _create_meeting_bot(event_tracker, integration)
                        if success:
                            bot_actions_taken += 1
                            # Clear action flag only on success
                            event_tracker.bot_action_needed = ''
                            event_tracker.save()
                
                processed_events += 1
                
            except Exception as e:
                logger.error(f"Error processing event {event.get('id', 'unknown')}: {str(e)}")
                continue
        
        # 🧹 CLEANUP: Handle orphaned event trackers (events deleted from Google Calendar)
        logger.info(f"🧹 Checking for orphaned event trackers (deleted from Google Calendar)")
        
        # Get all event IDs that exist in Google Calendar
        google_event_ids = {event.get('id') for event in events if event.get('id')}
        
        # Find event trackers that no longer exist in Google Calendar
        # Include cancelled events that might have active bots
        orphaned_trackers = CalendarEventTracker.objects.filter(
            user=user
        ).exclude(
            google_event_id__in=google_event_ids
        ).filter(
            meeting_bot__status='created'  # Only care about events with active bots
        )
        
        orphaned_count = 0
        for orphaned_tracker in orphaned_trackers:
            logger.info(f"🧹 Found orphaned event: {orphaned_tracker.event_title} (deleted from Google Calendar)")
            
            # Mark as cancelled and cancel bot if exists
            orphaned_tracker.event_status = 'cancelled'
            orphaned_tracker.save()
            
            if orphaned_tracker.meeting_bot and orphaned_tracker.meeting_bot.status == 'created':
                logger.info(f"🚫 Cancelling bot for deleted event: {orphaned_tracker.event_title}")
                success = _cancel_meeting_bot(orphaned_tracker)
                if success:
                    bot_actions_taken += 1
                    orphaned_count += 1
        
        logger.info(f"✅ Enhanced calendar sync completed for {user.email}")
        logger.info(f"   - Processed events: {processed_events}")
        logger.info(f"   - Bot actions taken: {bot_actions_taken}")
        logger.info(f"   - Orphaned events cleaned: {orphaned_count}")
        
        return f"Processed {processed_events} events, {bot_actions_taken} bot actions, {orphaned_count} orphaned cleaned"
        
    except Exception as e:
        logger.error(f"Error in enhanced calendar sync for user {user_id}: {str(e)}")
        raise


@shared_task
def cleanup_expired_bots():
    """Clean up expired bots from the database (optional maintenance task)"""
    try:
        from datetime import timedelta
        from .models import MeetingBot
        
        # Delete expired bots older than 24 hours
        cutoff_time = timezone.now() - timedelta(hours=24)
        expired_bots = MeetingBot.objects.filter(
            status__in=['expired', 'cancelled'],
            updated_at__lt=cutoff_time
        )
        
        count = expired_bots.count()
        if count > 0:
            expired_bots.delete()
            logger.info(f"🧹 Cleaned up {count} expired/cancelled bots")
        else:
            logger.info("🧹 No expired bots to clean up")
            
        return f"Cleaned up {count} expired bots"
        
    except Exception as e:
        logger.error(f"Error cleaning up expired bots: {str(e)}")
        raise


def _cancel_meeting_bot(event_tracker):
    """Cancel a meeting bot for a cancelled event"""
    try:
        if not event_tracker.meeting_bot:
            return False
        
        bot = event_tracker.meeting_bot
        logger.info(f"🚫 Cancelling bot {bot.recall_bot_id} for cancelled event: {event_tracker.event_title}")
        
        # Stop the bot via Recall.ai API
        from .services import RecallAIService
        recall_service = RecallAIService()
        
        if bot.status not in ['done', 'error']:
            logger.info(f"🚫 Attempting to stop bot: {bot.recall_bot_id}")
            success = recall_service.stop_bot(bot.recall_bot_id)
            if success:
                bot.status = 'cancelled'
                bot.save()
                logger.info(f"✅ Successfully cancelled bot {bot.recall_bot_id}")
                return True
            else:
                # Check if bot no longer exists on Recall.ai (404 error)
                bot_status = recall_service.get_bot_status(bot.recall_bot_id)
                if bot_status is None:
                    logger.info(f"ℹ️ Bot {bot.recall_bot_id} no longer exists on Recall.ai - marking as expired")
                    bot.status = 'expired'
                    bot.save()
                    return True  # Success - bot is gone
                else:
                    logger.error(f"❌ CRITICAL: Failed to cancel bot {bot.recall_bot_id}")
                    logger.error(f"❌ Bot may still join the meeting!")
                    # Mark as cancelled in DB anyway, but log the failure
                    bot.status = 'cancel_failed'
                    bot.save()
                    return False
        else:
            logger.info(f"ℹ️ Bot {bot.recall_bot_id} already completed, no cancellation needed")
            return True
            
    except Exception as e:
        logger.error(f"Error cancelling bot for event {event_tracker.google_event_id}: {str(e)}")
        return False

def _reschedule_meeting_bot(event_tracker):
    """Reschedule a meeting bot for an updated event"""
    try:
        if not event_tracker.meeting_bot:
            return False
        
        bot = event_tracker.meeting_bot
        logger.info(f"🔄 Rescheduling bot {bot.recall_bot_id} for updated event: {event_tracker.event_title}")
        
        # For now, we'll cancel the old bot and create a new one
        # In the future, Recall.ai might support rescheduling directly
        
        from .services import RecallAIService
        recall_service = RecallAIService()
        
        # Cancel existing bot if it's not done yet
        if bot.status not in ['done', 'error']:
            logger.info(f"🚫 Attempting to stop old bot: {bot.recall_bot_id}")
            success = recall_service.stop_bot(bot.recall_bot_id)
            if success:
                bot.status = 'cancelled'
                bot.save()
                logger.info(f"✅ Successfully stopped old bot: {bot.recall_bot_id}")
            else:
                # Check if bot no longer exists on Recall.ai (404 error)
                bot_status = recall_service.get_bot_status(bot.recall_bot_id)
                if bot_status is None:
                    logger.info(f"ℹ️ Old bot {bot.recall_bot_id} no longer exists on Recall.ai - marking as expired")
                    bot.status = 'expired'
                    bot.save()
                else:
                    logger.error(f"❌ FAILED to stop old bot: {bot.recall_bot_id}")
                    logger.error("❌ This will cause duplicate bots in the meeting!")
                    # Don't create new bot if we can't stop the old one
                    return False
        
        # Create new bot with updated timing
        if event_tracker.has_meeting_url and event_tracker.is_upcoming:
            # Add 30 seconds buffer to ensure bot joins on time (consistent with main logic)
            from datetime import timedelta
            join_time = event_tracker.event_start_time + timedelta(seconds=30)
            
            logger.info(f"🕐 Rescheduled meeting start time: {event_tracker.event_start_time.isoformat()}")
            logger.info(f"🕐 Rescheduled bot will join at: {join_time.isoformat()}")
            
            # Convert to UTC format that Recall.ai expects (Z instead of +00:00)
            join_at_utc = join_time.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
            
            new_bot_data = recall_service.create_bot(
                meeting_url=event_tracker.meeting_url,
                user_preferences=None,
                join_at=join_at_utc
            )
            
            if new_bot_data:
                # Update the event tracker with new bot
                new_bot = MeetingBot.objects.create(
                    user=event_tracker.user,
                    recall_bot_id=new_bot_data['id'],
                    meeting_url=event_tracker.meeting_url,
                    meeting_title=event_tracker.event_title,
                    calendar_event_id=event_tracker.google_event_id,
                    bot_config=new_bot_data,
                    status='created'
                )
                
                event_tracker.meeting_bot = new_bot
                event_tracker.save()
                
                logger.info(f"✅ Successfully rescheduled bot: {bot.recall_bot_id} -> {new_bot.recall_bot_id}")
                return True
            else:
                logger.error(f"❌ Failed to create new bot for rescheduled event")
                return False
        else:
            logger.info(f"ℹ️ Event no longer needs bot (no meeting URL or not upcoming)")
            return True
            
    except Exception as e:
        logger.error(f"Error rescheduling bot for event {event_tracker.google_event_id}: {str(e)}")
        return False


def _create_meeting_bot(event_tracker, integration):
    """Create a new meeting bot for an event"""
    try:
        if not integration.auto_record_meetings:
            return False
        
        if not event_tracker.has_meeting_url or not event_tracker.is_upcoming:
            return False
        
        # Check if bot already exists for this meeting URL and user
        existing_bot = MeetingBot.objects.filter(
            user=event_tracker.user,
            meeting_url=event_tracker.meeting_url,
            status__in=['created', 'joining', 'in_call', 'call_ended']
        ).first()
        
        if existing_bot:
            logger.info(f"🚫 Bot already exists for meeting URL: {event_tracker.meeting_url} (Bot ID: {existing_bot.id})")
            return False
        
        # Also check if there's already a bot for this calendar event
        existing_bot_by_event = MeetingBot.objects.filter(
            user=event_tracker.user,
            calendar_event_id=event_tracker.google_event_id
        ).first()
        
        if existing_bot_by_event:
            logger.info(f"🚫 Bot already exists for calendar event: {event_tracker.google_event_id} (Bot ID: {existing_bot_by_event.id})")
            return False
        
        logger.info(f"🤖 Creating bot for new meeting event: {event_tracker.event_title}")
        
        from .services import RecallAIService
        recall_service = RecallAIService()
        
        # Add 30 seconds buffer to ensure bot joins on time
        from datetime import timedelta
        join_time = event_tracker.event_start_time + timedelta(seconds=30)
        
        logger.info(f"🕐 Meeting start time: {event_tracker.event_start_time.isoformat()}")
        logger.info(f"🕐 Bot will join at: {join_time.isoformat()}")
        
        # Calculate time until meeting
        time_until_meeting = (event_tracker.event_start_time - timezone.now()).total_seconds()
        logger.info(f"⏱️ Time until meeting: {time_until_meeting:.1f} seconds")
        
        # Convert to UTC format that Recall.ai expects (Z instead of +00:00)
        join_at_utc = join_time.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
        
        bot_data = recall_service.create_bot(
            meeting_url=event_tracker.meeting_url,
            user_preferences=None,
            join_at=join_at_utc
        )
        
        if bot_data:
            # Create bot record with UUID
            import uuid
            bot_uuid = None
            try:
                bot_uuid = uuid.UUID(bot_data['id'])
            except (ValueError, TypeError):
                logger.warning(f"Invalid UUID format for bot ID: {bot_data['id']}")
            
            meeting_bot = MeetingBot.objects.create(
                user=event_tracker.user,
                recall_bot_id=bot_data['id'],
                recall_bot_uuid=bot_uuid,
                meeting_url=event_tracker.meeting_url,
                meeting_title=event_tracker.event_title,
                calendar_event_id=event_tracker.google_event_id,
                bot_config=bot_data,
                status='created'
            )
            
            # Link to event tracker
            event_tracker.meeting_bot = meeting_bot
            event_tracker.save()
            
            logger.info(f"✅ Successfully created bot {bot_data['id']} for event: {event_tracker.event_title}")
            return True
        else:
            logger.error(f"❌ Failed to create bot for event: {event_tracker.event_title}")
            return False
            
    except Exception as e:
        logger.error(f"Error creating bot for event {event_tracker.google_event_id}: {str(e)}")
        return False


@shared_task  
def auto_create_calendar_integration(user_id):
    """
    Automatically create calendar integration when user connects Google Calendar
    
    Args:
        user_id: ID of the user who just connected their calendar
    """
    try:
        from django.contrib.auth import get_user_model
        from .models import CalendarIntegration
        from .services import GoogleCalendarService
        
        User = get_user_model()
        user = User.objects.get(id=user_id)
        
        # Create calendar integration if it doesn't exist
        integration, created = CalendarIntegration.objects.get_or_create(
            user=user,
            calendar_id='primary',
            defaults={
                'calendar_name': 'Primary Calendar',
                'is_active': True,
                'auto_record_meetings': True
            }
        )
        
        if created:
            logger.info(f"✅ Auto-created calendar integration for user {user.email}")
            
            # Set up Google Calendar webhook channel
            calendar_service = GoogleCalendarService(user)
            channel_info = calendar_service.create_webhook_channel('primary')
            
            if channel_info:
                logger.info(f"✅ Created Google Calendar webhook channel for user {user.email}")
            else:
                logger.warning(f"⚠️ Failed to create webhook channel for user {user.email}")
            
            # Immediately sync calendar events for this user using new system
            sync_calendar_events_with_change_detection.delay(user_id, 'primary')
            logger.info(f"🔄 Triggered initial calendar sync for user {user.email}")
            
            return f"Created integration and triggered sync for {user.email}"
        else:
            logger.info(f"Calendar integration already exists for user {user.email}")
            return f"Integration already exists for {user.email}"
            
    except Exception as e:
        logger.error(f"Error creating calendar integration for user {user_id}: {str(e)}")
        raise
