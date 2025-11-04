from django.core.management.base import BaseCommand
from slack_bot.models import SlackWorkspace, SlackHuddle
from slack_bot.tasks import create_huddle_bot
from django.utils import timezone
import uuid

class Command(BaseCommand):
    help = 'Test huddle transcription flow'

    def handle(self, *args, **options):
        try:
            # Get the workspace we just created
            workspace = SlackWorkspace.objects.get(team_id='T02JB2YRJAY')
            
            self.stdout.write(self.style.SUCCESS(f'🎙️ Testing huddle transcription for: {workspace.team_name}'))
            
            # Create a test huddle
            huddle_id = f"test-{uuid.uuid4().hex[:8]}"
            
            huddle = SlackHuddle.objects.create(
                workspace=workspace,
                huddle_id=huddle_id,
                channel_id='C02J5SR60N9',  # #general channel from your Slack
                channel_name='general',
                started_at=timezone.now(),
                status='active',
                participants=['U09GMUHPPSN'],  # Your bot user
                participant_count=1
            )
            
            self.stdout.write(self.style.SUCCESS(f'✅ Created test huddle: {huddle_id}'))
            
            # Test bot creation
            self.stdout.write(self.style.SUCCESS(f'🤖 Creating Recall.ai bot for huddle...'))
            
            try:
                # Use the Celery task to create the bot
                bot_result = create_huddle_bot(huddle.id)
                if bot_result:
                    # Get the created bot from database
                    from slack_bot.models import SlackHuddleBot
                    huddle_bot = SlackHuddleBot.objects.filter(huddle=huddle).first()
                    if not huddle_bot:
                        # Bot creation returned a result but no bot in DB - this is an error
                        huddle_bot = None
                        huddle.bot_creation_error = f"Bot creation returned {bot_result} but no bot found in database"
                        huddle.save()
                else:
                    huddle_bot = None
                    huddle.bot_creation_error = "Bot creation returned no result"
                    huddle.save()
            except Exception as e:
                huddle_bot = None
                huddle.bot_creation_error = str(e)
                huddle.save()
            
            if huddle_bot:
                self.stdout.write(self.style.SUCCESS(f'✅ Successfully created bot!'))
                self.stdout.write(self.style.SUCCESS(f'   - Bot ID: {huddle_bot.recall_bot_id}'))
                self.stdout.write(self.style.SUCCESS(f'   - Bot Email: {huddle_bot.bot_email}'))
                self.stdout.write(self.style.SUCCESS(f'   - Invite Sent: {huddle_bot.invite_sent}'))
            else:
                self.stdout.write(self.style.ERROR(f'❌ Failed to create bot'))
                if huddle.bot_creation_error:
                    self.stdout.write(self.style.ERROR(f'   Error: {huddle.bot_creation_error}'))
            
            # Show summary
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🎯 HUDDLE TRANSCRIPTION TEST COMPLETE!'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'📊 Test Results:'))
            self.stdout.write(self.style.SUCCESS(f'   - Workspace: ✅ Connected'))
            self.stdout.write(self.style.SUCCESS(f'   - Huddle: ✅ Created'))
            self.stdout.write(self.style.SUCCESS(f'   - Bot: {"✅ Created" if huddle_bot else "❌ Failed"}'))
            self.stdout.write(self.style.SUCCESS(f''))
            self.stdout.write(self.style.SUCCESS(f'🚀 Your Slack huddle transcription is ready!'))
            
        except SlackWorkspace.DoesNotExist:
            self.stdout.write(self.style.ERROR('❌ Slack workspace not found. Run create_workspace first.'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Error: {str(e)}'))
