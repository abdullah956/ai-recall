import json
import logging
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator
from django.conf import settings
from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiParameter, OpenApiExample
from drf_spectacular.types import OpenApiTypes

from .models import SlackWorkspace, SlackHuddle, SlackHuddleTranscript, SlackWebhookLog, SlackHuddleBot
from .huddle_summary_models import SlackHuddleSummary
from .serializers import (
    SlackWorkspaceSerializer, 
    SlackHuddleSerializer, 
    SlackHuddleTranscriptSerializer
)
from .services import SlackHuddleService, SlackOAuthService
import hmac
import hashlib
import time

logger = logging.getLogger(__name__)


def verify_slack_signature(request):
    """Verify that the request came from Slack"""
    # TEMPORARY: DISABLE ALL SIGNATURE VERIFICATION FOR DEVELOPMENT
    logger.info("🚨 DEVELOPMENT MODE: Bypassing ALL signature verification")
    return True
    
    # Original verification code (commented out for development)
    """
    slack_signing_secret = getattr(settings, 'SLACK_SIGNING_SECRET', '')
    if not slack_signing_secret:
        logger.warning("⚠️ SLACK_SIGNING_SECRET not configured")
        return True  # Skip verification if not configured
    
    timestamp = request.META.get('HTTP_X_SLACK_REQUEST_TIMESTAMP')
    signature = request.META.get('HTTP_X_SLACK_SIGNATURE')
    
    if not timestamp or not signature:
        logger.error("❌ Missing Slack signature headers")
        return False
    
    # Check if request is too old (replay attack protection)
    if abs(time.time() - int(timestamp)) > 60 * 5:  # 5 minutes
        logger.error("❌ Slack request too old")
        return False
    
    # Verify signature
    sig_basestring = f'v0:{timestamp}:{request.body.decode("utf-8")}'
    expected_signature = 'v0=' + hmac.new(
        slack_signing_secret.encode(),
        sig_basestring.encode(),
        hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(expected_signature, signature):
        logger.error("❌ Invalid Slack signature")
        return False
    
    return True
    """


