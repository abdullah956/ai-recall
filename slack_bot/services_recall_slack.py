"""
REAL Recall.ai Slack Huddle Integration Service
Based on official documentation: https://docs.recall.ai/docs/slack-huddle-bots-integration-guide
"""

import logging
import requests
from django.conf import settings
from django.utils import timezone
from slack_sdk import WebClient
from .models import SlackWorkspace, SlackHuddle, SlackHuddleBot

logger = logging.getLogger(__name__)

class RecallSlackHuddleService:
    """Service for REAL Recall.ai Slack Huddle integration using email-based bot invites"""
    
    def __init__(self, workspace: SlackWorkspace):
        self.workspace = workspace
        self.recall_api_key = settings.RECALL_AI_API_KEY
        self.recall_base_url = settings.RECALL_AI_BASE_URL or "https://api.recall.ai"
    
    def setup_workspace_for_recall(self):
        """Set up workspace for Recall.ai Slack integration"""
        try:
            # Step 1: Use the configured bot email from environment
            from django.conf import settings
            bot_email = getattr(settings, 'SLACK_BOT_EMAIL', 'slack-bot@bot.usematter.ai')
            
            # Step 2: Store bot email in workspace
            self.workspace.recall_bot_email = bot_email
            self.workspace.recall_bot_invited = False
            self.workspace.save()
            
            logger.info(f"✅ Workspace setup complete for Recall.ai integration")
            logger.info(f"📧 Bot email: {bot_email}")
            logger.info(f"🎯 Next step: Invite {bot_email} to your Slack workspace")
            
            return bot_email
            
        except Exception as e:
            logger.error(f"❌ Error setting up workspace for Recall.ai: {str(e)}")
            return None
    
    def invite_bot_to_workspace(self):
        """Send instructions to invite Recall.ai bot to workspace"""
        try:
            bot_email = self.workspace.recall_bot_email
            if not bot_email:
                bot_email = self.setup_workspace_for_recall()
            
            # Post message to general channel with invitation instructions
            client = WebClient(token=self.workspace.bot_access_token)
            
            message = f"""🤖 **Tenex Transcription Bot Setup**

📧 **Invite this email to your workspace**: `{bot_email}`

**Steps to enable automatic huddle transcription:**
1. Go to your Slack workspace settings
2. Click "Invite people to workspace" 
3. Add email: `{bot_email}`
4. Send invitation

**Once the bot joins:**
✅ It will automatically join huddles when invited
✅ Real-time transcription will start
✅ AI summaries will be posted when huddles end

*Powered by Recall.ai - Official Slack Huddle Integration*"""
            
            # Try to post to general channel
            try:
                channels = client.conversations_list(types="public_channel", limit=10)
                general_channel = None
                
                for channel in channels['channels']:
                    if channel['name'] in ['general', 'random']:
                        general_channel = channel['id']
                        break
                
                if general_channel:
                    client.chat_postMessage(
                        channel=general_channel,
                        text=message,
                        as_user=False
                    )
                    logger.info(f"📨 Posted bot invitation instructions to workspace")
                
            except Exception as e:
                logger.warning(f"Could not post invitation message: {str(e)}")
            
            return bot_email
            
        except Exception as e:
            logger.error(f"❌ Error inviting bot to workspace: {str(e)}")
            return None
    
    def handle_slack_team_webhook(self, event_data):
        """Handle Recall.ai Slack team webhook events"""
        try:
            event_type = event_data.get('event')
            slack_team_data = event_data.get('data', {}).get('slack_team', {})
            slack_team_id = slack_team_data.get('id')
            
            logger.info(f"📨 Received Recall.ai Slack webhook: {event_type} for team {slack_team_id}")
            
            # Find workspace by team ID
            workspace = SlackWorkspace.objects.filter(team_id=slack_team_id).first()
            if not workspace:
                logger.warning(f"⚠️ No workspace found for team ID: {slack_team_id}")
                return False
            
            if event_type == "slack_team.invited":
                # Bot has been invited - activate it
                logger.info(f"🎉 Bot invited to workspace: {workspace.team_name}")
                self.activate_slack_bot(slack_team_id)
                workspace.recall_bot_invited = True
                workspace.save()
                
            elif event_type == "slack_team.active":
                # Bot is active and ready
                logger.info(f"✅ Bot is active in workspace: {workspace.team_name}")
                workspace.recall_bot_active = True
                workspace.save()
                
                # Notify workspace
                self.notify_bot_active(workspace)
                
            elif event_type == "slack_team.access_revoked":
                # Bot access revoked
                logger.info(f"❌ Bot access revoked for workspace: {workspace.team_name}")
                workspace.recall_bot_active = False
                workspace.recall_bot_invited = False
                workspace.save()
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error handling Slack team webhook: {str(e)}")
            return False
    
    def activate_slack_bot(self, slack_team_id):
        """Activate the Recall.ai Slack bot for a team"""
        try:
            url = f"{self.recall_base_url}/api/v2/slack-teams/{slack_team_id}"
            headers = {
                'Authorization': f'Token {self.recall_api_key}',
                'Content-Type': 'application/json'
            }
            data = {
                'bot_name': 'Tenex Transcription Bot'
            }
            
            response = requests.patch(url, headers=headers, json=data)
            
            if response.status_code == 200:
                logger.info(f"✅ Successfully activated Slack bot for team: {slack_team_id}")
                return True
            else:
                logger.error(f"❌ Failed to activate bot: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error activating Slack bot: {str(e)}")
            return False
    
    def notify_bot_active(self, workspace):
        """Notify workspace that bot is active"""
        try:
            client = WebClient(token=workspace.bot_access_token)
            
            message = f"""🎉 **Tenex Transcription Bot is NOW ACTIVE!**

✅ Bot has joined your workspace
🎙️ **Ready for automatic huddle transcription**
🤖 The bot will now automatically join huddles when invited

**How it works:**
1. Start any huddle in any channel
2. Invite the Tenex bot to the huddle
3. Bot joins and starts real-time transcription
4. Get AI summary when huddle ends

**Your huddles will now be automatically transcribed!** 🚀"""
            
            # Try to post to general channel
            channels = client.conversations_list(types="public_channel", limit=10)
            for channel in channels['channels']:
                if channel['name'] in ['general', 'random']:
                    client.chat_postMessage(
                        channel=channel['id'],
                        text=message,
                        as_user=False
                    )
                    break
            
        except Exception as e:
            logger.warning(f"Could not post bot active notification: {str(e)}")
    
    def create_huddle_transcription(self, huddle: SlackHuddle):
        """Set up transcription for a detected huddle"""
        try:
            if not self.workspace.recall_bot_active:
                logger.warning(f"⚠️ Recall.ai bot not active for workspace: {self.workspace.team_name}")
                return None
            
            # Create huddle bot record
            huddle_bot = SlackHuddleBot.objects.create(
                huddle=huddle,
                recall_bot_id=f"recall-slack-{huddle.huddle_id}",
                bot_email=self.workspace.recall_bot_email,
                status='waiting_for_invite',
                invite_sent=False
            )
            
            # Notify channel to invite bot
            self.notify_channel_invite_bot(huddle)
            
            logger.info(f"✅ Huddle transcription setup complete: {huddle.huddle_id}")
            return huddle_bot
            
        except Exception as e:
            logger.error(f"❌ Error creating huddle transcription: {str(e)}")
            return None
    
    def notify_channel_invite_bot(self, huddle):
        """Notify channel to invite the bot to the huddle"""
        try:
            client = WebClient(token=self.workspace.bot_access_token)
            
            message = f"""🎙️ **Huddle Detected!** 

🤖 **To start transcription**: Invite the Tenex bot to this huddle
📧 **Bot email**: `{self.workspace.recall_bot_email}`

**The bot will:**
✅ Join the huddle automatically
✅ Provide real-time transcription  
✅ Post AI summary when huddle ends

*Click the huddle participants and add the bot to start transcription!*"""
            
            client.chat_postMessage(
                channel=huddle.channel_id,
                text=message,
                as_user=False
            )
            
        except Exception as e:
            logger.warning(f"Could not post huddle notification: {str(e)}")
    
    def process_transcript_ready(self, huddle: SlackHuddle, transcript_data: dict):
        """Process transcript when ready from Recall.ai"""
        try:
            from .models import SlackHuddleTranscript
            
            # Extract transcript text from various formats
            transcript_text = self._extract_transcript_text(transcript_data)
            
            if not transcript_text:
                logger.warning(f"⚠️ No transcript text found for huddle: {huddle.huddle_id}")
                return None
            
            # Create transcript record
            transcript = SlackHuddleTranscript.objects.create(
                huddle=huddle,
                transcript_text=transcript_text,
                raw_data=transcript_data,
                status='completed'
            )
            
            # Update huddle status
            huddle.status = 'completed'
            huddle.ended_at = timezone.now()
            huddle.save()
            
            # Post summary to Slack channel if enabled
            if settings.SLACK_POST_SUMMARIES:
                self.post_transcript_summary(huddle, transcript)
            
            logger.info(f"✅ Processed transcript for huddle: {huddle.huddle_id}")
            return transcript
            
        except Exception as e:
            logger.error(f"❌ Error processing transcript for huddle {huddle.huddle_id}: {str(e)}")
            return None
    
    def _extract_transcript_text(self, transcript_data):
        """Extract transcript text from various Recall.ai formats"""
        try:
            if isinstance(transcript_data, str):
                return transcript_data
            
            if isinstance(transcript_data, dict):
                # Try different keys
                for key in ['transcript', 'text', 'content']:
                    if key in transcript_data:
                        return transcript_data[key]
                
                # Try structured format
                if 'words' in transcript_data:
                    words = transcript_data['words']
                    return ' '.join([word.get('text', '') for word in words if isinstance(word, dict)])
            
            if isinstance(transcript_data, list):
                # Handle list of transcript segments
                text_parts = []
                for item in transcript_data:
                    if isinstance(item, dict):
                        if 'text' in item:
                            text_parts.append(item['text'])
                        elif 'words' in item:
                            words = item['words']
                            for word in words:
                                if isinstance(word, dict) and 'text' in word:
                                    text_parts.append(word['text'])
                return ' '.join(text_parts)
            
            return str(transcript_data)
            
        except Exception as e:
            logger.error(f"Error extracting transcript text: {str(e)}")
            return ""
    
    def post_transcript_summary(self, huddle: SlackHuddle, transcript: 'SlackHuddleTranscript'):
        """Post transcript summary to Slack channel"""
        try:
            client = WebClient(token=self.workspace.bot_access_token)
            
            # Create summary message
            summary = f"""🎙️ **Huddle Transcript Summary**
            
**Duration**: {self._format_duration(huddle.started_at, huddle.ended_at)}
**Participants**: {huddle.participant_count} people
**Channel**: #{huddle.channel_name}

**Transcript Preview**:
{transcript.transcript_text[:500]}{"..." if len(transcript.transcript_text) > 500 else ""}

*Full transcript available in your dashboard*"""
            
            client.chat_postMessage(
                channel=huddle.channel_id,
                text=summary,
                as_user=False
            )
            
            logger.info(f"✅ Posted transcript summary for huddle: {huddle.huddle_id}")
            
        except Exception as e:
            logger.warning(f"Could not post transcript summary: {str(e)}")
    
    def _format_duration(self, start_time, end_time):
        """Format duration between two timestamps"""
        try:
            if not end_time:
                return "Unknown"
            
            duration = end_time - start_time
            minutes = int(duration.total_seconds() / 60)
            seconds = int(duration.total_seconds() % 60)
            
            if minutes > 0:
                return f"{minutes}m {seconds}s"
            else:
                return f"{seconds}s"
                
        except Exception:
            return "Unknown"
    
    def process_huddle_started(self, event: dict):
        """Process huddle started event from Slack"""
        try:
            # Extract event data
            channel_id = event.get('channel')
            user_id = event.get('user')
            
            if not channel_id:
                logger.warning("No channel ID in huddle started event")
                return None
            
            # Create huddle record
            huddle_id = f"huddle-{int(timezone.now().timestamp())}"
            
            huddle = SlackHuddle.objects.create(
                workspace=self.workspace,
                huddle_id=huddle_id,
                channel_id=channel_id,
                channel_name=f"channel-{channel_id}",
                started_at=timezone.now(),
                status='active',
                participants=[user_id] if user_id else [],
                participant_count=1 if user_id else 0
            )
            
            # Set up transcription
            self.create_huddle_transcription(huddle)
            
            logger.info(f"✅ Processed huddle started: {huddle_id}")
            return huddle
            
        except Exception as e:
            logger.error(f"❌ Error processing huddle started: {str(e)}")
            return None
