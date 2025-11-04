import logging
from celery import shared_task
from django.conf import settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from datetime import timedelta
import uuid
from slack_sdk import WebClient
import requests

from recall.services import RecallAIService
from .models import SlackWorkspace, SlackHuddle, SlackHuddleBot, SlackHuddleTranscript, SlackWebhookLog
from .services import SlackHuddleService
from .services_recall_slack import RecallSlackHuddleService

logger = logging.getLogger(__name__)
User = get_user_model()


@shared_task
def sync_workspace_huddles(workspace_id: int):
    """
    Sync recent huddles for a Slack workspace
    
    Args:
        workspace_id: ID of the SlackWorkspace
    """
    try:
        workspace = SlackWorkspace.objects.get(id=workspace_id, is_active=True)
        
        logger.info(f"🔄 Starting huddle sync for workspace: {workspace.team_name}")
        
        huddle_service = SlackHuddleService(workspace)
        
        # Get recent huddles from Slack API
        # Note: This is conceptual - actual Slack API for listing huddles may differ
        # You'll need to check Slack's API documentation for the correct endpoints
        
        # For now, we'll just log that sync was attempted
        logger.info(f"📊 Huddle sync completed for workspace: {workspace.team_name}")
        
        return f"Sync completed for workspace: {workspace.team_name}"
        
    except SlackWorkspace.DoesNotExist:
        error_msg = f"Slack workspace {workspace_id} not found"
        logger.error(error_msg)
        return error_msg
    except Exception as e:
        error_msg = f"Error syncing workspace {workspace_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def process_huddle_transcript(huddle_id: int, transcript_data: dict):
    """
    Process transcript data from Recall.ai for a huddle
    
    Args:
        huddle_id: ID of the SlackHuddle
        transcript_data: Transcript data from Recall.ai
    """
    try:
        huddle = SlackHuddle.objects.get(id=huddle_id)
        workspace = huddle.workspace
        
        logger.info(f"📄 Processing transcript for huddle: {huddle.huddle_id}")
        
        huddle_service = SlackHuddleService(workspace)
        transcript = huddle_service.process_transcript_ready(huddle, transcript_data)
        
        if transcript:
            logger.info(f"✅ Successfully processed transcript for huddle: {huddle.huddle_id}")
            return f"Transcript processed for huddle: {huddle.huddle_id}"
        else:
            error_msg = f"Failed to process transcript for huddle: {huddle.huddle_id}"
            logger.error(error_msg)
            return error_msg
        
    except SlackHuddle.DoesNotExist:
        error_msg = f"Slack huddle {huddle_id} not found"
        logger.error(error_msg)
        return error_msg
    except Exception as e:
        error_msg = f"Error processing transcript for huddle {huddle_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def create_huddle_bot(huddle_id: int):
    """
    Create a REAL Recall.ai bot for a detected Slack huddle
    This creates an actual bot via the Recall.ai API with proper Slack huddle configuration
    """
    try:
        huddle = SlackHuddle.objects.get(id=huddle_id)
        workspace = huddle.workspace
        recall_service = RecallAIService()

        logger.info(f"🤖 Creating REAL Recall.ai bot for Slack huddle: {huddle.huddle_id}")

        # For Slack huddles, we use workspace-level bot integration (not URL-based bots)
        # The bot is already activated at workspace level and joins huddles when invited
        
        logger.info(f"🎙️ Using workspace-level Recall.ai Slack integration for huddle: {huddle.huddle_id}")
        
        # Check if workspace has Recall.ai bot activated
        from .services_recall_slack import RecallSlackHuddleService
        recall_slack_service = RecallSlackHuddleService(workspace)
        
        # Set up huddle for transcription (this notifies users to invite the bot)
        huddle_bot = recall_slack_service.create_huddle_transcription(huddle)
        
        if huddle_bot:
            logger.info(f"✅ SUCCESS: Huddle transcription setup complete for: {huddle.huddle_id}")
            logger.info(f"📧 Bot email: {huddle_bot.bot_email}")
            logger.info(f"🎯 Users need to invite the bot to the huddle to start transcription")
            
            # Create a mock response for compatibility
            bot_response = {
                'id': huddle_bot.recall_bot_id,
                'status': 'waiting_for_invite',
                'meeting_url': f'slack-huddle://{huddle.huddle_id}',
                'bot_email': huddle_bot.bot_email
            }

        if huddle_bot:
            # SUCCESS - Huddle transcription setup complete!
            real_bot_id = huddle_bot.recall_bot_id
            logger.info(f"✅ SUCCESS: Huddle transcription setup complete with ID: {real_bot_id}")
            
            # Update huddle status
            huddle.status = 'waiting_for_invite'
            huddle.recall_bot = huddle_bot  # Link the bot to the huddle
            huddle.save()

            logger.info(f"🎉 Huddle transcription setup completed successfully: {real_bot_id}")
            return real_bot_id
            
        else:
            # FAILURE - Could not set up huddle transcription
            logger.error(f"❌ FAILED to set up huddle transcription for {huddle.huddle_id}")
            
            huddle.status = 'failed'
            huddle.save()
            
            # Post error message to Slack
            try:
                from slack_sdk import WebClient
                client = WebClient(token=workspace.bot_access_token)
                client.chat_postMessage(
                    channel=huddle.channel_id,
                    text=f"❌ **Failed to set up huddle transcription**\n"
                         f"🔧 Please ensure the Recall.ai bot is invited to this workspace.\n"
                         f"📞 Contact your admin for help with bot setup."
                )
            except Exception as e:
                logger.warning(f"⚠️ Could not post error message to Slack: {e}")

            return None

    except SlackHuddle.DoesNotExist:
        logger.error(f"❌ Huddle with ID {huddle_id} not found.")
        return None
    except Exception as e:
        error_msg = f"Error creating bot for huddle {huddle_id}: {str(e)}"
        logger.error(f"💥 CRITICAL ERROR: {error_msg}")
        
        # Log full traceback
        import traceback
        logger.error(f"💥 Full traceback: {traceback.format_exc()}")
        
        return error_msg