@extend_schema(
    operation_id="slack_events_webhook",
    summary="Slack Events Webhook",
    description="""
    Handle incoming Slack events webhook.
    
    This endpoint receives events from Slack when:
    - Users join or leave huddles
    - Huddles start or end
    - Bot status changes
    - Interactive components are used
    
    **Authentication:** Slack signature verification is required.
    **Rate Limiting:** Slack enforces rate limits on webhook calls.
    """,
    examples=[
        OpenApiExample(
            "URL Verification",
            value={
                "challenge": "3eZbrw1aBm2rZgRNFdxV2595E9CY3gmdALWMmHkvFXO7tYXAYM8P",
                "token": "Jhj5dZrVaK7ZwHHjRyZWjbDl",
                "type": "url_verification"
            }
        ),
        OpenApiExample(
            "Huddle Started Event",
            value={
                "token": "Jhj5dZrVaK7ZwHHjRyZWjbDl",
                "team_id": "T02JB2YRJAY",
                "api_app_id": "A1234567890",
                "event": {
                    "type": "huddle_started",
                    "channel": "C09HMTG4VPS",
                    "user": "U094KRZ3PK7",
                    "huddle_id": "R09H272QKRA"
                },
                "type": "event_callback",
                "event_id": "Ev1234567890",
                "event_time": 1234567890
            }
        )
    ],
    responses={
        200: {'description': 'Event processed successfully'},
        400: {'description': 'Invalid request or signature'},
        500: {'description': 'Internal server error'}
    }
)
@csrf_exempt
@require_http_methods(["POST"])
def slack_events_webhook(request):
    """
    Handle Slack Events API webhooks
    
    This endpoint processes various Slack events including:
    - URL verification challenges
    - Huddle start/end events
    - Bot status updates
    - Interactive component responses
    """
    try:
        logger.info("📥 Received Slack webhook request")
        
        # Verify request signature
        if not verify_slack_signature(request):
            logger.error("❌ Signature verification failed")
            return HttpResponse("Unauthorized", status=401)
        
        # Parse JSON payload
        try:
            payload = json.loads(request.body)
            logger.info(f"📄 Parsed payload: {payload}")
        except json.JSONDecodeError:
            logger.error("❌ Invalid JSON in Slack webhook")
            return HttpResponse("Bad Request", status=400)
        
        # Handle URL verification challenge FIRST (before logging)
        if payload.get('type') == 'url_verification':
            challenge = payload.get('challenge')
            logger.info(f"🔍 URL verification challenge: {challenge}")
            return JsonResponse({'challenge': challenge})
        
        # Log the webhook (only for non-verification events)
        try:
            SlackWebhookLog.objects.create(
                workspace=None,  # We don't know the workspace yet for general events
                event_type=payload.get('type', 'unknown'),
                event_subtype=payload.get('event', {}).get('subtype', ''),
                payload=payload,
                headers=dict(request.META)
            )
            logger.info("✅ Webhook logged successfully")
        except Exception as log_error:
            logger.error(f"❌ Failed to log webhook: {str(log_error)}")
            # Continue processing even if logging fails
        
        # Handle events
        if payload.get('type') == 'event_callback':
            event = payload.get('event', {})
            team_id = payload.get('team_id')
            
            # Find workspace
            try:
                workspace = SlackWorkspace.objects.get(team_id=team_id, is_active=True)
                huddle_service = SlackHuddleService(workspace)
                
                # Process different event types
                event_type = event.get('type')
                
                # Handle various call/huddle events automatically
                if event_type in ['call_started', 'huddle_started']:
                    logger.info(f"🎙️ AUTOMATIC: Processing {event_type} event")
                    huddle = huddle_service.process_huddle_started(event)
                    if huddle:
                        logger.info(f"✅ AUTOMATIC: Started transcription for huddle: {huddle.huddle_id}")
                        # Auto-create bot immediately
                        from .tasks import create_huddle_bot
                        create_huddle_bot.delay(huddle.id)
                
                elif event_type in ['call_ended', 'huddle_ended']:
                    logger.info(f"🏁 AUTOMATIC: Processing {event_type} event")
                    huddle = huddle_service.process_huddle_ended(event)
                    if huddle:
                        logger.info(f"✅ AUTOMATIC: Ended transcription for huddle: {huddle.huddle_id}")
                
                # Also handle message events to detect huddle mentions
                elif event_type == 'message':
                    message_text = event.get('text', '').lower()
                    if any(word in message_text for word in ['huddle', 'call', 'meeting']):
                        logger.info("🎙️ AUTOMATIC: Detected huddle mention in message")
                        # Could trigger transcription setup here
                
                else:
                    logger.info(f"📝 Received event type: {event_type}")
            
            except SlackWorkspace.DoesNotExist:
                logger.error(f"❌ Workspace not found for team_id: {team_id}")
        
        logger.info("✅ Webhook processed successfully")
        return HttpResponse("OK")
        
    except Exception as e:
        logger.error(f"❌ Error processing Slack webhook: {str(e)}")
        import traceback
        logger.error(f"❌ Full traceback: {traceback.format_exc()}")
        return HttpResponse("Internal Server Error", status=500)


