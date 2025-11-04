from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.conf import settings
from slack_bot.models import SlackWorkspace
from slack_sdk import WebClient
import os

User = get_user_model()

class Command(BaseCommand):
    help = 'Setup Slack workspace integration with your tokens'

    def handle(self, *args, **options):
        # Get Slack app credentials from environment variables
        client_id = settings.SLACK_CLIENT_ID
        client_secret = settings.SLACK_CLIENT_SECRET
        signing_secret = settings.SLACK_SIGNING_SECRET
        
        # Get bot token from environment variables
        access_token = settings.SLACK_BOT_TOKEN
        
        if not access_token:
            self.stdout.write(self.style.WARNING('⚠️ You need to install the app to your workspace first!'))
            self.stdout.write(self.style.SUCCESS('📋 Your app credentials:'))
            self.stdout.write(self.style.SUCCESS(f'   Client ID: {client_id}'))
            self.stdout.write(self.style.SUCCESS(f'   Client Secret: {client_secret}'))
            self.stdout.write(self.style.SUCCESS(f'   Signing Secret: {signing_secret}'))
            self.stdout.write(self.style.SUCCESS(''))
            self.stdout.write(self.style.SUCCESS('🚀 Next steps:'))
            self.stdout.write(self.style.SUCCESS('   1. Go to OAuth & Permissions in your Slack app'))
            self.stdout.write(self.style.SUCCESS('   2. Add these Bot Token Scopes:'))
            self.stdout.write(self.style.SUCCESS('      - channels:read'))
            self.stdout.write(self.style.SUCCESS('      - chat:write'))
            self.stdout.write(self.style.SUCCESS('      - users:read'))
            self.stdout.write(self.style.SUCCESS('      - calls:read'))
            self.stdout.write(self.style.SUCCESS('   3. Click "Install to Workspace"'))
            self.stdout.write(self.style.SUCCESS('   4. Copy the Bot User OAuth Token (xoxb-...)'))
            self.stdout.write(self.style.SUCCESS('   5. Add it to your .env file as SLACK_BOT_TOKEN'))
            self.stdout.write(self.style.SUCCESS('   6. Run this command again'))
            return
        
        if not access_token:
            self.stdout.write(self.style.ERROR('No Slack access token found'))
            return

        try:
            # Initialize Slack client
            client = WebClient(token=access_token)
            
            # Get team info
            team_info = client.team_info()
            team_data = team_info['team']
            
            # Get auth test to get bot info
            auth_test = client.auth_test()
            
            # Get or create superuser
            user, created = User.objects.get_or_create(
                email='admin@tenex.ai',
                defaults={
                    'username': 'admin',
                    'is_superuser': True,
                    'is_staff': True,
                }
            )
            if created:
                user.set_password('admin123')
                user.save()
                self.stdout.write(self.style.SUCCESS(f'Created admin user: admin@tenex.ai / admin123'))
            
            # Create or update workspace
            workspace, created = SlackWorkspace.objects.get_or_create(
                team_id=team_data['id'],
                defaults={
                    'user': user,
                    'team_name': team_data['name'],
                    'team_domain': team_data.get('domain', ''),
                    'bot_access_token': access_token,
                    'user_access_token': access_token,
                    'bot_user_id': auth_test.get('user_id', ''),
                    'bot_scopes': 'channels:read,chat:write,users:read',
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
            
            self.stdout.write(self.style.SUCCESS(f'🎉 Successfully connected to Slack!'))
            self.stdout.write(self.style.SUCCESS(f'   - Workspace: {workspace.team_name}'))
            self.stdout.write(self.style.SUCCESS(f'   - Team ID: {workspace.team_id}'))
            self.stdout.write(self.style.SUCCESS(f'   - Bot User: {workspace.bot_user_id}'))
            self.stdout.write(self.style.SUCCESS(f'   - Channels found: {channel_count}'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🤖 Your Slack workspace is ready for huddle transcription!'))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Error setting up Slack: {str(e)}'))
