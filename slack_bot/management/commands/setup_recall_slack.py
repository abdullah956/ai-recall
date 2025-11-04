from django.core.management.base import BaseCommand
from slack_bot.models import SlackWorkspace
from slack_bot.services_recall_slack import RecallSlackHuddleService

class Command(BaseCommand):
    help = 'Set up REAL Recall.ai Slack Huddle integration'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('🤖 Setting up REAL Recall.ai Slack Integration'))
        self.stdout.write('')
        
        # Get workspace
        try:
            workspace = SlackWorkspace.objects.get(team_id='T02JB2YRJAY')
            service = RecallSlackHuddleService(workspace)
            
            self.stdout.write(self.style.SUCCESS(f'✅ Found workspace: {workspace.team_name}'))
            
            # Set up workspace for Recall.ai
            bot_email = service.setup_workspace_for_recall()
            
            if bot_email:
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('🎯 NEXT STEPS:'))
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('1. **Invite Bot to Slack Workspace**'))
                self.stdout.write(self.style.SUCCESS(f'   Email: {bot_email}'))
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('   Steps:'))
                self.stdout.write(self.style.SUCCESS('   - Go to your Slack workspace'))
                self.stdout.write(self.style.SUCCESS('   - Click "Invite people to workspace"'))
                self.stdout.write(self.style.SUCCESS(f'   - Add email: {bot_email}'))
                self.stdout.write(self.style.SUCCESS('   - Send invitation'))
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('2. **Set up DNS Records**'))
                self.stdout.write(self.style.SUCCESS('   - Go to Recall.ai dashboard'))
                self.stdout.write(self.style.SUCCESS('   - Add domain: tenex.ai'))
                self.stdout.write(self.style.SUCCESS('   - Add generated DNS records to your domain'))
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('3. **Register Webhook**'))
                self.stdout.write(self.style.SUCCESS('   - Add webhook URL in Recall.ai dashboard:'))
                self.stdout.write(self.style.SUCCESS('   - https://your-domain.com/api/v1/slack-bot/webhooks/recall/slack-team/'))
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('🎉 Once complete, huddles will be automatically transcribed!'))
                
                # Also send invitation instructions to Slack
                service.invite_bot_to_workspace()
                self.stdout.write('')
                self.stdout.write(self.style.SUCCESS('📨 Invitation instructions sent to your Slack workspace!'))
            
        except SlackWorkspace.DoesNotExist:
            self.stdout.write(self.style.ERROR('❌ Workspace not found. Run create_workspace first.'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ Error: {str(e)}'))

