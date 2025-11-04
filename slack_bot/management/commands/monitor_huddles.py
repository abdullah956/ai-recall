from django.core.management.base import BaseCommand
from slack_bot.models import SlackWorkspace
from slack_bot.services import SlackHuddleService
from slack_sdk import WebClient
import time
import logging

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Monitor Slack workspaces for active huddles and auto-transcribe'

    def add_arguments(self, parser):
        parser.add_argument(
            '--interval',
            type=int,
            default=30,
            help='Check interval in seconds (default: 30)'
        )

    def handle(self, *args, **options):
        interval = options['interval']
        
        self.stdout.write(self.style.SUCCESS(f'🎙️ Starting automatic huddle monitoring...'))
        self.stdout.write(self.style.SUCCESS(f'   - Check interval: {interval} seconds'))
        self.stdout.write(self.style.SUCCESS(f'   - Press Ctrl+C to stop'))
        
        try:
            while True:
                self.check_all_workspaces()
                time.sleep(interval)
                
        except KeyboardInterrupt:
            self.stdout.write(self.style.SUCCESS(f'\n🛑 Stopped huddle monitoring'))

    def check_all_workspaces(self):
        """Check all active workspaces for huddles"""
        workspaces = SlackWorkspace.objects.filter(is_active=True)
        
        for workspace in workspaces:
            try:
                self.check_workspace_huddles(workspace)
            except Exception as e:
                logger.error(f"❌ Error checking workspace {workspace.team_name}: {str(e)}")

    def check_workspace_huddles(self, workspace):
        """Check a specific workspace for active huddles"""
        try:
            client = WebClient(token=workspace.bot_access_token)
            
            # Get both public and private channels
            channels_response = client.conversations_list(
                types="public_channel,private_channel",
                limit=100
            )
            
            if not channels_response['ok']:
                logger.warning(f"⚠️ Could not get channels for {workspace.team_name}")
                return
            
            channels = channels_response['channels']
            active_calls_found = 0
            
            for channel in channels:
                # Check if there are active calls/huddles in this channel
                # Note: Slack's API might not directly show active huddles
                # This is a conceptual approach - actual implementation may vary
                
                try:
                    # Get recent messages to detect huddle activity
                    messages_response = client.conversations_history(
                        channel=channel['id'],
                        limit=5
                    )
                    
                    if messages_response['ok']:
                        messages = messages_response['messages']
                        
                        # Look for system messages about calls/huddles
                        for message in messages:
                            if message.get('subtype') in ['huddle_start', 'call_started']:
                                self.handle_detected_huddle(workspace, channel, message)
                                active_calls_found += 1
                                
                except Exception as e:
                    # Skip channels we can't access
                    continue
            
            if active_calls_found > 0:
                self.stdout.write(
                    self.style.SUCCESS(f'🎙️ Found {active_calls_found} active calls in {workspace.team_name}')
                )
            
        except Exception as e:
            logger.error(f"❌ Error checking workspace {workspace.team_name}: {str(e)}")

    def handle_detected_huddle(self, workspace, channel, message):
        """Handle a detected huddle"""
        from slack_bot.models import SlackHuddle
        from django.utils import timezone
        import uuid
        
        # Create huddle entry
        huddle_id = f"auto-{uuid.uuid4().hex[:8]}"
        
        huddle, created = SlackHuddle.objects.get_or_create(
            workspace=workspace,
            channel_id=channel['id'],
            started_at__gte=timezone.now() - timezone.timedelta(minutes=5),  # Recent huddles
            defaults={
                'huddle_id': huddle_id,
                'channel_name': channel['name'],
                'started_at': timezone.now(),
                'status': 'active',
                'participants': [message.get('user', '')],
                'participant_count': 1
            }
        )
        
        if created:
            self.stdout.write(
                self.style.SUCCESS(f'🎙️ AUTO-DETECTED: New huddle in #{channel["name"]}')
            )
            
            # Auto-create transcription bot
            huddle_service = SlackHuddleService(workspace)
            bot = huddle_service.create_huddle_bot(huddle)
            
            if bot:
                self.stdout.write(
                    self.style.SUCCESS(f'🤖 AUTO-CREATED: Transcription bot for huddle {huddle_id}')
                )
            
            # Notify the channel
            try:
                client = WebClient(token=workspace.bot_access_token)
                client.chat_postMessage(
                    channel=channel['id'],
                    text="🎙️ *Automatic transcription started!* I'm now recording this huddle and will provide a transcript when it ends.",
                    as_user=True
                )
            except:
                pass  # Don't fail if we can't post message