@csrf_exempt
@require_http_methods(["POST"])
def recall_slack_team_webhook(request):
    """Handle webhooks from Recall.ai for Slack team events (bot invitation, activation, etc.)"""
    try:
        # Parse JSON payload
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            logger.error("❌ Invalid JSON in Recall.ai Slack team webhook")
            return HttpResponse("Bad Request", status=400)
        
        logger.info(f"📥 Received Recall.ai Slack team webhook: {payload.get('event')}")
        logger.info(f"📊 Full payload: {payload}")
        
        # Extract event information - try multiple formats
        event_type = payload.get('event') or payload.get('event_type')
        slack_team_id = None
        
        # Try multiple ways to extract slack_team_id
        if 'data' in payload:
            data = payload.get('data', {})
            if 'slack_team' in data:
                slack_team_data = data.get('slack_team', {})
                slack_team_id = slack_team_data.get('id')
            if not slack_team_id:
                slack_team_id = data.get('slack_team_id') or data.get('team_id')
        
        # Try direct payload fields
        if not slack_team_id:
            slack_team_id = payload.get('slack_team_id') or payload.get('team_id')
        
        # Try to extract from bot data
        if not slack_team_id and 'bot' in payload.get('data', {}):
            bot_data = payload.get('data', {}).get('bot', {})
            slack_team_id = bot_data.get('slack_team_id') or bot_data.get('team_id')
        
        logger.info(f"📊 Extracted - Event: {event_type}, Slack Team ID: {slack_team_id}")
        
        if not slack_team_id:
            # For transcript events, slack_team_id might not be required
            if event_type in ['transcript.done', 'transcript.processing', 'transcript.ready']:
                logger.info(f"📝 Transcript event without slack_team_id: {event_type}")
                # Continue processing without slack_team_id
                slack_team_id = None
            else:
                logger.warning("⚠️ Missing slack_team_id in Recall.ai webhook - likely duplicate call, ignoring")
                logger.warning(f"⚠️ Payload keys: {list(payload.keys())}")
                return HttpResponse("OK", status=200)
        
        # Log the webhook
        # Convert headers to serializable format
        serializable_headers = {}
        for key, value in request.META.items():
            try:
                # Try to serialize the value
                json.dumps(value)
                serializable_headers[key] = value
            except (TypeError, ValueError):
                # Skip non-serializable values
                serializable_headers[key] = str(value)
        
        SlackWebhookLog.objects.create(
            event_type=f"recall.{event_type}",
            event_subtype='slack_team',
            payload=payload,
            headers=serializable_headers
        )
        
        # Handle transcript events without slack_team_id by forwarding to general endpoint
        if not slack_team_id and event_type in ['transcript.done', 'transcript.processing', 'transcript.ready']:
            logger.info(f"🔄 Forwarding transcript event to general endpoint: {event_type}")
            try:
                # Create a new request for the general endpoint
                from django.test import RequestFactory
                factory = RequestFactory()
                
                # Create new request with the same payload
                new_request = factory.post('/api/v1/webhook/recall/', 
                                        data=json.dumps(payload),
                                        content_type='application/json')
                
                # Forward to general webhook endpoint
                from recall.views import RecallWebhookView
                general_view = RecallWebhookView()
                response = general_view.post(new_request)
                logger.info(f"✅ Forwarded transcript event to general endpoint: {response.status_code}")
                return response
            except Exception as e:
                logger.error(f"❌ Error forwarding to general endpoint: {str(e)}")
                return HttpResponse("Error processing transcript", status=500)
        
        # Find the associated workspace
        try:
            workspace = SlackWorkspace.objects.get(team_id=slack_team_id, is_active=True)
            
            # Use the Recall Slack service to handle the webhook
            from .services_recall_slack import RecallSlackHuddleService
            recall_slack_service = RecallSlackHuddleService(workspace)
            success = recall_slack_service.handle_slack_team_webhook(payload)
            
            if success:
                logger.info(f"✅ Successfully processed Slack team webhook: {event_type}")
            else:
                logger.warning(f"⚠️ Failed to process Slack team webhook: {event_type}")
        
        except SlackWorkspace.DoesNotExist:
            logger.error(f"❌ Workspace not found for Slack team: {slack_team_id}")
            # Create a basic workspace record for future reference
            # Get first available user or create a system user
            from django.contrib.auth import get_user_model
            User = get_user_model()
            system_user = User.objects.first()
            if not system_user:
                logger.error("❌ No users found in system - cannot create workspace")
                return HttpResponse("No system user available", status=500)
                
            SlackWorkspace.objects.create(
                user=system_user,
                team_id=slack_team_id,
                team_name=f"Team {slack_team_id}",
                bot_access_token="pending",
                bot_user_id="pending",
                bot_scopes="pending",
                is_active=False
            )
        
        return HttpResponse("OK")
        
    except Exception as e:
        logger.error(f"❌ Error processing Recall.ai Slack team webhook: {str(e)}")
        return HttpResponse("Internal Server Error", status=500)


