from django.shortcuts import render
from django.http import JsonResponse
from django.conf import settings
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator
from django.contrib.auth import authenticate, get_user_model
from rest_framework import generics, status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from drf_spectacular.utils import extend_schema
from drf_spectacular.openapi import OpenApiParameter
import json
import logging

from .models import (
    CalendarIntegration, MeetingBot, 
    MeetingTranscript, WebhookLog, DataRetentionLog
)
from .serializers import (
    UserSerializer, UserRegistrationSerializer, UserLoginSerializer,
    CalendarIntegrationSerializer, MeetingBotSerializer,
    MeetingTranscriptSerializer, WebhookLogSerializer, RecallWebhookSerializer,
    CalendarWebhookSerializer, BotCreateRequestSerializer, GoogleOAuthCallbackSerializer,
    UserPreferencesSerializer
)
from .services import GoogleCalendarService
from django.shortcuts import redirect
from django.urls import reverse
import urllib.parse

User = get_user_model()

logger = logging.getLogger(__name__)


class HealthCheckView(APIView):
    """Health check endpoint"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="health_check",
        description="Health check endpoint",
        responses={200: {'description': 'Health status'}}
    )
    def get(self, request):
        return Response({
            'status': 'healthy',
            'timestamp': timezone.now().isoformat(),
            'service': 'Tenex Recall Integration'
        })


@method_decorator(csrf_exempt, name='dispatch')
class RecallWebhookView(APIView):
    """Handle Recall.ai webhook events"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="recall_webhook",
        description="Handle Recall.ai webhook events",
        request=RecallWebhookSerializer,
        responses={200: {'description': 'Webhook processed successfully'}}
    )
    def get(self, request):
        """Handle GET requests (webhook verification)"""
        logger.info("🔍 GET request received - likely webhook verification")
        return Response({"status": "webhook endpoint active"}, status=200)
    
    def post(self, request):
        webhook_log = None
        try:
            logger.info("=" * 80)
            logger.info("🎯 RECALL WEBHOOK RECEIVED - DETAILED ANALYSIS")
            logger.info("=" * 80)
            logger.info(f"📥 Raw request data: {request.data}")
            logger.info(f"📥 Request headers: {dict(request.headers)}")
            logger.info(f"📥 Content-Type: {request.content_type}")
            logger.info(f"📥 Request method: {request.method}")
            
            # Step 1: Extract webhook data according to official Recall.ai format
            logger.info("🔍 STEP 1: Extracting webhook data...")
            # Format: {"event": "bot.joining_call", "data": {"data": {...}, "bot": {"id": "..."}}}
            event_type = request.data.get('event', 'bot.status_change')
            webhook_data = request.data.get('data', {})
            bot_data = webhook_data.get('bot', {})
            status_data = webhook_data.get('data', {})
            
            bot_id = bot_data.get('id')
            
            logger.info(f"📊 Event type extracted: '{event_type}'")
            logger.info(f"📊 Bot ID extracted: '{bot_id}'")
            logger.info(f"📊 Webhook data keys: {list(webhook_data.keys()) if webhook_data else 'No data'}")
            logger.info(f"📊 Bot data: {bot_data}")
            logger.info(f"📊 Status data: {status_data}")
            
            # Step 2: Validate extracted data
            logger.info("🔍 STEP 2: Validating extracted data...")
            if not bot_id:
                logger.error("❌ CRITICAL: No bot ID found in webhook!")
                logger.error(f"❌ Webhook data structure: {webhook_data}")
                logger.error(f"❌ Looking for alternative bot ID locations...")
                # Try alternative locations
                alt_bot_id = request.data.get('bot_id')
                if alt_bot_id:
                    bot_id = alt_bot_id
                    logger.info(f"✅ Found bot ID in alternative location: {bot_id}")
                else:
                    logger.error("❌ No bot ID found anywhere in webhook!")
            
            if not event_type or event_type == 'bot.status_change':
                logger.warning(f"⚠️ Generic or missing event type: {event_type}")
                logger.info("🔍 Checking for alternative event type locations...")
                alt_event = request.data.get('event_type')
                if alt_event:
                    event_type = alt_event
                    logger.info(f"✅ Found event type in alternative location: {event_type}")
                    
            logger.info(f"✅ Final extracted - Bot ID: '{bot_id}', Event: '{event_type}'")
            
            # Step 3: Database logging
            logger.info("🔍 STEP 3: Logging webhook to database...")
            try:
                # Make sure event_type is valid for our model
                valid_event_types = [choice[0] for choice in WebhookLog.EVENT_TYPES]
                logger.info(f"📊 Valid event types: {valid_event_types}")
                
                if event_type not in valid_event_types:
                    logger.warning(f"⚠️ Unknown event type '{event_type}', using 'bot.status_change'")
                    log_event_type = 'bot.status_change'
                else:
                    log_event_type = event_type
                    logger.info(f"✅ Event type '{event_type}' is valid")
                    
                webhook_log = WebhookLog.objects.create(
                    event_type=log_event_type,
                    payload=request.data
                )
                logger.info(f"✅ Webhook logged successfully with ID: {webhook_log.id}")
            except Exception as db_error:
                logger.error(f"❌ CRITICAL: Failed to create webhook log: {str(db_error)}")
                logger.error(f"❌ Error type: {type(db_error).__name__}")
                logger.error(f"❌ Error details: {db_error}")
                # Continue processing even if logging fails
            
            # Step 4: Event processing
            logger.info("🔍 STEP 4: Processing webhook event...")
            logger.info(f"🔄 Processing webhook: '{event_type}' for bot '{bot_id}'")
            
            # Process different event types according to official documentation
            if event_type.startswith('bot.'):
                logger.info(f"🤖 ROUTING: Bot event detected - {event_type}")
                try:
                    self._handle_bot_status_change(bot_id, status_data, event_type)
                    logger.info(f"✅ Bot status change handled successfully")
                except Exception as bot_error:
                    logger.error(f"❌ ERROR in bot status change: {str(bot_error)}")
                    logger.error(f"❌ Error type: {type(bot_error).__name__}")
                    raise
                    
            elif event_type == 'transcript.ready':
                logger.info("📝 ROUTING: Transcript ready event detected")
                try:
                    self._handle_transcript_ready(bot_id, status_data)
                    logger.info(f"✅ Transcript ready handled successfully")
                except Exception as transcript_error:
                    logger.error(f"❌ ERROR in transcript ready: {str(transcript_error)}")
                    logger.error(f"❌ Error type: {type(transcript_error).__name__}")
                    raise
                    
            elif event_type == 'transcript.done':
                logger.info("✅ ROUTING: Transcript done event detected")
                try:
                    self._handle_transcript_ready(bot_id, status_data)
                    logger.info(f"✅ Transcript done handled successfully")
                except Exception as transcript_error:
                    logger.error(f"❌ ERROR in transcript done: {str(transcript_error)}")
                    logger.error(f"❌ Error type: {type(transcript_error).__name__}")
                    raise
                    
            elif event_type == 'transcript.deleted':
                logger.info("🗑️ ROUTING: Transcript deleted event detected")
                try:
                    self._handle_transcript_deleted(bot_id, status_data)
                    logger.info(f"✅ Transcript deleted handled successfully")
                except Exception as delete_error:
                    logger.error(f"❌ ERROR in transcript deleted: {str(delete_error)}")
                    logger.error(f"❌ Error type: {type(delete_error).__name__}")
                    raise
                    
            elif event_type == 'transcript.processing':
                logger.info("⏳ ROUTING: Transcript processing event detected")
                logger.info("ℹ️ No special handling needed for processing events")
                
            elif event_type == 'transcript.failed':
                logger.error(f"❌ ROUTING: Transcript failed event detected")
                logger.error(f"❌ Transcript failed for bot {bot_id}: {status_data}")
                # Log the failure but don't crash
                
            elif event_type.endswith('.done'):
                logger.info(f"✅ ROUTING: Generic done event detected - {event_type}")
                logger.info("ℹ️ Recording/processing completion event - no special handling")
                
            elif event_type.endswith('.processing'):
                logger.info(f"⏳ ROUTING: Generic processing event detected - {event_type}")  
                logger.info("ℹ️ Processing event - no special handling")
                
            else:
                logger.warning(f"⚠️ ROUTING: Unhandled webhook event type: '{event_type}'")
                logger.warning(f"⚠️ Available handlers: bot.*, transcript.ready, transcript.done, transcript.deleted, transcript.processing, transcript.failed")
                logger.warning(f"⚠️ This event will be logged but not processed")
            
            # Step 5: Mark webhook as processed
            logger.info("🔍 STEP 5: Finalizing webhook processing...")
            if webhook_log:
                try:
                    webhook_log.processed = True
                    webhook_log.save()
                    logger.info(f"✅ Webhook {webhook_log.id} marked as processed")
                except Exception as save_error:
                    logger.error(f"❌ Failed to mark webhook as processed: {str(save_error)}")
            else:
                logger.warning("⚠️ No webhook log to mark as processed")
            
            logger.info("=" * 80)
            logger.info("🎉 WEBHOOK PROCESSING COMPLETED SUCCESSFULLY")
            logger.info(f"🎉 Event: {event_type} | Bot: {bot_id} | Status: SUCCESS")
            logger.info("=" * 80)
            
            return Response({
                'status': 'success', 
                'event_type': event_type, 
                'bot_id': bot_id,
                'processed': True,
                'timestamp': timezone.now().isoformat()
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            error_msg = f"Error processing Recall.ai webhook: {str(e)}"
            logger.error("=" * 80)
            logger.error("💥 CRITICAL WEBHOOK ERROR")
            logger.error("=" * 80)
            logger.error(f"💥 Error message: {error_msg}")
            logger.error(f"💥 Error type: {type(e).__name__}")
            logger.error(f"💥 Error details: {e}")
            logger.error(f"💥 Request data: {request.data}")
            
            # Import traceback for detailed error info
            import traceback
            logger.error(f"💥 Full traceback:")
            logger.error(traceback.format_exc())
            
            # Log error in webhook record if it exists
            if webhook_log:
                try:
                    webhook_log.error_message = error_msg
                    webhook_log.processed = False
                    webhook_log.save()
                    logger.info(f"📝 Error logged to webhook record {webhook_log.id}")
                except Exception as log_error:
                    logger.error(f"💥 Failed to log error to webhook record: {str(log_error)}")
            else:
                logger.error("💥 No webhook log available to store error")
            
            logger.error("=" * 80)
            logger.error("💥 WEBHOOK PROCESSING FAILED")
            logger.error("=" * 80)
            
            return Response({
                'error': str(e), 
                'error_type': type(e).__name__,
                'event_type': request.data.get('event', 'unknown'),
                'bot_id': request.data.get('data', {}).get('bot', {}).get('id', 'unknown'),
                'processed': False,
                'timestamp': timezone.now().isoformat()
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def _handle_bot_status_change(self, bot_id, status_data, event_type):
        """Handle bot status change events according to official Recall.ai format"""
        try:
            logger.info(f"🤖 Processing bot status change for {bot_id}")
            logger.info(f"🤖 Event: {event_type}")
            logger.info(f"🤖 Status data: {status_data}")
            
            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
            old_status = bot.status
            
            # Extract status from event type (e.g., bot.joining_call -> joining_call)
            new_status = event_type.replace('bot.', '') if event_type.startswith('bot.') else event_type
            
            # Map Recall.ai statuses to our internal statuses
            status_mapping = {
                'joining_call': 'joining',
                'in_waiting_room': 'in_waiting_room',
                'in_call_not_recording': 'in_call',
                'recording_permission_allowed': 'in_call',
                'recording_permission_denied': 'error',
                'in_call_recording': 'in_call',
                'call_ended': 'call_ended',
                'done': 'done',
                'fatal': 'error'
            }
            
            mapped_status = status_mapping.get(new_status, new_status)
            
            if mapped_status:
                bot.status = mapped_status
                bot.save()
                logger.info(f"✅ Updated bot {bot_id} status: {old_status} → {mapped_status} (from {event_type})")
                
                # Log special status changes
                if event_type == 'bot.in_call_recording':
                    logger.info(f"🎯 Bot {bot_id} successfully joined and is recording!")
                elif event_type == 'bot.call_ended':
                    logger.info(f"📞 Bot {bot_id} meeting ended - transcript should be ready soon")
                elif event_type in ['bot.fatal', 'bot.recording_permission_denied']:
                    logger.error(f"❌ Bot {bot_id} encountered an error: {status_data}")
            else:
                logger.warning(f"⚠️ Unknown event type for bot {bot_id}: {event_type}")
                
        except MeetingBot.DoesNotExist:
            logger.error(f"❌ Bot {bot_id} not found in database for status change")
        except Exception as e:
            logger.error(f"💥 Error in _handle_bot_status_change for bot {bot_id}: {str(e)}")
            logger.error(f"💥 Error type: {type(e).__name__}")
    
    def _handle_transcript_ready(self, bot_id, data):
        """Handle transcript ready events"""
        try:
            logger.info(f"📝 Processing transcript ready for bot {bot_id}")
            logger.info(f"📝 Webhook data keys: {list(data.keys()) if data else 'No data'}")
            
            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
            logger.info(f"✅ Found bot: {bot.meeting_title}")
            
            # Fetch the actual transcript from Recall.ai
            logger.info(f"🔍 Fetching transcript from Recall.ai...")
            from .services import RecallAIService
            recall_service = RecallAIService()
            
            transcript_data = recall_service.get_transcript(bot_id)
            
            if not transcript_data:
                logger.warning(f"⚠️ No transcript data available yet for bot {bot_id}")
                return
            
            logger.info(f"✅ Successfully fetched transcript from Recall.ai")
            
            # Extract transcript text
            transcript_text = ''
            if isinstance(transcript_data, dict):
                if 'transcript' in transcript_data:
                    transcript_text = transcript_data['transcript']
                elif 'text' in transcript_data:
                    transcript_text = transcript_data['text']
                # Handle structured transcript format
                elif isinstance(transcript_data, list):
                    # Extract text from structured format
                    for item in transcript_data:
                        if isinstance(item, dict) and 'words' in item:
                            words = item['words']
                            for word in words:
                                if isinstance(word, dict) and 'text' in word:
                                    transcript_text += word['text'] + ' '
            elif isinstance(transcript_data, str):
                transcript_text = transcript_data
            
            # If transcript_data is a JSON string, try to parse it
            if isinstance(transcript_data, str) and transcript_data.startswith('['):
                try:
                    import json
                    parsed_data = json.loads(transcript_data)
                    transcript_text = ''
                    for item in parsed_data:
                        if isinstance(item, dict) and 'words' in item:
                            words = item['words']
                            for word in words:
                                if isinstance(word, dict) and 'text' in word:
                                    transcript_text += word['text'] + ' '
                except json.JSONDecodeError:
                    transcript_text = transcript_data
            
            logger.info(f"📝 Extracted transcript text length: {len(transcript_text)} characters")
            
            # Create or update transcript
            transcript, created = MeetingTranscript.objects.get_or_create(
                bot=bot,
                defaults={
                    'transcript_data': transcript_data,
                    'transcript_text': transcript_text.strip(),
                    'meeting_duration': None,  # Will be calculated from transcript data
                    'participant_count': 0,    # Will be calculated from transcript data
                    'recording_url': ''
                }
            )
            
            if created:
                logger.info(f"✅ Created new transcript record for bot {bot_id}")
            else:
                # Update existing transcript
                transcript.transcript_data = transcript_data
                transcript.transcript_text = transcript_text.strip()
                transcript.save()
                logger.info(f"🔄 Updated existing transcript record for bot {bot_id}")
            
            logger.info(f"📊 Final transcript text length: {len(transcript.transcript_text)} characters")
            
            # Trigger AI processing if we have transcript text
            if transcript.transcript_text:
                logger.info(f"🧠 Starting AI processing for bot {bot_id}")
                self._process_ai_features(bot_id, transcript)
                
                # AUTOMATICALLY GENERATE LLM SUMMARY
                logger.info(f"🤖 Starting automatic LLM summarization for bot {bot_id}")
                
                # Use regular LLM service for ALL meetings (including Slack huddles)
                try:
                    from llm_summary.services import LLMSummaryService
                    llm_service = LLMSummaryService()
                    llm_summary = llm_service.create_meeting_summary(bot, transcript.transcript_text)
                    
                    if llm_summary.is_processed:
                        logger.info(f"✅ LLM summary generated for bot {bot_id}")
                        logger.info(f"   - Summary length: {len(llm_summary.summary_text)} characters")
                        logger.info(f"   - Meeting type: {'Slack Huddle' if bot.meeting_url == 'slack://huddle' else 'Regular Meeting'}")
                        logger.info(f"   - Participants: {len(llm_summary.participants)}")
                    else:
                        logger.warning(f"⚠️ LLM summary generation failed for bot {bot_id}: {llm_summary.processing_error}")
                except Exception as llm_error:
                    logger.error(f"❌ Error in LLM summarization for bot {bot_id}: {str(llm_error)}")
                    # Don't fail the whole webhook processing if LLM fails
                    
            else:
                logger.warning(f"⚠️ No transcript text to process for bot {bot_id}")
            
        except MeetingBot.DoesNotExist:
            logger.info(f"🔍 Bot {bot_id} not found in database, checking if it's a Slack huddle...")
            
            # Try to create a record for Slack huddle bots
            try:
                from .services import RecallAIService
                recall_service = RecallAIService()
                bot_data = recall_service.get_bot_status(bot_id)
                
                if bot_data and bot_data.get('slack_team'):
                    # This is a Slack huddle bot, create a record for it
                    from django.contrib.auth import get_user_model
                    User = get_user_model()
                    
                    # Get the first user (or you could determine user from Slack team)
                    user = User.objects.first()
                    
                    # Extract meeting title from metadata
                    recordings = bot_data.get('recordings', [])
                    meeting_title = f'Slack Huddle {bot_id[:8]}'
                    
                    if recordings:
                        meeting_metadata = recordings[0].get('media_shortcuts', {}).get('meeting_metadata', {}).get('data', {})
                        meeting_title = meeting_metadata.get('title', meeting_title)
                    
                    bot = MeetingBot.objects.create(
                        user=user,
                        recall_bot_id=bot_id,
                        meeting_url='slack://huddle',
                        meeting_title=meeting_title,
                        status='done'
                    )
                    logger.info(f"✅ Created new MeetingBot record for Slack huddle: {bot.id}")
                    
                    # Now process the transcript for this newly created bot
                    self._handle_transcript_ready(bot_id, data)
                    return
                else:
                    logger.error(f"❌ Bot {bot_id} not found and not a recognizable Slack huddle")
                    return
            except Exception as create_error:
                logger.error(f"❌ Failed to create Slack huddle bot record: {str(create_error)}")
                return
                
        except Exception as e:
            logger.error(f"💥 Error in _handle_transcript_ready for bot {bot_id}: {str(e)}")
            logger.error(f"💥 Error type: {type(e).__name__}")
            raise
    
    def _process_ai_features(self, bot_id, transcript):
        """Process AI features for the transcript"""
        try:
            logger.info(f"🧠 Starting AI feature processing for bot {bot_id}")
            from .services import RecallAIService
            recall_service = RecallAIService()
            
            # Get AI summary
            logger.info(f"📄 Fetching AI summary for bot {bot_id}")
            ai_summary = recall_service.get_ai_summary(bot_id)
            if ai_summary:
                transcript.ai_summary = ai_summary
                logger.info(f"✅ Retrieved AI summary for bot {bot_id}")
            else:
                logger.warning(f"⚠️ No AI summary available for bot {bot_id}")
            
            # Get action items
            logger.info(f"📋 Fetching action items for bot {bot_id}")
            action_items = recall_service.get_action_items(bot_id)
            if action_items:
                transcript.action_items = action_items
                logger.info(f"✅ Retrieved {len(action_items)} action items for bot {bot_id}")
            else:
                logger.warning(f"⚠️ No action items available for bot {bot_id}")
            
            # Get meeting highlights
            logger.info(f"✨ Fetching meeting highlights for bot {bot_id}")
            highlights = recall_service.get_meeting_highlights(bot_id)
            if highlights:
                transcript.meeting_highlights = highlights
                logger.info(f"✅ Retrieved meeting highlights for bot {bot_id}")
            else:
                logger.warning(f"⚠️ No meeting highlights available for bot {bot_id}")
            
            # Get speaker analytics
            logger.info(f"👥 Fetching speaker analytics for bot {bot_id}")
            speaker_analytics = recall_service.get_speaker_analytics(bot_id)
            if speaker_analytics:
                transcript.speaker_analytics = speaker_analytics
                logger.info(f"✅ Retrieved speaker analytics for bot {bot_id}")
            else:
                logger.warning(f"⚠️ No speaker analytics available for bot {bot_id}")
            
            # Mark AI processing as complete
            transcript.ai_processing_complete = True
            transcript.ai_processed_at = timezone.now()
            transcript.save()
            
            logger.info(f"🎉 AI processing completed successfully for bot {bot_id}")
            
        except Exception as e:
            error_msg = f"Error processing AI features for bot {bot_id}: {str(e)}"
            logger.error(f"💥 AI PROCESSING ERROR: {error_msg}")
            logger.error(f"💥 Error type: {type(e).__name__}")
            transcript.ai_processing_error = error_msg
            transcript.save()
            # Don't re-raise, just log the error
    
    def _handle_transcript_deleted(self, bot_id, data):
        """Handle transcript deleted events"""
        try:
            bot = MeetingBot.objects.get(recall_bot_id=bot_id)
            
            # Check if we have a transcript record
            if hasattr(bot, 'transcript'):
                logger.info(f"Transcript deleted for bot {bot_id} - cleaning up local record")
                # Optionally delete the local transcript record or mark it as deleted
                # For now, we'll just log it and keep the record for audit purposes
                bot.transcript.ai_processing_error = "Transcript deleted from Recall.ai"
                bot.transcript.save()
            else:
                logger.info(f"Transcript deleted for bot {bot_id} - no local record found")
                
        except MeetingBot.DoesNotExist:
            logger.warning(f"Bot {bot_id} not found in database for transcript deletion")
    
    def _parse_duration(self, duration_str):
        """Parse duration string to timedelta"""
        if not duration_str:
            return None
        try:
            # Parse format like "00:15:30" (HH:MM:SS)
            from datetime import timedelta
            parts = duration_str.split(':')
            if len(parts) == 3:
                hours, minutes, seconds = map(int, parts)
                return timedelta(hours=hours, minutes=minutes, seconds=seconds)
            return None
        except (ValueError, AttributeError):
            return None


@method_decorator(csrf_exempt, name='dispatch')
class CalendarWebhookView(APIView):
    """Handle Google Calendar webhook events for event updates"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="calendar_webhook",
        description="Handle Google Calendar webhook events for event updates",
        request=CalendarWebhookSerializer,
        responses={200: {'description': 'Webhook processed successfully'}}
    )
    def post(self, request):
        webhook_log = None
        try:
            logger.info("=" * 80)
            logger.info("📅 GOOGLE CALENDAR WEBHOOK RECEIVED")
            logger.info("=" * 80)
            logger.info(f"📥 Headers: {dict(request.headers)}")
            logger.info(f"📥 Request data: {request.data}")
            logger.info(f"📥 Content-Type: {request.content_type}")
            
            # Google Calendar sends webhook notifications as headers, not body
            # Extract webhook information from headers
            channel_id = request.headers.get('X-Goog-Channel-ID')
            channel_token = request.headers.get('X-Goog-Channel-Token')
            resource_id = request.headers.get('X-Goog-Resource-ID')
            resource_uri = request.headers.get('X-Goog-Resource-URI')
            resource_state = request.headers.get('X-Goog-Resource-State', 'sync')
            
            logger.info(f"📊 Channel ID: {channel_id}")
            logger.info(f"📊 Resource ID: {resource_id}")
            logger.info(f"📊 Resource State: {resource_state}")
            logger.info(f"📊 Resource URI: {resource_uri}")
            
            # Determine event type based on resource state
            event_type_mapping = {
                'sync': 'calendar.channel.sync',
                'exists': 'calendar.event.updated', 
                'not_exists': 'calendar.event.deleted'
            }
            
            event_type = event_type_mapping.get(resource_state, 'calendar.sync')
            
            # Create webhook log
            webhook_log = WebhookLog.objects.create(
                event_type=event_type,
                payload={
                    'headers': dict(request.headers),
                    'body': request.data,
                    'channel_id': channel_id,
                    'resource_id': resource_id,
                    'resource_uri': resource_uri,
                    'resource_state': resource_state
                }
            )
            
            logger.info(f"✅ Webhook logged with ID: {webhook_log.id}")
            
            # Handle different types of calendar notifications
            if resource_state == 'sync':
                logger.info("🔄 Handling calendar sync notification")
                self._handle_calendar_sync(channel_id, resource_id)
                
            elif resource_state in ['exists', 'not_exists']:
                logger.info(f"📝 Handling calendar event change: {resource_state}")
                self._handle_calendar_event_change(channel_id, resource_id, resource_uri, resource_state)
            
            else:
                logger.warning(f"⚠️ Unknown resource state: {resource_state}")
            
            # Mark webhook as processed
            webhook_log.processed = True
            webhook_log.save()
            
            logger.info("=" * 80)
            logger.info("🎉 CALENDAR WEBHOOK PROCESSING COMPLETED")
            logger.info("=" * 80)
            
            return Response({
                'status': 'success',
                'event_type': event_type,
                'resource_state': resource_state,
                'processed': True,
                'timestamp': timezone.now().isoformat()
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            error_msg = f"Error processing Google Calendar webhook: {str(e)}"
            logger.error("=" * 80)
            logger.error("💥 CALENDAR WEBHOOK ERROR")
            logger.error("=" * 80)
            logger.error(f"💥 Error: {error_msg}")
            logger.error(f"💥 Error type: {type(e).__name__}")
            
            import traceback
            logger.error(f"💥 Full traceback:")
            logger.error(traceback.format_exc())
            
            if webhook_log:
                webhook_log.error_message = error_msg
                webhook_log.processed = False
                webhook_log.save()
            
            logger.error("=" * 80)
            
            return Response({
                'error': str(e),
                'error_type': type(e).__name__,
                'processed': False,
                'timestamp': timezone.now().isoformat()
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def _handle_calendar_sync(self, channel_id, resource_id):
        """Handle calendar sync notification (initial setup)"""
        try:
            logger.info(f"🔄 Processing calendar sync for channel {channel_id}")
            # This is typically sent when webhook channel is first established
            # We can use this to confirm the webhook is working
            logger.info("✅ Calendar webhook channel is active and receiving notifications")
            
        except Exception as e:
            logger.error(f"Error handling calendar sync: {str(e)}")
    
    def _handle_calendar_event_change(self, channel_id, resource_id, resource_uri, resource_state):
        """Handle calendar event changes (created, updated, deleted)"""
        try:
            logger.info(f"📝 Processing calendar event change: {resource_state}")
            
            # Extract calendar ID from resource URI if possible
            calendar_id = 'primary'  # Default fallback
            if resource_uri:
                # URI format: https://www.googleapis.com/calendar/v3/calendars/{calendarId}/events?alt=json&...
                import re
                match = re.search(r'/calendars/([^/]+)/events', resource_uri)
                if match:
                    calendar_id = match.group(1)
                    if calendar_id != 'primary':
                        calendar_id = calendar_id.replace('%40', '@')  # URL decode
            
            logger.info(f"📊 Extracted calendar ID: {calendar_id}")
            
            # Find the user associated with this webhook channel
            user = self._find_user_for_channel(channel_id, calendar_id)
            if not user:
                logger.warning(f"⚠️ No user found for webhook channel {channel_id}")
                return
            
            logger.info(f"👤 Found user: {user.email}")
            
            # Trigger calendar sync for this user to detect changes immediately
            logger.info(f"🔄 Triggering IMMEDIATE calendar sync for user {user.email}")
            from .tasks import sync_calendar_events_with_change_detection
            
            # Execute synchronously for immediate bot creation when webhook is received
            logger.info(f"⚡ Running sync directly for instant bot creation...")
            result = sync_calendar_events_with_change_detection(user.id, calendar_id)
            logger.info(f"✅ Immediate sync completed: {result}")
            
        except Exception as e:
            logger.error(f"Error handling calendar event change: {str(e)}")
            raise
    
    def _find_user_for_channel(self, channel_id, calendar_id):
        """Find user associated with a webhook channel"""
        try:
            # Extract user ID from channel ID format: tenex-calendar-{user_id}-{random}
            if channel_id and channel_id.startswith('tenex-calendar-'):
                parts = channel_id.split('-')
                if len(parts) >= 3:
                    try:
                        user_id = int(parts[2])
                        from django.contrib.auth import get_user_model
                        User = get_user_model()
                        return User.objects.get(id=user_id)
                    except (ValueError, User.DoesNotExist):
                        pass
            
            # Fallback: find user with calendar integration for this calendar
            from .models import CalendarIntegration
            integration = CalendarIntegration.objects.filter(
                calendar_id=calendar_id,
                is_active=True
            ).first()
            
            if integration:
                return integration.user
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding user for channel {channel_id}: {str(e)}")
            return None


class UserRegistrationView(APIView):
    """User registration endpoint"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="user_register",
        description="Register a new user with email and password",
        request=UserRegistrationSerializer,
        responses={201: UserSerializer}
    )
    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            # Create JWT tokens
            refresh = RefreshToken.for_user(user)
            return Response({
                'user': UserSerializer(user).data,
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'message': 'User created successfully'
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserLoginView(APIView):
    """User login endpoint"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="user_login",
        description="Login user with email and password",
        request=UserLoginSerializer,
        responses={200: {'description': 'Login successful'}}
    )
    def post(self, request):
        serializer = UserLoginSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data['email']
            password = serializer.validated_data['password']
            
            user = authenticate(request, username=email, password=password)
            if user:
                refresh = RefreshToken.for_user(user)
                return Response({
                    'user': UserSerializer(user).data,
                    'access': str(refresh.access_token),
                    'refresh': str(refresh),
                    'message': 'Login successful'
                })
            else:
                return Response({
                    'error': 'Invalid email or password'
                }, status=status.HTTP_401_UNAUTHORIZED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserLogoutView(APIView):
    """User logout endpoint"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="user_logout",
        description="Logout user and invalidate token",
        responses={200: {'description': 'Logout successful'}}
    )
    def post(self, request):
        try:
            # For JWT, we can't really "delete" the token server-side
            # The token will expire naturally based on ACCESS_TOKEN_LIFETIME
            # In production, you might want to implement a blacklist
            return Response({'message': 'Logout successful'})
        except:
            return Response({'message': 'Logout successful'})


class UserProfileView(generics.RetrieveUpdateAPIView):
    """User profile management"""
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="get_user_profile",
        description="Get current user profile",
        responses={200: UserSerializer}
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
    
    @extend_schema(
        operation_id="update_user_profile",
        description="Update current user profile",
        request=UserSerializer,
        responses={200: UserSerializer}
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)
    
    def get_object(self):
        return self.request.user


class MeetingBotListView(generics.ListCreateAPIView):
    """List and create meeting bots"""
    serializer_class = MeetingBotSerializer
    permission_classes = [permissions.IsAuthenticated]  # Explicitly require auth
    
    @extend_schema(
        operation_id="list_bots",
        description="List user's meeting bots",
        responses={200: MeetingBotSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
    
    @extend_schema(
        operation_id="create_bot",
        description="Create a new meeting bot",
        request=BotCreateRequestSerializer,
        responses={201: MeetingBotSerializer}
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)
    
    def get_queryset(self):
        # Filter out expired bots (bots that no longer exist on Recall.ai)
        return MeetingBot.objects.filter(
            user=self.request.user
        ).exclude(
            status__in=['expired', 'cancelled']
        ).order_by('-created_at')
    
    def perform_create(self, serializer):
        # Check if bot already exists for this meeting URL and user
        meeting_url = serializer.validated_data.get('meeting_url')
        existing_bot = MeetingBot.objects.filter(
            user=self.request.user,
            meeting_url=meeting_url,
            status__in=['created', 'joining', 'in_call', 'call_ended']
        ).first()
        
        if existing_bot:
            logger.info(f"Bot already exists for meeting URL: {meeting_url}")
            # Return the existing bot instead of creating a new one
            return existing_bot
        
        # Create actual Recall.ai bot
        from .services import RecallAIService
        
        recall_service = RecallAIService()
        user_preferences = self.request.user.recall_ai_preferences
        
        # Create bot via Recall.ai API
        bot_response = recall_service.create_bot(meeting_url, user_preferences)
        
        if bot_response:
            # Save with real Recall.ai bot ID and UUID
            import uuid
            bot_uuid = None
            try:
                bot_uuid = uuid.UUID(bot_response.get('id'))
            except (ValueError, TypeError):
                logger.warning(f"Invalid UUID format for bot ID: {bot_response.get('id')}")
            
            serializer.save(
                user=self.request.user, 
                recall_bot_id=bot_response.get('id'),
                recall_bot_uuid=bot_uuid,
                status='created'
            )
            logger.info(f"Created Recall.ai bot {bot_response.get('id')} (UUID: {bot_uuid}) for user {self.request.user.email}")
        else:
            # Fallback to placeholder if Recall.ai fails
            import time
            bot_id = f"bot_{int(time.time())}"
            serializer.save(
                user=self.request.user, 
                recall_bot_id=bot_id,
                status='error'
            )
            logger.error(f"Failed to create Recall.ai bot, using placeholder {bot_id}")


class BotStatusView(APIView):
    """Get detailed status of a specific bot"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_status",
        description="Get detailed status of a meeting bot",
        responses={200: {'description': 'Bot status information'}}
    )
    def get(self, request, bot_id):
        try:
            # Get bot from database using recall_bot_id (UUID)
            bot = MeetingBot.objects.get(recall_bot_id=bot_id, user=request.user)
            
            # Get live status from Recall.ai
            from .services import RecallAIService
            recall_service = RecallAIService()
            live_status = recall_service.get_bot_status(bot.recall_bot_id)
            
            # Check for transcript (OneToOne relationship)
            transcript = getattr(bot, 'transcript', None)
            
            transcript_data = None
            if transcript:
                transcript_data = {
                    'id': transcript.id,
                    'transcript_text': transcript.transcript_text[:200] + '...' if len(transcript.transcript_text) > 200 else transcript.transcript_text,
                    'participant_count': transcript.participant_count,
                    'meeting_duration': str(transcript.meeting_duration) if transcript.meeting_duration else None,
                    'created_at': transcript.created_at,
                    # AI-generated content
                    'ai_summary': transcript.ai_summary,
                    'action_items': transcript.action_items,
                    'key_points': transcript.key_points,
                    'meeting_highlights': transcript.meeting_highlights,
                    'speaker_analytics': transcript.speaker_analytics,
                    'sentiment_analysis': transcript.sentiment_analysis,
                    'decisions_made': transcript.decisions_made,
                    'questions_asked': transcript.questions_asked,
                    'ai_processing_complete': transcript.ai_processing_complete,
                    'ai_processing_error': transcript.ai_processing_error,
                    'ai_processed_at': transcript.ai_processed_at
                }
            
            return Response({
                'bot_info': {
                    'id': bot.id,
                    'recall_bot_id': bot.recall_bot_id,
                    'recall_bot_uuid': str(bot.recall_bot_uuid) if bot.recall_bot_uuid else None,
                    'meeting_url': bot.meeting_url,
                    'meeting_title': bot.meeting_title,
                    'status': bot.status,
                    'created_at': bot.created_at,
                    'updated_at': bot.updated_at
                },
                'live_status': live_status,
                'transcript': transcript_data
            })
            
        except MeetingBot.DoesNotExist:
            return Response(
                {'error': 'Bot not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f"Error getting bot status: {str(e)}")
            return Response(
                {'error': f'Failed to get bot status: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BotByUUIDView(APIView):
    """Get bot details by UUID"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_by_uuid",
        summary="Get bot details by UUID",
        description="Retrieve detailed information about a meeting bot using its UUID. This is useful when you have the Recall.ai bot UUID and need to get the bot's status, transcript, and other details.",
        tags=["Meeting Bots"],
        responses={
            200: {
                'description': 'Bot details retrieved successfully',
                'content': {
                    'application/json': {
                        'example': {
                            'bot_info': {
                                'id': 1,
                                'recall_bot_id': '165a7fb7-866f-421b-b0e8-ae54d09f907e',
                                'recall_bot_uuid': '165a7fb7-866f-421b-b0e8-ae54d09f907e',
                                'meeting_url': 'https://meet.google.com/abc-def-ghi',
                                'meeting_title': 'Team Meeting',
                                'status': 'done',
                                'created_at': '2025-09-25T10:00:00Z',
                                'updated_at': '2025-09-25T11:30:00Z'
                            },
                            'live_status': {
                                'status': 'done',
                                'recording_url': 'https://recall.ai/recordings/...'
                            },
                            'transcript': {
                                'id': 1,
                                'transcript_text': 'Meeting transcript...',
                                'participant_count': 3,
                                'meeting_duration': '01:30:00'
                            }
                        }
                    }
                }
            },
            404: {'description': 'Bot not found with the provided UUID'},
            400: {'description': 'Invalid UUID format - UUID must be a valid UUID string'},
            401: {'description': 'Authentication required'}
        }
    )
    def get(self, request, bot_uuid):
        try:
            import uuid
            # Convert string UUID to UUID object
            if isinstance(bot_uuid, str):
                bot_uuid = uuid.UUID(bot_uuid)
            
            # Get bot by UUID
            bot = MeetingBot.objects.get(recall_bot_uuid=bot_uuid, user=request.user)
            
            # Get live status from Recall.ai
            from .services import RecallAIService
            recall_service = RecallAIService()
            live_status = recall_service.get_bot_status(bot.recall_bot_id)
            
            # Get transcript data if available
            transcript_data = None
            if hasattr(bot, 'transcript') and bot.transcript:
                transcript = bot.transcript
                transcript_data = {
                    'id': transcript.id,
                    'transcript_text': transcript.transcript_text[:200] + '...' if len(transcript.transcript_text) > 200 else transcript.transcript_text,
                    'participant_count': transcript.participant_count,
                    'meeting_duration': str(transcript.meeting_duration) if transcript.meeting_duration else None,
                    'created_at': transcript.created_at,
                    'ai_summary': transcript.ai_summary,
                    'action_items': transcript.action_items,
                    'key_points': transcript.key_points,
                    'meeting_highlights': transcript.meeting_highlights,
                    'speaker_analytics': transcript.speaker_analytics,
                    'sentiment_analysis': transcript.sentiment_analysis,
                    'decisions_made': transcript.decisions_made,
                    'questions_asked': transcript.questions_asked,
                    'ai_processing_complete': transcript.ai_processing_complete,
                    'ai_processing_error': transcript.ai_processing_error,
                    'ai_processed_at': transcript.ai_processed_at
                }
            
            return Response({
                'bot_info': {
                    'id': bot.id,
                    'recall_bot_id': bot.recall_bot_id,
                    'recall_bot_uuid': str(bot.recall_bot_uuid) if bot.recall_bot_uuid else None,
                    'meeting_url': bot.meeting_url,
                    'meeting_title': bot.meeting_title,
                    'status': bot.status,
                    'created_at': bot.created_at,
                    'updated_at': bot.updated_at
                },
                'live_status': live_status,
                'transcript': transcript_data
            })
            
        except MeetingBot.DoesNotExist:
            return Response(
                {'error': 'Bot not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except ValueError:
            return Response(
                {'error': 'Invalid UUID format'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            logger.error(f"Error getting bot by UUID: {str(e)}")
            return Response(
                {'error': f'Failed to get bot: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BotDeleteView(APIView):
    """
    🚫 DELETE/KILL a specific bot immediately
    """
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="delete_bot",
        description="Delete/cancel a meeting bot immediately",
        responses={
            200: {'description': 'Bot successfully cancelled'},
            206: {'description': 'Bot marked as expired (partial success)'},
            404: {'description': 'Bot not found'},
            500: {'description': 'Internal server error'}
        }
    )
    def delete(self, request, bot_id):
        try:
            # Get bot from our database
            bot = MeetingBot.objects.get(
                recall_bot_id=bot_id,
                user=request.user
            )
            
            logger.info(f"🚫 User {request.user.email} requested to delete bot: {bot_id}")
            
            # Stop the bot via Recall.ai API
            from .services import RecallAIService
            recall_service = RecallAIService()
            
            success = recall_service.stop_bot(str(bot_id))
            
            if success:
                # Update bot status in our database
                bot.status = 'cancelled'
                bot.save()
                
                logger.info(f"✅ Successfully deleted/cancelled bot: {bot_id}")
                
                return Response({
                    'success': True,
                    'message': f'Bot {bot_id} has been successfully cancelled',
                    'bot_id': str(bot.recall_bot_id),
                    'status': 'cancelled'
                })
            else:
                # Failed to stop on Recall.ai, but mark as expired in our DB
                bot.status = 'expired'
                bot.save()
                
                logger.warning(f"⚠️ Failed to delete bot {bot_id} on Recall.ai, marked as expired")
                
                return Response({
                    'success': False,
                    'message': f'Failed to cancel bot {bot_id} on Recall.ai, but marked as expired in our system',
                    'bot_id': str(bot.recall_bot_id),
                    'status': 'expired'
                }, status=status.HTTP_206_PARTIAL_CONTENT)
                
        except MeetingBot.DoesNotExist:
            return Response(
                {'error': 'Bot not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f"Error deleting bot {bot_id}: {str(e)}")
            return Response(
                {'error': 'Internal server error'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BotAISummaryView(APIView):
    """Get AI summary for a specific bot"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_ai_summary",
        description="Get AI-generated summary for a meeting bot",
        responses={200: {'description': 'AI summary data'}}
    )
    def get(self, request, bot_id):
        try:
            bot = MeetingBot.objects.get(recall_bot_id=bot_id, user=request.user)
            transcript = getattr(bot, 'transcript', None)
            
            if not transcript:
                return Response({'error': 'No transcript available'}, status=status.HTTP_404_NOT_FOUND)
            
            return Response({
                'bot_id': bot.id,
                'meeting_title': bot.meeting_title,
                'ai_summary': transcript.ai_summary,
                'key_points': transcript.key_points,
                'decisions_made': transcript.decisions_made,
                'ai_processing_complete': transcript.ai_processing_complete,
                'ai_processed_at': transcript.ai_processed_at
            })
            
        except MeetingBot.DoesNotExist:
            return Response({'error': 'Bot not found'}, status=status.HTTP_404_NOT_FOUND)


class BotActionItemsView(APIView):
    """Get action items for a specific bot"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_action_items",
        description="Get extracted action items for a meeting bot",
        responses={200: {'description': 'Action items data'}}
    )
    def get(self, request, bot_id):
        try:
            bot = MeetingBot.objects.get(recall_bot_id=bot_id, user=request.user)
            transcript = getattr(bot, 'transcript', None)
            
            if not transcript:
                return Response({'error': 'No transcript available'}, status=status.HTTP_404_NOT_FOUND)
            
            action_items = transcript.action_items or []
            
            return Response({
                'bot_id': bot.id,
                'meeting_title': bot.meeting_title,
                'action_items': action_items,
                'total_count': len(action_items),
                'ai_processing_complete': transcript.ai_processing_complete
            })
            
        except MeetingBot.DoesNotExist:
            return Response({'error': 'Bot not found'}, status=status.HTTP_404_NOT_FOUND)


class BotHighlightsView(APIView):
    """Get meeting highlights for a specific bot"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_highlights",
        description="Get meeting highlights and analytics for a bot",
        responses={200: {'description': 'Meeting highlights data'}}
    )
    def get(self, request, bot_id):
        try:
            bot = MeetingBot.objects.get(recall_bot_id=bot_id, user=request.user)
            transcript = getattr(bot, 'transcript', None)
            
            if not transcript:
                return Response({'error': 'No transcript available'}, status=status.HTTP_404_NOT_FOUND)
            
            return Response({
                'bot_id': bot.id,
                'meeting_title': bot.meeting_title,
                'meeting_highlights': transcript.meeting_highlights,
                'speaker_analytics': transcript.speaker_analytics,
                'sentiment_analysis': transcript.sentiment_analysis,
                'questions_asked': transcript.questions_asked,
                'participant_count': transcript.participant_count,
                'meeting_duration': str(transcript.meeting_duration) if transcript.meeting_duration else None,
                'ai_processing_complete': transcript.ai_processing_complete
            })
            
        except MeetingBot.DoesNotExist:
            return Response({'error': 'Bot not found'}, status=status.HTTP_404_NOT_FOUND)


class BotTranscriptView(APIView):
    """Get full transcript for a specific bot"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="bot_transcript",
        description="Get full transcript text for a meeting bot",
        responses={200: {'description': 'Full transcript data'}}
    )
    def get(self, request, bot_id):
        try:
            bot = MeetingBot.objects.get(recall_bot_id=bot_id, user=request.user)
            transcript = getattr(bot, 'transcript', None)
            
            if not transcript:
                return Response({'error': 'No transcript available'}, status=status.HTTP_404_NOT_FOUND)
            
            # Get format preference from query params
            format_type = getattr(request, 'query_params', request.GET).get('format', 'clean')  # 'clean', 'raw', 'detailed'
            
            response_data = {
                'bot_id': bot.id,
                'recall_bot_id': bot.recall_bot_id,
                'meeting_title': bot.meeting_title,
                'meeting_url': bot.meeting_url,
                'participant_count': transcript.participant_count,
                'meeting_duration': str(transcript.meeting_duration) if transcript.meeting_duration else None,
                'created_at': transcript.created_at,
                'ai_processing_complete': transcript.ai_processing_complete,
                'ai_processed_at': transcript.ai_processed_at
            }
            
            if format_type == 'raw':
                # Return raw JSON data
                response_data['transcript_text'] = transcript.transcript_text
                response_data['transcript_data'] = transcript.transcript_data
            elif format_type == 'detailed':
                # Return formatted transcript with timestamps
                response_data.update(self._format_detailed_transcript(transcript))
            else:
                # Default: clean, readable format
                response_data.update(self._format_clean_transcript(transcript))
            
            return Response(response_data)
            
        except MeetingBot.DoesNotExist:
            return Response({'error': 'Bot not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error getting transcript for bot {bot_id}: {str(e)}")
            return Response(
                {'error': 'Internal server error'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def _format_clean_transcript(self, transcript):
        """Format transcript as clean, readable text"""
        try:
            import json
            if isinstance(transcript.transcript_text, str) and transcript.transcript_text.startswith('['):
                transcript_data = json.loads(transcript.transcript_text)
            else:
                transcript_data = transcript.transcript_data
            
            if not transcript_data:
                return {'transcript_text': '', 'participants': []}
            
            participants = {}
            conversation = []
            
            for item in transcript_data:
                if 'participant' in item and 'words' in item:
                    participant_id = item['participant'].get('id')
                    participant_name = item['participant'].get('name', f'Speaker {participant_id}')
                    
                    # Track participants
                    if participant_id not in participants:
                        participants[participant_id] = {
                            'id': participant_id,
                            'name': participant_name,
                            'is_host': item['participant'].get('is_host', False)
                        }
                    
                    # Extract words and create clean text
                    words = item['words']
                    speaker_text = ''
                    
                    for word in words:
                        if 'text' in word:
                            speaker_text += word['text'] + ' '
                    
                    if speaker_text.strip():
                        conversation.append({
                            'speaker': participant_name,
                            'text': speaker_text.strip()
                        })
            
            # Create formatted transcript
            formatted_text = ''
            current_speaker = None
            
            for entry in conversation:
                if entry['speaker'] != current_speaker:
                    if formatted_text:
                        formatted_text += '\n\n'
                    formatted_text += f"**{entry['speaker']}:** "
                    current_speaker = entry['speaker']
                else:
                    formatted_text += ' '
                
                formatted_text += entry['text']
            
            return {
                'transcript_text': formatted_text,
                'participants': list(participants.values()),
                'total_speakers': len(participants)
            }
            
        except Exception as e:
            logger.error(f"Error formatting clean transcript: {str(e)}")
            return {
                'transcript_text': transcript.transcript_text[:1000] + '...' if len(transcript.transcript_text) > 1000 else transcript.transcript_text,
                'participants': [],
                'total_speakers': 0,
                'formatting_error': str(e)
            }
    
    def _format_detailed_transcript(self, transcript):
        """Format transcript with timestamps and detailed metadata"""
        try:
            import json
            from datetime import datetime
            
            if isinstance(transcript.transcript_text, str) and transcript.transcript_text.startswith('['):
                transcript_data = json.loads(transcript.transcript_text)
            else:
                transcript_data = transcript.transcript_data
            
            if not transcript_data:
                return {'transcript_entries': [], 'participants': []}
            
            participants = {}
            entries = []
            
            for item in transcript_data:
                if 'participant' in item and 'words' in item:
                    participant_id = item['participant'].get('id')
                    participant_name = item['participant'].get('name', f'Speaker {participant_id}')
                    
                    # Track participants
                    if participant_id not in participants:
                        participants[participant_id] = {
                            'id': participant_id,
                            'name': participant_name,
                            'is_host': item['participant'].get('is_host', False)
                        }
                    
                    # Extract words with timestamps
                    words = item['words']
                    if words:
                        first_word = words[0]
                        last_word = words[-1]
                        
                        start_time = first_word.get('start_timestamp', {}).get('relative', 0)
                        end_time = last_word.get('end_timestamp', {}).get('relative', 0)
                        
                        # Convert seconds to MM:SS format
                        start_formatted = f"{int(start_time//60):02d}:{int(start_time%60):02d}"
                        end_formatted = f"{int(end_time//60):02d}:{int(end_time%60):02d}"
                        
                        # Extract text
                        text = ' '.join([word.get('text', '') for word in words])
                        
                        entries.append({
                            'speaker': participant_name,
                            'text': text.strip(),
                            'start_time': start_formatted,
                            'end_time': end_formatted,
                            'duration_seconds': end_time - start_time
                        })
            
            return {
                'transcript_entries': entries,
                'participants': list(participants.values()),
                'total_speakers': len(participants),
                'total_entries': len(entries)
            }
            
        except Exception as e:
            logger.error(f"Error formatting detailed transcript: {str(e)}")
            return {
                'transcript_entries': [],
                'participants': [],
                'formatting_error': str(e)
            }


class GoogleOAuthInitiateView(APIView):
    """Initiate Google OAuth flow"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="google_oauth_initiate",
        description="Initiate Google OAuth flow for calendar access",
        responses={200: {'description': 'Google OAuth URL'}}
    )
    def get(self, request):
        google_service = GoogleCalendarService(user=None)  # No user needed for auth URL
        auth_url = google_service.get_oauth_url()
        return Response({
            'auth_url': auth_url,
            'message': 'Redirect to this URL to authorize Google Calendar access'
        })


class GoogleOAuthCallbackView(APIView):
    """Handle Google OAuth callback"""
    permission_classes = [permissions.AllowAny]
    
    @extend_schema(
        operation_id="google_oauth_callback",
        description="Handle Google OAuth callback",
        request=GoogleOAuthCallbackSerializer,
        responses={200: {'description': 'OAuth success'}}
    )
    def get(self, request):
        # Handle GET request from Google OAuth redirect
        code = request.GET.get('code')
        if not code:
            return Response(
                {'error': 'No authorization code provided'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            google_service = GoogleCalendarService()
            token_data = google_service.exchange_code_for_tokens(code)
            
            if not token_data:
                return Response(
                    {'error': 'Failed to exchange code for tokens'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get user info from Google
            user_info = google_service.get_user_info(token_data['access_token'])
            if not user_info:
                return Response(
                    {'error': 'Failed to get user information from Google'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Find or create user
            from recall.models import CustomUser
            from rest_framework_simplejwt.tokens import RefreshToken
            
            email = user_info.get('email')
            if not email:
                return Response(
                    {'error': 'No email provided by Google'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            try:
                # Try to find existing user
                user = CustomUser.objects.get(email=email)
                created = False
            except CustomUser.DoesNotExist:
                # Create new user
                user = CustomUser.objects.create_user(
                    email=email,
                    first_name=user_info.get('given_name', ''),
                    last_name=user_info.get('family_name', '')
                )
                created = True
            
            # Save Google tokens to user
            user.google_access_token = token_data.get('access_token')
            user.google_refresh_token = token_data.get('refresh_token')
            
            # Calculate token expiration
            if 'expires_in' in token_data:
                from django.utils import timezone
                from datetime import timedelta
                expires_in = int(token_data['expires_in'])
                user.google_token_expires_at = timezone.now() + timedelta(seconds=expires_in)
            
            user.save()
            
            # Generate Django JWT tokens
            refresh = RefreshToken.for_user(user)
            
            # Automatically create calendar integration and trigger sync
            from .tasks import auto_create_calendar_integration
            auto_create_calendar_integration.delay(user.id)
            
            return Response({
                'message': f'Google login successful! {"New account created." if created else "Welcome back!"}',
                'user': {
                    'id': user.id,
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name
                },
                'django_jwt': {
                    'access': str(refresh.access_token),
                    'refresh': str(refresh)
                },
                'google_tokens': {
                    'access_token': token_data.get('access_token'),
                    'refresh_token': token_data.get('refresh_token'),
                    'expires_in': token_data.get('expires_in')
                },
                'google_connected': True,
                'auto_sync_enabled': True
            })
        except Exception as e:
            logger.error(f"Google OAuth callback error: {str(e)}")
            return Response(
                {'error': f'Failed to process OAuth callback: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST
            )

    def post(self, request):
        # Handle POST request with JSON data
        serializer = GoogleOAuthCallbackSerializer(data=request.data)
        if serializer.is_valid():
            try:
                google_service = GoogleCalendarService()
                token_data = google_service.exchange_code_for_tokens(
                    serializer.validated_data['code']
                )
                
                if not token_data:
                    return Response(
                        {'error': 'Failed to exchange code for tokens'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                
                # Get user info from Google
                user_info = google_service.get_user_info(token_data['access_token'])
                if not user_info:
                    return Response(
                        {'error': 'Failed to get user information from Google'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                
                # Find or create user
                from recall.models import CustomUser
                from rest_framework_simplejwt.tokens import RefreshToken
                
                email = user_info.get('email')
                if not email:
                    return Response(
                        {'error': 'No email provided by Google'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                
                try:
                    # Try to find existing user
                    user = CustomUser.objects.get(email=email)
                    created = False
                except CustomUser.DoesNotExist:
                    # Create new user
                    user = CustomUser.objects.create_user(
                        email=email,
                        first_name=user_info.get('given_name', ''),
                        last_name=user_info.get('family_name', '')
                    )
                    created = True
                
                # Save Google tokens to user
                user.google_access_token = token_data.get('access_token')
                user.google_refresh_token = token_data.get('refresh_token')
                
                # Calculate token expiration
                if 'expires_in' in token_data:
                    from django.utils import timezone
                    from datetime import timedelta
                    expires_in = int(token_data['expires_in'])
                    user.google_token_expires_at = timezone.now() + timedelta(seconds=expires_in)
                
                user.save()
                
                # Generate Django JWT tokens
                refresh = RefreshToken.for_user(user)
                
                # Automatically create calendar integration and trigger sync
                from .tasks import auto_create_calendar_integration
                auto_create_calendar_integration.delay(user.id)
                
                return Response({
                    'message': f'Google login successful! {"New account created." if created else "Welcome back!"}',
                    'user': {
                        'id': user.id,
                        'email': user.email,
                        'first_name': user.first_name,
                        'last_name': user.last_name
                    },
                    'django_jwt': {
                        'access': str(refresh.access_token),
                        'refresh': str(refresh)
                    },
                    'google_tokens': {
                        'access_token': token_data.get('access_token'),
                        'refresh_token': token_data.get('refresh_token'),
                        'expires_in': token_data.get('expires_in')
                    },
                    'google_connected': True,
                    'auto_sync_enabled': True
                })
            except Exception as e:
                logger.error(f"Google OAuth callback error: {str(e)}")
                return Response(
                    {'error': f'Failed to process OAuth callback: {str(e)}'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class CalendarEventsView(APIView):
    """List user's Google Calendar events"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="calendar_events",
        description="Get user's Google Calendar events",
        responses={200: {'description': 'Calendar events'}}
    )
    def get(self, request):
        logger.info(f"Calendar events request for user: {request.user.email}")
        logger.info(f"User has Google token: {bool(request.user.google_access_token)}")
        logger.info(f"Token expires at: {request.user.google_token_expires_at}")
        logger.info(f"Is token valid: {request.user.is_google_token_valid}")
        
        if not request.user.google_access_token:
            return Response(
                {'error': 'Google Calendar not connected. Please complete Google OAuth first.'},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        try:
            google_service = GoogleCalendarService(user=request.user)
            events_data = google_service.get_calendar_events()
            
            if events_data and 'items' in events_data:
                return Response({
                    'events': events_data['items'],
                    'total_events': len(events_data['items'])
                })
            else:
                return Response({
                    'events': [],
                    'total_events': 0,
                    'message': 'No events found or unable to access calendar'
                })
        except Exception as e:
            logger.error(f"Calendar events error: {str(e)}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return Response(
                {'error': f'Failed to fetch calendar events: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST
            )


class SetupCalendarWebhookView(APIView):
    """Setup Google Calendar webhook for the authenticated user"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="setup_calendar_webhook",
        description="Setup Google Calendar webhook to receive event notifications",
        responses={200: {'description': 'Webhook setup successful'}}
    )
    def post(self, request):
        try:
            if not request.user.google_access_token:
                return Response(
                    {'error': 'Google Calendar not connected. Please complete Google OAuth first.'},
                    status=status.HTTP_401_UNAUTHORIZED
                )
            
            if not request.user.is_google_token_valid:
                return Response(
                    {'error': 'Google token expired. Please re-authenticate.'},
                    status=status.HTTP_401_UNAUTHORIZED
                )
            
            # Get webhook URL from request or construct default
            webhook_url = request.data.get('webhook_url')
            
            google_service = GoogleCalendarService(user=request.user)
            channel_info = google_service.create_webhook_channel('primary', webhook_url)
            
            if channel_info:
                logger.info(f"✅ Created webhook channel for user {request.user.email}")
                
                return Response({
                    'message': 'Google Calendar webhook setup successful',
                    'channel_info': {
                        'id': channel_info.get('id'),
                        'resource_id': channel_info.get('resourceId'),
                        'expiration': channel_info.get('expiration'),
                        'address': channel_info.get('address')
                    }
                })
            else:
                return Response(
                    {'error': 'Failed to create webhook channel'},
                    status=status.HTTP_400_BAD_REQUEST
                )
                
        except Exception as e:
            logger.error(f"Setup webhook error for user {request.user.email}: {str(e)}")
            return Response(
                {'error': f'Failed to setup webhook: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def health_check(request):
    """Simple health check endpoint"""
    return Response({
        'status': 'healthy',
        'timestamp': timezone.now().isoformat(),
        'service': 'Tenex Recall Integration'
    })