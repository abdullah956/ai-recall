from django.core.management.base import BaseCommand
from django.conf import settings
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

class Command(BaseCommand):
    help = 'Test Slack connection'

    def handle(self, *args, **options):
        # Get bot token from environment variables
        token = settings.SLACK_BOT_TOKEN
        
        try:
            client = WebClient(token=token)
            
            # Test auth
            response = client.auth_test()
            if response["ok"]:
                self.stdout.write(self.style.SUCCESS('✅ Token is valid!'))
                self.stdout.write(self.style.SUCCESS(f'   Bot User: {response.get("user")}'))
                self.stdout.write(self.style.SUCCESS(f'   Team: {response.get("team")}'))
                self.stdout.write(self.style.SUCCESS(f'   User ID: {response.get("user_id")}'))
                self.stdout.write(self.style.SUCCESS(f'   Team ID: {response.get("team_id")}'))
                
                # Test listing channels
                channels = client.conversations_list(types="public_channel", limit=5)
                if channels["ok"]:
                    self.stdout.write(self.style.SUCCESS(f'📺 Found {len(channels["channels"])} channels:'))
                    for channel in channels["channels"][:3]:
                        self.stdout.write(self.style.SUCCESS(f'   - #{channel["name"]} ({channel["id"]})'))
                
                # Test posting a message to general (if it exists)
                try:
                    general_channel = None
                    for channel in channels["channels"]:
                        if channel["name"] == "general":
                            general_channel = channel["id"]
                            break
                    
                    if general_channel:
                        message_result = client.chat_postMessage(
                            channel=general_channel,
                            text="🤖 Hello! Tenex Huddle Bot is now connected and ready to transcribe huddles!"
                        )
                        if message_result["ok"]:
                            self.stdout.write(self.style.SUCCESS('✅ Successfully posted test message to #general!'))
                        else:
                            self.stdout.write(self.style.ERROR(f'❌ Failed to post message: {message_result["error"]}'))
                    else:
                        self.stdout.write(self.style.WARNING('⚠️ No #general channel found for test message'))
                        
                except SlackApiError as e:
                    self.stdout.write(self.style.WARNING(f'⚠️ Could not post test message: {e.response["error"]}'))
                
            else:
                self.stdout.write(self.style.ERROR(f'❌ Auth test failed: {response["error"]}'))
                
        except SlackApiError as e:
            self.stdout.write(self.style.ERROR(f'❌ Slack API Error: {e.response["error"]}'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Error: {str(e)}'))