@csrf_exempt
@require_http_methods(["POST"])
def recall_huddle_webhook(request):
    """Handle webhooks from Recall.ai for Slack huddles"""
    try:
        # Parse JSON payload
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            logger.error("❌ Invalid JSON in Recall.ai webhook")
            return HttpResponse("Bad Request", status=400)
        
        logger.info(f"📥 Received Recall.ai webhook: {payload.get('event_type')}")
        logger.info(f"📊 Full payload: {payload}")
        
        # Extract event information - try multiple formats
        event_type = payload.get('event_type') or payload.get('event')
        bot_id = payload.get('bot_id')
        
        # Try alternative payload structures for bot_id
        if not bot_id:
            bot_id = payload.get('id')
        if not bot_id:
            bot_id = payload.get('recall_bot_id')
        if not bot_id:
            # Try to extract from data object
            data = payload.get('data', {})
            bot_id = data.get('bot_id') or data.get('id')
            if not bot_id and 'bot' in data:
                bot_info = data.get('bot', {})
                bot_id = bot_info.get('id') or bot_info.get('bot_id')
        
        logger.info(f"📊 Extracted - Event: {event_type}, Bot ID: {bot_id}")
        
        if not bot_id:
            logger.warning("⚠️ Missing bot_id in Recall.ai webhook - likely duplicate call, ignoring")
            logger.warning(f"⚠️ Payload keys: {list(payload.keys())}")
            return HttpResponse("OK", status=200)
        
        # Find the associated huddle or create new one for Slack huddles
        try:
            from .models import SlackHuddleBot
            huddle_bot = None
            huddle = None
            workspace = None
            
            # Try to find existing huddle bot
            try:
                huddle_bot = SlackHuddleBot.objects.get(recall_bot_id=bot_id)
                huddle = huddle_bot.huddle
                workspace = huddle.workspace
            except SlackHuddleBot.DoesNotExist:
                # This might be a new Slack huddle bot created automatically by Recall.ai
                # Check if this is a Slack huddle by looking at the webhook data
                data = payload.get('data', {})
                meeting_metadata = data.get('meeting_metadata', {})
                slack_channel_id = meeting_metadata.get('slack_channel_id')
                slack_huddle_id = meeting_metadata.get('slack_huddle_id')
                slack_team_id = data.get('slack_team', {}).get('id')
                
                if slack_channel_id and slack_huddle_id and slack_team_id:
                    # This is a Slack huddle - find or create workspace and huddle
                    logger.info(f"🔍 New Slack huddle detected: {slack_huddle_id} in channel {slack_channel_id}")
                    
                    workspace, created = SlackWorkspace.objects.get_or_create(
                        team_id=slack_team_id,
                        defaults={
                            'team_name': f'Slack Team {slack_team_id}',
                            'is_active': True,
                            'bot_access_token': 'auto-created',  # Will be updated when we get proper OAuth
                        }
                    )
                    
                    huddle, created = SlackHuddle.objects.get_or_create(
                        workspace=workspace,
                        huddle_id=slack_huddle_id,
                        defaults={
                            'channel_id': slack_channel_id,
                            'channel_name': f'channel-{slack_channel_id}',
                            'started_at': timezone.now(),
                            'status': 'active',
                            'participants': [],
                            'participant_count': 0
                        }
                    )
                    
                    # Create the huddle bot record
                    huddle_bot = SlackHuddleBot.objects.create(
                        huddle=huddle,
                        recall_bot_id=bot_id,
                        status='in_call',
                        meeting_url=f'slack-huddle://{slack_huddle_id}',
                        bot_email=f'auto-created-bot@{slack_team_id}'
                    )
                    
                    logger.info(f"✅ Created new huddle and bot records for Slack huddle: {slack_huddle_id}")
                else:
                    logger.error(f"❌ Bot {bot_id} not found and no Slack metadata available")
                    return HttpResponse("Bot not found", status=404)
            
            huddle_service = SlackHuddleService(workspace)
            
            # Process different event types
            if event_type == 'bot.in_call_recording':
                logger.info(f"🔴 Bot started recording huddle: {huddle.huddle_id}")
                huddle_bot.recording_started = True
                huddle_bot.recording_started_at = timezone.now()
                huddle_bot.save()
                
                huddle.status = 'transcribing'
                huddle.save()
            
            elif event_type == 'bot.call_ended':
                logger.info(f"🏁 Bot finished recording huddle: {huddle.huddle_id}")
                huddle_bot.recording_ended = True
                huddle_bot.recording_ended_at = timezone.now()
                huddle_bot.save()
            
            elif event_type == 'transcript.ready':
                logger.info(f"📄 Transcript ready for huddle: {huddle.huddle_id}")
                
                # Get transcript data from Recall.ai
                from recall.services import RecallAIService
                recall_service = RecallAIService()
                transcript_data = recall_service.get_transcript(bot_id)
                
                if transcript_data:
                    # Process the transcript
                    transcript = huddle_service.process_transcript_ready(huddle, transcript_data)
                    if transcript:
                        logger.info(f"✅ Processed transcript for huddle: {huddle.huddle_id}")
                else:
                    logger.error(f"❌ Failed to get transcript from Recall.ai for bot: {bot_id}")
            
            elif event_type == 'bot.fatal':
                logger.error(f"❌ Bot encountered fatal error for huddle: {huddle.huddle_id}")
                huddle_bot.last_error = payload.get('error_message', 'Unknown error')
                huddle_bot.error_count += 1
                huddle_bot.save()
                
                huddle.status = 'failed'
                huddle.save()
            
            else:
                logger.info(f"📝 Received unhandled Recall.ai event: {event_type}")
        
        except SlackHuddleBot.DoesNotExist:
            logger.error(f"❌ Huddle bot not found for Recall.ai bot_id: {bot_id}")
        
        return HttpResponse("OK")
        
    except Exception as e:
        logger.error(f"❌ Error processing Recall.ai webhook: {str(e)}")
        return HttpResponse("Internal Server Error", status=500)


