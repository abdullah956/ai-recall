import json
import logging
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from slack_sdk import WebClient
from .models import SlackWorkspace, SlackHuddle
from .services import SlackHuddleService
from .tasks import create_huddle_bot

logger = logging.getLogger(__name__)


@csrf_exempt
@require_http_methods(["POST"])
def handle_slash_command(request):
    """Handle Slack slash commands"""
    try:
        # Parse form data from Slack
        command = request.POST.get('command')
        text = request.POST.get('text', '')
        channel_id = request.POST.get('channel_id')
        user_id = request.POST.get('user_id')
        team_id = request.POST.get('team_id')
        
        logger.info(f"📱 Received slash command: {command} from {user_id} in {channel_id}")
        
        # Find workspace
        try:
            workspace = SlackWorkspace.objects.get(team_id=team_id, is_active=True)
        except SlackWorkspace.DoesNotExist:
            return JsonResponse({
                "response_type": "ephemeral",
                "text": "❌ Workspace not connected. Please contact your admin."
            })
        
        if command == '/transcribe-huddle':
            return handle_transcribe_huddle(workspace, channel_id, user_id, text)
        elif command == '/huddle-status':
            return handle_huddle_status(workspace, channel_id)
        else:
            return JsonResponse({
                "response_type": "ephemeral",
                "text": f"❓ Unknown command: {command}"
            })
            
    except Exception as e:
        logger.error(f"❌ Error handling slash command: {str(e)}")
        return JsonResponse({
            "response_type": "ephemeral",
            "text": "❌ Something went wrong. Please try again."
        })


def handle_transcribe_huddle(workspace, channel_id, user_id, text):
    """Handle /transcribe-huddle command"""
    try:
        client = WebClient(token=workspace.bot_access_token)
        
        # Get channel info
        channel_info = client.conversations_info(channel=channel_id)
        channel_name = channel_info['channel']['name'] if channel_info['ok'] else 'unknown'
        
        # Create a manual huddle entry
        import uuid
        from django.utils import timezone
        
        huddle_id = f"manual-{uuid.uuid4().hex[:8]}"
        
        huddle, created = SlackHuddle.objects.get_or_create(
            huddle_id=huddle_id,
            defaults={
                'workspace': workspace,
                'channel_id': channel_id,
                'channel_name': channel_name,
                'started_at': timezone.now(),
                'status': 'active',
                'participants': [user_id],
                'participant_count': 1
            }
        )
        
        if created:
            # Trigger bot creation
            create_huddle_bot.delay(huddle.id)
            
            return JsonResponse({
                "response_type": "in_channel",
                "blocks": [
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"🎙️ *Huddle transcription started!*\n\n📝 I'm creating a bot to join and transcribe your huddle.\n⏱️ The bot will join shortly and start recording."
                        }
                    },
                    {
                        "type": "context",
                        "elements": [
                            {
                                "type": "mrkdwn",
                                "text": f"Huddle ID: `{huddle_id}` | Started by <@{user_id}>"
                            }
                        ]
                    }
                ]
            })
        else:
            return JsonResponse({
                "response_type": "ephemeral",
                "text": f"🤖 Transcription already active for this huddle: {huddle_id}"
            })
            
    except Exception as e:
        logger.error(f"❌ Error in transcribe_huddle: {str(e)}")
        return JsonResponse({
            "response_type": "ephemeral",
            "text": "❌ Failed to start transcription. Please try again."
        })


def handle_huddle_status(workspace, channel_id):
    """Handle /huddle-status command"""
    try:
        # Find active huddles in this channel
        active_huddles = SlackHuddle.objects.filter(
            workspace=workspace,
            channel_id=channel_id,
            status__in=['active', 'transcribing']
        ).order_by('-started_at')
        
        if not active_huddles.exists():
            return JsonResponse({
                "response_type": "ephemeral",
                "text": "📭 No active huddles found in this channel."
            })
        
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "🎙️ Active Huddles"
                }
            }
        ]
        
        for huddle in active_huddles[:5]:  # Show max 5
            duration = ""
            if huddle.started_at:
                from django.utils import timezone
                delta = timezone.now() - huddle.started_at
                minutes = int(delta.total_seconds() / 60)
                duration = f" ({minutes}m ago)"
            
            status_emoji = "🔴" if huddle.status == 'transcribing' else "⏺️"
            
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"{status_emoji} *{huddle.huddle_id}*{duration}\nStatus: {huddle.status.title()}\nParticipants: {huddle.participant_count}"
                }
            })
        
        return JsonResponse({
            "response_type": "ephemeral",
            "blocks": blocks
        })
        
    except Exception as e:
        logger.error(f"❌ Error in huddle_status: {str(e)}")
        return JsonResponse({
            "response_type": "ephemeral",
            "text": "❌ Failed to get huddle status. Please try again."
        })


@csrf_exempt
@require_http_methods(["POST"])
def handle_interactive_component(request):
    """Handle Slack interactive components (buttons, etc.)"""
    try:
        payload = json.loads(request.POST.get('payload', '{}'))
        
        action_id = payload.get('actions', [{}])[0].get('action_id')
        user_id = payload.get('user', {}).get('id')
        channel_id = payload.get('channel', {}).get('id')
        
        logger.info(f"🔘 Interactive component: {action_id} from {user_id}")
        
        if action_id == 'stop_transcription':
            return handle_stop_transcription(payload)
        elif action_id == 'view_transcript':
            return handle_view_transcript(payload)
        
        return JsonResponse({"text": "Action completed!"})
        
    except Exception as e:
        logger.error(f"❌ Error handling interactive component: {str(e)}")
        return JsonResponse({"text": "❌ Something went wrong."})


def handle_stop_transcription(payload):
    """Handle stop transcription button"""
    # Implementation for stopping transcription
    return JsonResponse({
        "text": "🛑 Transcription stopped!",
        "replace_original": True
    })


def handle_view_transcript(payload):
    """Handle view transcript button"""
    # Implementation for viewing transcript
    return JsonResponse({
        "text": "📄 Opening transcript...",
        "replace_original": False
    })