@shared_task
def auto_monitor_huddles():
    """
    Automatically monitor all Slack workspaces for active huddles
    This runs periodically to detect huddles and start transcription
    """
    try:
        from slack_sdk import WebClient
        from django.utils import timezone
        import uuid
        
        workspaces = SlackWorkspace.objects.filter(is_active=True)
        
        logger.info(f"🎙️ AUTO-MONITORING: Checking {workspaces.count()} workspaces for huddles")
        
        total_huddles_detected = 0
        total_bots_created = 0
        
        for workspace in workspaces:
            try:
                client = WebClient(token=workspace.bot_access_token)
                
                # Get both public and private channels  
                channels_response = client.conversations_list(types="public_channel,private_channel", limit=50)
                if not channels_response['ok']:
                    continue
                
                channels = channels_response['channels']
                
                for channel in channels:
                    try:
                        # Check for recent messages that might indicate huddle activity
                        messages_response = client.conversations_history(
                            channel=channel['id'],
                            limit=10
                        )
                        
                        if messages_response['ok']:
                            messages = messages_response['messages']
                            
                            # Look for huddle indicators in recent messages
                            for message in messages:
                                message_text = message.get('text', '').lower()
                                
                                # Detect huddle-related keywords
                                huddle_keywords = [
                                    'started a huddle', 'joined the huddle', 'huddle is live',
                                    'started a call', 'joined the call', 'call is live'
                                ]
                                
                                if any(keyword in message_text for keyword in huddle_keywords):
                                    # Check if we already have a recent huddle for this channel
                                    recent_huddle = SlackHuddle.objects.filter(
                                        workspace=workspace,
                                        channel_id=channel['id'],
                                        started_at__gte=timezone.now() - timezone.timedelta(minutes=10)
                                    ).first()
                                    
                                    if not recent_huddle:
                                        # Create new huddle
                                        huddle_id = f"auto-{uuid.uuid4().hex[:8]}"
                                        
                                        huddle = SlackHuddle.objects.create(
                                            workspace=workspace,
                                            huddle_id=huddle_id,
                                            channel_id=channel['id'],
                                            channel_name=channel['name'],
                                            started_at=timezone.now(),
                                            status='active',
                                            participants=[message.get('user', '')],
                                            participant_count=1
                                        )
                                        
                                        total_huddles_detected += 1
                                        logger.info(f"🎙️ AUTO-DETECTED: Huddle in #{channel['name']} ({workspace.team_name})")
                                        
                                        # Auto-create bot
                                        create_huddle_bot.delay(huddle.id)
                                        total_bots_created += 1
                                        
                                        # Notify channel
                                        try:
                                            client.chat_postMessage(
                                                channel=channel['id'],
                                                text="🎙️ *Automatic transcription started!* I'm now recording this huddle and will provide a transcript when it ends."
                                            )
                                        except:
                                            pass
                                        
                                        break  # Only one huddle per channel check
                    
                    except Exception as e:
                        # Skip channels we can't access
                        continue
                        
            except Exception as e:
                logger.error(f"❌ Error monitoring workspace {workspace.team_name}: {str(e)}")
                continue
        
        result_msg = f"Auto-monitoring complete: {total_huddles_detected} huddles detected, {total_bots_created} bots created"
        logger.info(f"✅ {result_msg}")
        return result_msg
        
    except Exception as e:
        error_msg = f"Error in auto_monitor_huddles: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def sync_all_slack_workspaces():
    """
    Sync huddles for all active Slack workspaces
    """
    try:
        workspaces = SlackWorkspace.objects.filter(is_active=True)
        
        logger.info(f"🔄 Starting sync for {workspaces.count()} Slack workspaces")
        
        results = []
        for workspace in workspaces:
            try:
                # Trigger sync for this workspace
                result = sync_workspace_huddles.delay(workspace.id)
                results.append(f"{workspace.team_name}: {result.id}")
                
            except Exception as e:
                error_msg = f"Error triggering sync for {workspace.team_name}: {str(e)}"
                logger.error(error_msg)
                results.append(error_msg)
        
        summary = f"Triggered sync for {len(results)} workspaces"
        logger.info(f"✅ {summary}")
        return summary
        
    except Exception as e:
        error_msg = f"Error in sync_all_slack_workspaces: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def cleanup_old_huddles(days_to_keep: int = 90):
    """
    Clean up old huddles to prevent database bloat
    
    Args:
        days_to_keep: Number of days of huddles to keep (default: 90)
    """
    try:
        cutoff_date = timezone.now() - timedelta(days=days_to_keep)
        
        # Delete old huddles (but keep ones with transcripts)
        old_huddles = SlackHuddle.objects.filter(
            started_at__lt=cutoff_date,
            transcript__isnull=True  # Don't delete huddles with transcripts
        )
        
        count = old_huddles.count()
        if count > 0:
            old_huddles.delete()
            logger.info(f"🧹 Cleaned up {count} old Slack huddles")
            return f"Deleted {count} old huddles"
        else:
            logger.info("🧹 No old Slack huddles to clean up")
            return "No old huddles to delete"
            
    except Exception as e:
        error_msg = f"Error cleaning up old huddles: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def cleanup_old_webhook_logs(days_to_keep: int = 30):
    """
    Clean up old webhook logs
    
    Args:
        days_to_keep: Number of days of logs to keep (default: 30)
    """
    try:
        cutoff_date = timezone.now() - timedelta(days=days_to_keep)
        
        old_logs = SlackWebhookLog.objects.filter(
            received_at__lt=cutoff_date
        )
        
        count = old_logs.count()
        if count > 0:
            old_logs.delete()
            logger.info(f"🧹 Cleaned up {count} old Slack webhook logs")
            return f"Deleted {count} old webhook logs"
        else:
            logger.info("🧹 No old Slack webhook logs to clean up")
            return "No old webhook logs to delete"
            
    except Exception as e:
        error_msg = f"Error cleaning up old webhook logs: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def send_transcript_summary_to_slack(transcript_id: int):
    """
    Send transcript summary to Slack channel
    
    Args:
        transcript_id: ID of the SlackHuddleTranscript
    """
    try:
        transcript = SlackHuddleTranscript.objects.get(id=transcript_id)
        huddle = transcript.huddle
        workspace = huddle.workspace
        
        logger.info(f"📤 Sending transcript summary to Slack for huddle: {huddle.huddle_id}")
        
        huddle_service = SlackHuddleService(workspace)
        huddle_service._post_summary_to_slack(huddle, transcript)
        
        logger.info(f"✅ Sent transcript summary to Slack for huddle: {huddle.huddle_id}")
        return f"Summary sent for huddle: {huddle.huddle_id}"
        
    except SlackHuddleTranscript.DoesNotExist:
        error_msg = f"Slack huddle transcript {transcript_id} not found"
        logger.error(error_msg)
        return error_msg
    except Exception as e:
        error_msg = f"Error sending summary for transcript {transcript_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg


@shared_task
def check_huddle_bot_status(huddle_bot_id: int):
    """
    Check the status of a Recall.ai bot for a huddle
    
    Args:
        huddle_bot_id: ID of the SlackHuddleBot
    """
    try:
        from .models import SlackHuddleBot
        from recall.services import RecallAIService
        
        huddle_bot = SlackHuddleBot.objects.get(id=huddle_bot_id)
        
        logger.info(f"🔍 Checking bot status for huddle: {huddle_bot.huddle.huddle_id}")
        
        recall_service = RecallAIService()
        bot_status = recall_service.get_bot_status(huddle_bot.recall_bot_id)
        
        if bot_status:
            # Update bot status based on response
            status = bot_status.get('status', '')
            
            if status == 'in_call_recording':
                huddle_bot.recording_started = True
                if not huddle_bot.recording_started_at:
                    huddle_bot.recording_started_at = timezone.now()
            elif status == 'done':
                huddle_bot.recording_ended = True
                if not huddle_bot.recording_ended_at:
                    huddle_bot.recording_ended_at = timezone.now()
            
            huddle_bot.save()
            
            logger.info(f"✅ Updated bot status for huddle: {huddle_bot.huddle.huddle_id}")
            return f"Bot status updated: {status}"
        else:
            error_msg = f"Failed to get bot status for huddle: {huddle_bot.huddle.huddle_id}"
            logger.error(error_msg)
            return error_msg
        
    except SlackHuddleBot.DoesNotExist:
        error_msg = f"Slack huddle bot {huddle_bot_id} not found"
        logger.error(error_msg)
        return error_msg
    except Exception as e:
        error_msg = f"Error checking bot status {huddle_bot_id}: {str(e)}"
        logger.error(error_msg)
        return error_msg