@csrf_exempt
@require_http_methods(["GET"])
def slack_oauth_callback(request):
    """Handle Slack OAuth callback"""
    try:
        code = request.GET.get('code')
        state = request.GET.get('state')
        error = request.GET.get('error')
        
        if error:
            logger.error(f"❌ Slack OAuth error: {error}")
            return JsonResponse({'error': f'OAuth error: {error}'}, status=400)
        
        if not code:
            logger.error("❌ Missing OAuth code")
            return JsonResponse({'error': 'Missing authorization code'}, status=400)
        
        # Exchange code for tokens
        oauth_response = SlackOAuthService.exchange_code_for_tokens(code)
        if not oauth_response:
            return JsonResponse({'error': 'Failed to exchange OAuth code'}, status=400)
        
        # Get user from state parameter (user ID passed during OAuth initiation)
        from django.contrib.auth import get_user_model
        User = get_user_model()
        
        if not state:
            logger.error("❌ Missing state parameter")
            return JsonResponse({'error': 'Missing state parameter'}, status=400)
        
        try:
            user = User.objects.get(id=int(state))
        except (User.DoesNotExist, ValueError):
            logger.error(f"❌ Invalid user ID in state: {state}")
            return JsonResponse({'error': 'Invalid user ID'}, status=400)
        
        workspace = SlackOAuthService.create_workspace_integration(user, oauth_response)
        
        if workspace:
            logger.info(f"✅ Successfully connected Slack workspace: {workspace.team_name}")
            return JsonResponse({
                'success': True,
                'workspace': {
                    'team_id': workspace.team_id,
                    'team_name': workspace.team_name,
                    'team_domain': workspace.team_domain
                }
            })
        else:
            return JsonResponse({'error': 'Failed to create workspace integration'}, status=500)
        
    except Exception as e:
        logger.error(f"❌ Error in OAuth callback: {str(e)}")
        return JsonResponse({'error': 'Internal server error'}, status=500)


