from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.conf import settings
from slack_bot.models import SlackWorkspace
from slack_sdk import WebClient

User = get_user_model()

class Command(BaseCommand):
    help = 'Create Slack workspace integration directly'

    def handle(self, *args, **options):
        # Get bot token from environment variables
        access_token = settings.SLACK_BOT_TOKEN
        
        try:
            # Initialize Slack client
            client = WebClient(token=access_token)
            
            # Get auth test to get basic info
            auth_test = client.auth_test()
            
            if not auth_test['ok']:
                self.stdout.write(self.style.ERROR(f'❌ Auth failed: {auth_test["error"]}'))
                return
            
            team_id = auth_test['team_id']
            team_name = auth_test['team']
            user_id = auth_test['user_id']
            
            # Get or create admin user
            user, created = User.objects.get_or_create(
                email='admin@tenex.ai',
                defaults={
                    'first_name': 'Admin',
                    'last_name': 'User',
                    'is_superuser': True,
                    'is_staff': True,
                    'is_active': True,
                }
            )
            if created:
                user.set_password('admin123')
                user.save()
                self.stdout.write(self.style.SUCCESS(f'✅ Created admin user: admin@tenex.ai / admin123'))
            
            # Create or update workspace
            workspace, created = SlackWorkspace.objects.get_or_create(
                team_id=team_id,
                defaults={
                    'user': user,
                    'team_name': team_name,
                    'team_domain': f'{team_name.lower()}.slack.com',
                    'bot_access_token': access_token,
                    'user_access_token': access_token,
                    'bot_user_id': user_id,
                    'bot_scopes': 'channels:read,chat:write,users:read,calls:read',
                    'is_active': True,
                    'auto_transcribe_huddles': True,
                }
            )
            
            if created:
                self.stdout.write(self.style.SUCCESS(f'✅ Created Slack workspace: {workspace.team_name}'))
            else:
                # Update tokens
                workspace.bot_access_token = access_token
                workspace.user_access_token = access_token
                workspace.is_active = True
                workspace.save()
                self.stdout.write(self.style.SUCCESS(f'✅ Updated Slack workspace: {workspace.team_name}'))
            
            # Test the connection
            channels = client.conversations_list(types="public_channel", limit=5)
            channel_count = len(channels['channels'])
            
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🎉 SLACK WORKSPACE CONNECTED SUCCESSFULLY!'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'📊 Workspace Details:'))
            self.stdout.write(self.style.SUCCESS(f'   - Name: {workspace.team_name}'))
            self.stdout.write(self.style.SUCCESS(f'   - Team ID: {workspace.team_id}'))
            self.stdout.write(self.style.SUCCESS(f'   - Bot User: {workspace.bot_user_id}'))
            self.stdout.write(self.style.SUCCESS(f'   - Channels: {channel_count}'))
            self.stdout.write(self.style.SUCCESS(f'   - Auto Transcribe: {workspace.auto_transcribe_huddles}'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🤖 Ready for huddle transcription!'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🚀 Next Steps:'))
            self.stdout.write(self.style.SUCCESS(f'   1. Start a huddle in any Slack channel'))
            self.stdout.write(self.style.SUCCESS(f'   2. Use /transcribe-huddle command'))
            self.stdout.write(self.style.SUCCESS(f'   3. Get automatic transcripts!'))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Error: {str(e)}'))
