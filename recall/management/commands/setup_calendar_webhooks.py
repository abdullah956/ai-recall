from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from recall.models import CalendarIntegration
from recall.services import GoogleCalendarService
import logging

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Set up Google Calendar webhook channels for all active users'

    def add_arguments(self, parser):
        parser.add_argument(
            '--user-id',
            type=int,
            help='Set up webhook for specific user ID only',
        )
        parser.add_argument(
            '--webhook-url',
            type=str,
            help='Override webhook URL (useful for development with ngrok)',
        )

    def handle(self, *args, **options):
        User = get_user_model()
        
        if options['user_id']:
            # Set up webhook for specific user
            try:
                user = User.objects.get(id=options['user_id'])
                success = self.setup_user_webhook(user, options.get('webhook_url'))
                if success:
                    self.stdout.write(
                        self.style.SUCCESS(f'✅ Successfully set up webhook for user {user.email}')
                    )
                else:
                    self.stdout.write(
                        self.style.ERROR(f'❌ Failed to set up webhook for user {user.email}')
                    )
            except User.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f'❌ User with ID {options["user_id"]} not found')
                )
        else:
            # Set up webhooks for all active users
            integrations = CalendarIntegration.objects.filter(is_active=True).select_related('user')
            
            if not integrations:
                self.stdout.write(
                    self.style.WARNING('⚠️ No active calendar integrations found')
                )
                return
            
            success_count = 0
            total_count = len(integrations)
            
            for integration in integrations:
                user = integration.user
                if user.google_access_token:  # Only for users with valid Google tokens
                    success = self.setup_user_webhook(user, options.get('webhook_url'))
                    if success:
                        success_count += 1
                        self.stdout.write(f'✅ Set up webhook for {user.email}')
                    else:
                        self.stdout.write(f'❌ Failed to set up webhook for {user.email}')
                else:
                    self.stdout.write(f'⚠️ Skipping {user.email} (no Google token)')
            
            self.stdout.write(
                self.style.SUCCESS(f'\n🎉 Webhook setup completed: {success_count}/{total_count} successful')
            )

    def setup_user_webhook(self, user, webhook_url=None):
        """Set up Google Calendar webhook for a specific user"""
        try:
            if not user.is_google_token_valid:
                self.stdout.write(f'⚠️ Google token expired for {user.email}')
                return False
            
            calendar_service = GoogleCalendarService(user)
            
            # Create webhook channel
            channel_info = calendar_service.create_webhook_channel('primary', webhook_url)
            
            if channel_info:
                self.stdout.write(f'   - Channel ID: {channel_info.get("id")}')
                self.stdout.write(f'   - Resource ID: {channel_info.get("resourceId")}')
                self.stdout.write(f'   - Expiration: {channel_info.get("expiration")}')
                return True
            else:
                return False
                
        except Exception as e:
            self.stdout.write(f'❌ Error setting up webhook for {user.email}: {str(e)}')
            return False