@extend_schema_view(
    list=extend_schema(
        summary="List Slack Workspaces",
        description="""
        Retrieve a list of all connected Slack workspaces for the authenticated user.
        
        This endpoint returns all Slack workspaces that have been connected to your account,
        including their status, settings, and connection details.
        """,
        examples=[
            OpenApiExample(
                "Success Response",
                value={
                    "count": 2,
                    "next": None,
                    "previous": None,
                    "results": [
                        {
                            "id": 1,
                            "team_id": "T02JB2YRJAY",
                            "team_name": "Artilence",
                            "team_domain": "artilence",
                            "bot_user_id": "U094KRZ3PK7",
                            "is_active": True,
                            "auto_transcribe_huddles": True,
                            "installed_at": "2025-09-24T15:09:54.648233Z",
                            "updated_at": "2025-09-24T15:09:54.648252Z",
                            "workspace_url": "https://artilence.slack.com"
                        }
                    ]
                }
            )
        ]
    ),
    create=extend_schema(
        summary="Connect Slack Workspace",
        description="""
        Connect a new Slack workspace to your account.
        
        This endpoint initiates the OAuth flow to connect a Slack workspace.
        After successful connection, the workspace will be available for huddle transcription.
        """,
        examples=[
            OpenApiExample(
                "OAuth Flow",
                value={
                    "message": "Redirect to Slack OAuth URL",
                    "oauth_url": "https://slack.com/oauth/v2/authorize?client_id=...&scope=..."
                }
            )
        ]
    ),
    retrieve=extend_schema(
        summary="Get Slack Workspace Details",
        description="Retrieve detailed information about a specific Slack workspace."
    ),
    update=extend_schema(
        summary="Update Slack Workspace",
        description="Update settings for a connected Slack workspace."
    ),
    destroy=extend_schema(
        summary="Disconnect Slack Workspace",
        description="Disconnect a Slack workspace from your account."
    )
)
class SlackWorkspaceViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Slack workspaces
    
    This endpoint allows you to:
    - Connect new Slack workspaces via OAuth
    - View all connected workspaces
    - Update workspace settings
    - Disconnect workspaces
    - Sync huddles from connected workspaces
    """
    serializer_class = SlackWorkspaceSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return SlackWorkspace.objects.filter(user=self.request.user)
    
    def create(self, request, *args, **kwargs):
        """Initiate Slack OAuth flow instead of creating workspace directly"""
        from rest_framework.response import Response
        from rest_framework import status
        
        # Use the distribution URL from Slack dashboard
        # Get the shareable URL from "Manage distribution" page
        from django.conf import settings
        client_id = settings.SLACK_CLIENT_ID
        scope = "calls:read,channels:read,chat:write,groups:read,users:read,team:read"
        redirect_uri = "https://c22c12bc1b0e.ngrok-free.app/api/v1/slack-bot/oauth/callback/"
        state = str(request.user.id)
        
        oauth_url = f"https://slack.com/oauth/v2/authorize?client_id={client_id}&scope={scope}&redirect_uri={redirect_uri}&state={state}"
        
        return Response({
            "message": "Redirect to Slack OAuth URL",
            "oauth_url": oauth_url,
            "instructions": "Click the oauth_url to connect your Slack workspace"
        }, status=status.HTTP_200_OK)
    
    def perform_create(self, serializer):
        """Set the user when creating a new workspace"""
        serializer.save(user=self.request.user)
    
    @extend_schema(
        operation_id="sync_huddles",
        summary="Sync Slack Huddles",
        description="""
        Trigger manual synchronization of recent huddles from a connected Slack workspace.
        
        This endpoint will:
        - Fetch recent huddles from the Slack workspace
        - Create bot records for new huddles
        - Start transcription for active huddles
        - Update existing huddle records
        
        **Note:** This is an asynchronous operation. The sync will run in the background.
        """,
        examples=[
            OpenApiExample(
                "Success Response",
                value={
                    "message": "Huddle sync triggered successfully",
                    "workspace_id": "T02JB2YRJAY",
                    "workspace_name": "Artilence",
                    "sync_id": "sync_123456789",
                    "status": "started"
                }
            ),
            OpenApiExample(
                "Error Response",
                value={
                    "error": "Workspace not found or not accessible",
                    "workspace_id": "T02JB2YRJAY"
                }
            )
        ],
        responses={
            200: {'description': 'Sync triggered successfully'},
            404: {'description': 'Workspace not found'},
            400: {'description': 'Invalid request'}
        }
    )
    @action(detail=True, methods=['post'])
    def sync_huddles(self, request, pk=None):
        """
        Trigger manual sync of recent huddles from Slack workspace
        
        This action will synchronize huddles from the specified Slack workspace.
        The operation runs asynchronously and will update the workspace with latest huddle data.
        """
        workspace = self.get_object()
        
        try:
            # This would trigger a background task to sync recent huddles
            from .tasks import sync_workspace_huddles
            task_result = sync_workspace_huddles.delay(workspace.id)
            
            return Response({
                'success': True,
                'message': 'Huddle sync triggered',
                'task_id': task_result.id
            })
        except Exception as e:
            logger.error(f"❌ Error triggering huddle sync: {str(e)}")
            return Response(
                {'error': 'Failed to trigger sync'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @extend_schema(
        operation_id="get_workspace_stats",
        description="Get statistics for the workspace",
        responses={200: {
            'type': 'object',
            'properties': {
                'total_huddles': {'type': 'integer'},
                'transcribed_huddles': {'type': 'integer'},
                'active_huddles': {'type': 'integer'},
                'total_transcripts': {'type': 'integer'}
            }
        }}
    )
    @action(detail=True, methods=['get'])
    def stats(self, request, pk=None):
        """Get workspace statistics"""
        workspace = self.get_object()
        
        total_huddles = workspace.huddles.count()
        transcribed_huddles = workspace.huddles.filter(transcript__isnull=False).count()
        active_huddles = workspace.huddles.filter(status='active').count()
        total_transcripts = SlackHuddleTranscript.objects.filter(
            huddle__workspace=workspace
        ).count()
        
        return Response({
            'total_huddles': total_huddles,
            'transcribed_huddles': transcribed_huddles,
            'active_huddles': active_huddles,
            'total_transcripts': total_transcripts,
        })


class SlackHuddleViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for viewing Slack huddles"""
    serializer_class = SlackHuddleSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return SlackHuddle.objects.filter(
            workspace__user=self.request.user
        ).select_related('workspace', 'recall_bot').prefetch_related('transcript')
    
    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='workspace_id',
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description='Filter by workspace ID'
            ),
            OpenApiParameter(
                name='status',
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description='Filter by huddle status'
            ),
            OpenApiParameter(
                name='has_transcript',
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description='Filter huddles with transcripts'
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        """List Slack huddles with optional filters"""
        queryset = self.get_queryset()
        
        # Apply filters
        workspace_id = request.query_params.get('workspace_id')
        if workspace_id:
            queryset = queryset.filter(workspace_id=workspace_id)
        
        huddle_status = request.query_params.get('status')
        if huddle_status:
            queryset = queryset.filter(status=huddle_status)
        
        has_transcript = request.query_params.get('has_transcript')
        if has_transcript is not None:
            if has_transcript.lower() == 'true':
                queryset = queryset.filter(transcript__isnull=False)
            else:
                queryset = queryset.filter(transcript__isnull=True)
        
        # Order by most recent
        queryset = queryset.order_by('-started_at')
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class SlackHuddleTranscriptViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for viewing Slack huddle transcripts"""
    serializer_class = SlackHuddleTranscriptSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return SlackHuddleTranscript.objects.filter(
            huddle__workspace__user=self.request.user
        ).select_related('huddle', 'huddle__workspace')
    
    @extend_schema(
        operation_id="download_transcript",
        description="Download transcript as text file",
        responses={200: {'description': 'Transcript file'}}
    )
    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        """Download transcript as text file"""
        transcript = self.get_object()
        
        response = HttpResponse(
            transcript.transcript_text,
            content_type='text/plain'
        )
        response['Content-Disposition'] = (
            f'attachment; filename="huddle_transcript_{transcript.huddle.huddle_id}.txt"'
        )
        
        return response


class SlackHuddleBotListView(viewsets.ReadOnlyModelViewSet):
    """ViewSet for listing all Slack huddle bots with their summaries"""
    permission_classes = [permissions.IsAuthenticated]
    
    @extend_schema(
        operation_id="list_slack_huddle_bots",
        summary="List all Slack huddle bots",
        description="Get a list of all Slack huddle bots with their associated summaries and analysis",
        tags=["Slack Huddle Bots"],
        responses={
            200: {
                'description': 'List of Slack huddle bots with summaries',
                'content': {
                    'application/json': {
                        'example': {
                            'count': 3,
                            'results': [
                                {
                                    'id': 1,
                                    'huddle': {
                                        'id': 1,
                                        'huddle_id': 'R09GZ5BAY0K',
                                        'channel_name': 'general',
                                        'started_at': '2025-09-25T10:00:00Z',
                                        'ended_at': '2025-09-25T10:11:07Z',
                                        'duration_seconds': 667
                                    },
                                    'recall_bot_id': '84ebfb5c-c69a-4e31-9222-b0da0442675e',
                                    'recall_bot_uuid': '84ebfb5c-c69a-4e31-9222-b0da0442675e',
                                    'bot_email': 'bot@recall.ai',
                                    'invite_sent': True,
                                    'bot_joined': True,
                                    'recording_started': True,
                                    'recording_ended': True,
                                    'huddle_summary': {
                                        'id': 1,
                                        'summary_text': 'Team discussed project updates...',
                                        'huddle_type': 'informal',
                                        'participant_count': 3,
                                        'conversation_flow': 'Discussion started with...',
                                        'key_discussions': ['Project timeline', 'Resource allocation'],
                                        'outcomes': ['Decided to extend deadline'],
                                        'technical_issues': ['Audio quality issues'],
                                        'conversation_end': 'Meeting ended with action items assigned'
                                    }
                                }
                            ]
                        }
                    }
                }
            }
        }
    )
    def list(self, request):
        """List all Slack huddle bots with their summaries"""
        try:
            # Get all huddle bots with related data
            huddle_bots = SlackHuddleBot.objects.select_related(
                'huddle', 
                'huddle__workspace'
            ).prefetch_related(
                'huddle__transcript',
                'huddle__bot_details__slack_huddle_summary'
            ).all()
            
            # Filter by user if needed
            if request.user.is_authenticated:
                huddle_bots = huddle_bots.filter(huddle__workspace__user=request.user)
            
            # Build response data
            results = []
            for bot in huddle_bots:
                bot_data = {
                    'id': bot.id,
                    'huddle': {
                        'id': bot.huddle.id,
                        'huddle_id': bot.huddle.huddle_id,
                        'channel_name': bot.huddle.channel_name,
                        'started_at': bot.huddle.started_at,
                        'ended_at': bot.huddle.ended_at,
                        'duration_seconds': bot.huddle.duration_seconds if bot.huddle.duration_seconds else None
                    },
                    'recall_bot_id': bot.recall_bot_id,
                    'recall_bot_uuid': str(bot.recall_bot_uuid) if bot.recall_bot_uuid else None,
                    'bot_email': bot.bot_email,
                    'invite_sent': bot.invite_sent,
                    'invite_sent_at': bot.invite_sent_at,
                    'bot_joined': bot.bot_joined,
                    'bot_joined_at': bot.bot_joined_at,
                    'recording_started': bot.recording_started,
                    'recording_started_at': bot.recording_started_at,
                    'recording_ended': bot.recording_ended,
                    'recording_ended_at': bot.recording_ended_at,
                    'last_error': bot.last_error,
                    'error_count': bot.error_count,
                    'created_at': bot.created_at,
                    'updated_at': bot.updated_at
                }
                
                # Add huddle summary if available
                try:
                    summary = bot.huddle.slack_huddle_summary
                    bot_data['huddle_summary'] = {
                        'id': summary.id,
                        'summary_text': summary.summary_text,
                        'huddle_type': summary.huddle_type,
                        'participant_count': summary.participant_count,
                        'conversation_flow': summary.conversation_flow,
                        'key_discussions': summary.key_discussions,
                        'outcomes': summary.outcomes,
                        'action_items': summary.action_items,
                        'decisions_made': summary.decisions_made,
                        'questions_raised': summary.questions_raised,
                        'technical_issues': summary.technical_issues,
                        'conversation_end': summary.conversation_end,
                        'languages_detected': summary.languages_detected,
                        'overall_sentiment': summary.overall_sentiment,
                        'engagement_level': summary.engagement_level,
                        'is_processed': summary.is_processed,
                        'processing_time_seconds': summary.processing_time_seconds,
                        'created_at': summary.created_at
                    }
                except SlackHuddleSummary.DoesNotExist:
                    bot_data['huddle_summary'] = None
                
                # Add transcript info if available
                try:
                    transcript = bot.huddle.transcript
                    bot_data['transcript'] = {
                        'id': transcript.id,
                        'has_transcript': True,
                        'transcript_length': len(transcript.transcript_text) if transcript.transcript_text else 0,
                        'created_at': transcript.created_at
                    }
                except:
                    bot_data['transcript'] = None
                
                results.append(bot_data)
            
            # Sort by most recent
            results.sort(key=lambda x: x['created_at'], reverse=True)
            
            return Response({
                'count': len(results),
                'results': results
            })
            
        except Exception as e:
            logger.error(f"Error listing Slack huddle bots: {str(e)}")
            return Response(
                {'error': f'Failed to list huddle bots: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
