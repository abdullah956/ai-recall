from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import datetime, timedelta
import json
import random

from recall.services import GoogleCalendarService, RecallAIService
from recall.models import CalendarIntegration, MeetingBot

User = get_user_model()


class Command(BaseCommand):
    help = 'Create a test calendar event with a real meeting URL for testing Recall.ai integration'

    def add_arguments(self, parser):
        parser.add_argument(
            '--user-email',
            type=str,
            required=True,
            help='Email of the user to create the event for'
        )
        parser.add_argument(
            '--meeting-type',
            type=str,
            choices=['zoom', 'meet', 'teams', 'webex'],
            default='meet',
            help='Type of meeting platform (default: meet)'
        )
        parser.add_argument(
            '--title',
            type=str,
            default='Test Meeting for Recall.ai Integration',
            help='Title of the meeting'
        )
        parser.add_argument(
            '--duration',
            type=int,
            default=60,
            help='Duration of the meeting in minutes (default: 60)'
        )
        parser.add_argument(
            '--start-time',
            type=str,
            help='Start time in format YYYY-MM-DD HH:MM (default: 10 minutes from now)'
        )
        parser.add_argument(
            '--description',
            type=str,
            default='This is a test meeting created to test the Recall.ai integration system.',
            help='Meeting description'
        )
        parser.add_argument(
            '--attendees',
            type=str,
            nargs='*',
            help='List of attendee email addresses'
        )
        parser.add_argument(
            '--create-bot',
            action='store_true',
            help='Automatically create a Recall.ai bot for this meeting'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be created without actually creating the event'
        )

    def handle(self, *args, **options):
        user_email = options['user_email']
        meeting_type = options['meeting_type']
        title = options['title']
        duration = options['duration']
        start_time_str = options['start_time']
        description = options['description']
        attendees = options['attendees'] or []
        create_bot = options['create_bot']
        dry_run = options['dry_run']

        try:
            # Get the user
            user = User.objects.get(email=user_email)
            if not user.google_access_token:
                raise CommandError(f'User {user_email} does not have Google Calendar connected. Please complete OAuth first.')

            # Parse start time
            if start_time_str:
                try:
                    start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M')
                    start_time = timezone.make_aware(start_time)
                except ValueError:
                    raise CommandError('Invalid start time format. Use YYYY-MM-DD HH:MM')
            else:
                # Default to 10 minutes from now
                start_time = timezone.now() + timedelta(minutes=10)

            end_time = start_time + timedelta(minutes=duration)

            # Generate meeting URL based on type
            meeting_url = self._generate_meeting_url(meeting_type)

            # Create event data
            event_data = self._create_event_data(
                title, description, start_time, end_time, meeting_url, attendees
            )

            if dry_run:
                self._show_dry_run_info(event_data, meeting_url, create_bot)
                return

            # Create the calendar event
            self.stdout.write('Creating calendar event...')
            google_service = GoogleCalendarService(user=user)
            created_event = google_service.create_calendar_event(event_data)

            if not created_event:
                raise CommandError('Failed to create calendar event')

            self.stdout.write(
                self.style.SUCCESS(f'✅ Calendar event created successfully!')
            )
            self.stdout.write(f'   Event ID: {created_event["id"]}')
            self.stdout.write(f'   Event URL: {created_event.get("htmlLink", "N/A")}')
            self.stdout.write(f'   Meeting URL: {meeting_url}')

            # Create calendar integration if it doesn't exist
            calendar_integration, created = CalendarIntegration.objects.get_or_create(
                user=user,
                calendar_id='primary',
                defaults={
                    'calendar_name': 'Primary Calendar',
                    'auto_record_meetings': True
                }
            )

            if created:
                self.stdout.write('✅ Calendar integration created')

            # Create Recall.ai bot if requested
            if create_bot:
                self._create_recall_bot(user, meeting_url, title, created_event['id'])

            self.stdout.write(
                self.style.SUCCESS(
                    f'\n🎉 Test meeting setup complete!\n\n'
                    f'Meeting Details:\n'
                    f'  Title: {title}\n'
                    f'  Start: {start_time.strftime("%Y-%m-%d %H:%M %Z")}\n'
                    f'  Duration: {duration} minutes\n'
                    f'  Meeting URL: {meeting_url}\n'
                    f'  Calendar Event: {created_event.get("htmlLink", "N/A")}\n'
                )
            )

        except User.DoesNotExist:
            raise CommandError(f'User with email {user_email} not found')
        except Exception as e:
            raise CommandError(f'Error creating test meeting: {str(e)}')

    def _generate_meeting_url(self, meeting_type):
        """Generate a realistic-looking meeting URL for testing"""
        meeting_urls = {
            'zoom': [
                'https://zoom.us/j/1234567890?pwd=abcdefghijklmnop',
                'https://zoom.us/j/9876543210?pwd=qrstuvwxyzabcdef',
                'https://zoom.us/j/5555555555?pwd=testmeeting123456'
            ],
            'meet': [
                'https://meet.google.com/abc-defg-hij',
                'https://meet.google.com/xyz-test-123',
                'https://meet.google.com/demo-meet-test'
            ],
            'teams': [
                'https://teams.microsoft.com/l/meetup-join/19%3ameeting_test123',
                'https://teams.microsoft.com/l/meetup-join/19%3ademo_meeting456',
                'https://teams.microsoft.com/l/meetup-join/19%3atest_recall_integration'
            ],
            'webex': [
                'https://company.webex.com/meet/test123',
                'https://demo.webex.com/meet/recalltest',
                'https://testing.webex.com/meet/integration'
            ]
        }
        return random.choice(meeting_urls[meeting_type])

    def _create_event_data(self, title, description, start_time, end_time, meeting_url, attendees):
        """Create Google Calendar event data structure"""
        # Add meeting URL to description
        full_description = f"{description}\n\nJoin the meeting:\n{meeting_url}"

        event_data = {
            'summary': title,
            'description': full_description,
            'start': {
                'dateTime': start_time.isoformat(),
                'timeZone': str(start_time.tzinfo)
            },
            'end': {
                'dateTime': end_time.isoformat(),
                'timeZone': str(end_time.tzinfo)
            },
            'conferenceData': {
                'createRequest': {
                    'requestId': f'test-meeting-{int(timezone.now().timestamp())}',
                    'conferenceSolutionKey': {
                        'type': 'hangoutsMeet'
                    }
                }
            },
            'attendees': [{'email': email} for email in attendees],
            'reminders': {
                'useDefault': False,
                'overrides': [
                    {'method': 'email', 'minutes': 24 * 60},  # 1 day before
                    {'method': 'popup', 'minutes': 10}        # 10 minutes before
                ]
            },
            'guestsCanInviteOthers': True,
            'guestsCanModify': False,
            'guestsCanSeeOtherGuests': True
        }

        # Add location for non-Google Meet meetings
        if 'meet.google.com' not in meeting_url:
            event_data['location'] = meeting_url

        return event_data

    def _create_recall_bot(self, user, meeting_url, title, event_id):
        """Create a Recall.ai bot for the meeting"""
        try:
            self.stdout.write('Creating Recall.ai bot...')
            recall_service = RecallAIService()
            
            # Create bot with enhanced configuration
            bot_data = recall_service.create_bot(
                meeting_url=meeting_url,
                user_preferences={
                    'bot_name': f'Tenex Test Bot - {title}',
                    'recording_mode': 'audio_and_video',
                    'transcription_options': {
                        'provider': 'recall',
                        'language': 'en',
                        'detect_language': True,
                        'enable_speaker_detection': True,
                        'enable_sentiment_analysis': True
                    }
                }
            )

            if bot_data:
                # Save bot to database with UUID
                import uuid
                bot_uuid = None
                try:
                    bot_uuid = uuid.UUID(bot_data['id'])
                except (ValueError, TypeError):
                    self.stdout.write(
                        self.style.WARNING(f'⚠️  Invalid UUID format for bot ID: {bot_data["id"]}')
                    )
                
                meeting_bot = MeetingBot.objects.create(
                    user=user,
                    recall_bot_id=bot_data['id'],
                    recall_bot_uuid=bot_uuid,
                    meeting_url=meeting_url,
                    meeting_title=title,
                    calendar_event_id=event_id,
                    bot_config=bot_data,
                    status='created'
                )

                self.stdout.write(
                    self.style.SUCCESS(f'✅ Recall.ai bot created successfully!')
                )
                self.stdout.write(f'   Bot ID: {bot_data["id"]}')
                self.stdout.write(f'   Bot Status: {bot_data.get("status", "created")}')
            else:
                self.stdout.write(
                    self.style.WARNING('⚠️  Failed to create Recall.ai bot')
                )

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'❌ Error creating Recall.ai bot: {str(e)}')
            )

    def _show_dry_run_info(self, event_data, meeting_url, create_bot):
        """Show what would be created in dry-run mode"""
        self.stdout.write(
            self.style.WARNING('🔍 DRY RUN MODE - No actual changes will be made\n')
        )
        
        self.stdout.write('Calendar Event Data:')
        self.stdout.write(json.dumps(event_data, indent=2, default=str))
        
        self.stdout.write(f'\nMeeting URL: {meeting_url}')
        
        if create_bot:
            self.stdout.write('\n✅ Recall.ai bot would be created')
        else:
            self.stdout.write('\n❌ Recall.ai bot would NOT be created (use --create-bot flag)')
        
        self.stdout.write(
            self.style.SUCCESS('\nTo create this event for real, run the command without --dry-run')
        )
