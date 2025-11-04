import requests
import logging
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from typing import Dict, Any, Optional, List
from .models import MeetingBot

User = get_user_model()

logger = logging.getLogger(__name__)


class RecallAIService:
    """Service class for Recall.ai API integration"""
    
    def __init__(self):
        self.api_key = settings.RECALL_AI_API_KEY
        self.base_url = settings.RECALL_AI_BASE_URL
        self.headers = {
            'Authorization': f'Token {self.api_key}',
            'Content-Type': 'application/json'
        }
    
    def create_bot(self, meeting_url: str, user_preferences: Dict[str, Any] = None, join_at: str = None) -> Optional[Dict[str, Any]]:
        """
        Create a new Recall.ai bot for a meeting
        
        Args:
            meeting_url: The meeting URL to join
            user_preferences: User-specific bot configuration
            join_at: ISO timestamp when bot should join (optional)
            
        Returns:
            Bot creation response or None if failed
        """
        try:
            # Get webhook URL from Django settings
            from django.conf import settings
            webhook_url = None
            for host in settings.ALLOWED_HOSTS:
                if 'ngrok' in host:
                    webhook_url = f"https://{host}/api/v1/webhook/recall/"
                    break
            
            # Optimized configuration - transcript only (no video recording)
            bot_config = {
                "meeting_url": meeting_url,
                "bot_name": "Tenex AI Meeting Bot",
                "recording_config": {
                    "transcript": {
                        "provider": {
                            "recallai_streaming": {
                                "mode": "prioritize_accuracy"
                            }
                        }
                    },
                    "participant_events": {},
                    "meeting_metadata": {}
                }
            }
            
            # Add webhook URL if available (try both possible parameter names)
            if webhook_url:
                bot_config["webhook_endpoint"] = webhook_url  # Recall.ai uses webhook_endpoint
                logger.info(f"Bot will send webhooks to: {webhook_url}")
            else:
                logger.warning("No webhook URL configured - bot won't send webhooks!")
            
            # Add join_at if specified
            if join_at:
                bot_config["join_at"] = join_at
                logger.info(f"⏰ Bot scheduled to join at: {join_at}")
            else:
                logger.warning("⚠️ No join_at time specified - bot will join immediately")
            
            # Apply user preferences if provided (safely, without overwriting core config)
            if user_preferences:
                # Only update specific fields, don't overwrite recording_config
                safe_fields = ['bot_name', 'meeting_metadata']
                for field in safe_fields:
                    if field in user_preferences:
                        bot_config[field] = user_preferences[field]
            
            # Log the configuration being sent
            logger.info(f"🤖 Creating bot with config: {bot_config}")
            
            response = requests.post(
                f"{self.base_url}/api/v1/bot",
                json=bot_config,
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 201:
                bot_data = response.json()
                logger.info(f"✅ Successfully created Recall.ai bot: {bot_data.get('id')}")
                
                # Log the returned configuration to verify transcript setup
                returned_recording_config = bot_data.get('recording_config', {})
                if 'transcript' in returned_recording_config:
                    logger.info(f"✅ Bot created with transcript configuration")
                else:
                    logger.error(f"❌ Bot created WITHOUT transcript configuration!")
                    logger.error(f"Returned config: {returned_recording_config}")
                
                return bot_data
            else:
                logger.error(f"❌ Failed to create Recall.ai bot: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error creating Recall.ai bot: {str(e)}")
            return None
    
    def get_bot_status(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the current status of a bot
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            Bot status data or None if failed
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}",
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get bot status: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting bot status: {str(e)}")
            return None
    
    def get_bot(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get bot details (alias for get_bot_status for consistency)
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            Bot data or None if failed
        """
        return self.get_bot_status(bot_id)
    
    def stop_bot(self, bot_id: str) -> bool:
        """
        Stop a running bot - tries DELETE first (cleaner), then LEAVE as fallback
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # First, try to DELETE the bot (completely removes it)
            # This only works for scheduled bots that haven't joined yet
            logger.info(f"🗑️ Attempting to DELETE bot: {bot_id}")
            delete_response = requests.delete(
                f"{self.base_url}/api/v1/bot/{bot_id}",
                headers=self.headers,
                timeout=30
            )
            
            if delete_response.status_code == 200:
                logger.info(f"✅ Successfully DELETED bot: {bot_id}")
                return True
            elif delete_response.status_code == 405:
                # Expected: Bot already joined, can't delete
                logger.info(f"ℹ️ Bot {bot_id} already joined, trying LEAVE instead")
            else:
                logger.warning(f"⚠️ DELETE failed ({delete_response.status_code}): {delete_response.text[:100]}")
            
            # Fallback: Use LEAVE (makes bot leave but keeps record)
            logger.info(f"🚪 Attempting to LEAVE bot: {bot_id}")
            leave_response = requests.post(
                f"{self.base_url}/api/v1/bot/{bot_id}/leave",
                headers=self.headers,
                timeout=30
            )
            
            if leave_response.status_code == 200:
                logger.info(f"✅ Successfully made bot LEAVE: {bot_id}")
                return True
            else:
                logger.error(f"❌ LEAVE also failed ({leave_response.status_code}): {leave_response.text}")
                return False
                
        except requests.RequestException as e:
            logger.error(f"❌ Network error stopping bot {bot_id}: {str(e)}")
            return False
    
    def get_transcript(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the transcript for a completed meeting using the modern approach
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            Transcript data or None if failed
        """
        try:
            # First get bot details to find the transcript download URL
            bot_response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}",
                headers=self.headers,
                timeout=30
            )
            
            if bot_response.status_code != 200:
                logger.error(f"Failed to get bot details: {bot_response.status_code} - {bot_response.text}")
                return None
                
            bot_data = bot_response.json()
            
            # Look for transcript in recordings
            recordings = bot_data.get('recordings', [])
            if not recordings:
                logger.info(f"No recordings found for bot {bot_id}")
                return None
                
            # Get the first recording (most recent)
            recording = recordings[0]
            media_shortcuts = recording.get('media_shortcuts', {})
            transcript_info = media_shortcuts.get('transcript')
            
            if not transcript_info:
                logger.info(f"No transcript available yet for bot {bot_id}")
                return None
                
            # Check if transcript is ready
            if transcript_info.get('status', {}).get('code') != 'done':
                logger.info(f"Transcript not ready yet for bot {bot_id}")
                return None
                
            # Get transcript download URL
            transcript_data = transcript_info.get('data', {})
            download_url = transcript_data.get('download_url')
            
            if not download_url:
                logger.error(f"No transcript download URL found for bot {bot_id}")
                return None
                
            # Download the transcript
            transcript_response = requests.get(download_url, timeout=30)
            
            if transcript_response.status_code == 200:
                # Handle both JSON and plain text responses
                content_type = transcript_response.headers.get('content-type', '')
                if 'application/json' in content_type:
                    return transcript_response.json()
                else:
                    # Handle plain text transcript
                    text_content = transcript_response.text.strip()
                    if text_content:
                        return {
                            'transcript': text_content,
                            'format': 'plain_text',
                            'download_url': download_url
                        }
                    return None
            else:
                logger.error(f"Failed to download transcript: {transcript_response.status_code}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting transcript: {str(e)}")
            return None
    
    def get_ai_summary(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get AI-generated summary and insights for a completed meeting
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            AI summary data including action items, key points, etc.
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}/summary",
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get AI summary: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting AI summary: {str(e)}")
            return None
    
    def get_action_items(self, bot_id: str) -> Optional[List[Dict[str, Any]]]:
        """
        Get extracted action items from the meeting
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            List of action items with assignees, due dates, etc.
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}/action-items",
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json().get('action_items', [])
            else:
                logger.error(f"Failed to get action items: {response.status_code} - {response.text}")
                return []
                
        except requests.RequestException as e:
            logger.error(f"Error getting action items: {str(e)}")
            return []
    
    def get_meeting_highlights(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get meeting highlights including key moments, decisions, and insights
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            Meeting highlights data
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}/highlights",
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get highlights: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting highlights: {str(e)}")
            return None
    
    def get_speaker_analytics(self, bot_id: str) -> Optional[Dict[str, Any]]:
        """
        Get speaker analytics including talk time, sentiment, etc.
        
        Args:
            bot_id: The Recall.ai bot ID
            
        Returns:
            Speaker analytics data
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/v1/bot/{bot_id}/analytics/speakers",
                headers=self.headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get speaker analytics: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting speaker analytics: {str(e)}")
            return None


class GoogleCalendarService:
    """Service class for Google Calendar integration"""
    
    def __init__(self, user=None):
        self.user = user
        self.client_id = settings.GOOGLE_OAUTH_CLIENT_ID
        self.client_secret = settings.GOOGLE_OAUTH_CLIENT_SECRET
        self.redirect_uri = settings.GOOGLE_OAUTH_REDIRECT_URI
    
    def get_oauth_url(self, state: str = None) -> str:
        """
        Generate Google OAuth URL for calendar access
        
        Args:
            state: Optional state parameter for security
            
        Returns:
            OAuth authorization URL
        """
        scopes = [
            'https://www.googleapis.com/auth/calendar.readonly',
            'https://www.googleapis.com/auth/calendar.events.readonly',
            'https://www.googleapis.com/auth/userinfo.email',
            'https://www.googleapis.com/auth/userinfo.profile'
        ]
        scope_string = ' '.join(scopes)
        
        params = {
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'scope': scope_string,
            'response_type': 'code',
            'access_type': 'offline',
            'prompt': 'consent'
        }
        
        if state:
            params['state'] = state
        
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        return f"https://accounts.google.com/o/oauth2/auth?{query_string}"
    
    def exchange_code_for_tokens(self, code: str) -> Optional[Dict[str, Any]]:
        """
        Exchange authorization code for access and refresh tokens
        
        Args:
            code: Authorization code from OAuth callback
            
        Returns:
            Token data or None if failed
        """
        try:
            token_url = "https://oauth2.googleapis.com/token"
            data = {
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'code': code,
                'grant_type': 'authorization_code',
                'redirect_uri': self.redirect_uri
            }
            
            response = requests.post(token_url, data=data, timeout=30)
            
            if response.status_code == 200:
                token_data = response.json()
                
                # Save tokens to user if user is provided
                if self.user:
                    self.user.google_access_token = token_data.get('access_token')
                    self.user.google_refresh_token = token_data.get('refresh_token')
                    
                    # Calculate token expiration
                    if 'expires_in' in token_data:
                        from django.utils import timezone
                        from datetime import timedelta
                        expires_in = int(token_data['expires_in'])
                        self.user.google_token_expires_at = timezone.now() + timedelta(seconds=expires_in)
                    
                    self.user.save()
                    logger.info(f"Successfully exchanged OAuth code for tokens for user {self.user.email}")
                else:
                    logger.info("Successfully exchanged OAuth code for tokens (no user to save to)")
                
                return token_data
            else:
                logger.error(f"Failed to exchange code for tokens: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error exchanging code for tokens: {str(e)}")
            return None
    
    def get_user_info(self, access_token: str) -> Optional[Dict[str, Any]]:
        """
        Get user information from Google using access token
        
        Args:
            access_token: Google access token
            
        Returns:
            User info dict or None if failed
        """
        import time
        
        # Try multiple endpoints and retry logic
        endpoints = [
            'https://www.googleapis.com/oauth2/v2/userinfo',
            'https://www.googleapis.com/oauth2/v1/userinfo'
        ]
        
        for endpoint in endpoints:
            for attempt in range(3):  # Retry up to 3 times
                try:
                    headers = {
                        'Authorization': f'Bearer {access_token}',
                        'User-Agent': 'TenexRecallIntegration/1.0'
                    }
                    
                    response = requests.get(
                        endpoint,
                        headers=headers,
                        timeout=10,  # Shorter timeout
                        allow_redirects=True
                    )
                    
                    if response.status_code == 200:
                        user_info = response.json()
                        logger.info(f"Successfully retrieved user info from {endpoint}")
                        return user_info
                    elif response.status_code == 401:
                        logger.error(f"Invalid access token for {endpoint}")
                        break  # Don't retry on auth errors
                    else:
                        logger.warning(f"Attempt {attempt + 1} failed for {endpoint}: {response.status_code} - {response.text}")
                        
                except requests.exceptions.ConnectionError as e:
                    logger.warning(f"Connection error on attempt {attempt + 1} for {endpoint}: {str(e)}")
                    if attempt < 2:  # Don't sleep on last attempt
                        time.sleep(1)  # Wait 1 second before retry
                except requests.exceptions.Timeout as e:
                    logger.warning(f"Timeout on attempt {attempt + 1} for {endpoint}: {str(e)}")
                    if attempt < 2:
                        time.sleep(1)
                except requests.RequestException as e:
                    logger.warning(f"Request error on attempt {attempt + 1} for {endpoint}: {str(e)}")
                    if attempt < 2:
                        time.sleep(1)
                except Exception as e:
                    logger.error(f"Unexpected error on attempt {attempt + 1} for {endpoint}: {str(e)}")
                    break
        
        logger.error("Failed to get user info from all endpoints after multiple attempts")
        return None
    
    def refresh_access_token(self) -> bool:
        """
        Refresh the access token using the refresh token
        
        Returns:
            True if successful, False otherwise
        """
        if not self.user.google_refresh_token:
            logger.error("No refresh token available")
            return False
        
        try:
            token_url = "https://oauth2.googleapis.com/token"
            data = {
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'refresh_token': self.user.google_refresh_token,
                'grant_type': 'refresh_token'
            }
            
            response = requests.post(token_url, data=data, timeout=30)
            
            if response.status_code == 200:
                token_data = response.json()
                
                # Update access token
                self.user.google_access_token = token_data.get('access_token')
                
                # Update expiration time
                if 'expires_in' in token_data:
                    from django.utils import timezone
                    from datetime import timedelta
                    expires_in = int(token_data['expires_in'])
                    self.user.google_token_expires_at = timezone.now() + timedelta(seconds=expires_in)
                
                self.user.save()
                logger.info(f"Successfully refreshed access token for user {self.user.email}")
                return True
            else:
                logger.error(f"Failed to refresh token: {response.status_code} - {response.text}")
                return False
                
        except requests.RequestException as e:
            logger.error(f"Error refreshing token: {str(e)}")
            return False
    
    def get_calendar_events(self, calendar_id: str = 'primary', max_results: int = 50) -> Optional[Dict[str, Any]]:
        """
        Get calendar events from Google Calendar
        
        Args:
            calendar_id: Calendar ID (default: 'primary')
            max_results: Maximum number of events to return
            
        Returns:
            Calendar events data or None if failed
        """
        # Check if token is valid, refresh if needed
        if not self.user.is_google_token_valid:
            if not self.refresh_access_token():
                logger.error("Failed to refresh access token")
                return None
        
        try:
            headers = {
                'Authorization': f'Bearer {self.user.google_access_token}',
                'Content-Type': 'application/json'
            }
            
            params = {
                'maxResults': max_results,
                'singleEvents': True,
                'orderBy': 'startTime',
                'timeMin': timezone.now().isoformat()
            }
            
            response = requests.get(
                f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events",
                headers=headers,
                params=params,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get calendar events: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting calendar events: {str(e)}")
            return None
    
    def create_webhook_channel(self, calendar_id: str = 'primary', webhook_url: str = None) -> Optional[Dict[str, Any]]:
        """
        Create a Google Calendar webhook channel to receive event notifications
        
        Args:
            calendar_id: Calendar ID to watch (default: 'primary')
            webhook_url: Webhook URL to receive notifications
            
        Returns:
            Channel data or None if failed
        """
        if not self.user.is_google_token_valid:
            if not self.refresh_access_token():
                logger.error("Failed to refresh access token for webhook channel creation")
                return None
        
        if not webhook_url:
            # Try to construct webhook URL from Django settings
            from django.conf import settings
            for host in settings.ALLOWED_HOSTS:
                if 'ngrok' in host or 'herokuapp' in host or not host.startswith('localhost'):
                    webhook_url = f"https://{host}/api/v1/webhooks/calendar/"
                    break
        
        if not webhook_url:
            logger.error("No webhook URL available for Google Calendar channel")
            return None
        
        try:
            headers = {
                'Authorization': f'Bearer {self.user.google_access_token}',
                'Content-Type': 'application/json'
            }
            
            # Generate unique channel ID
            import uuid
            channel_id = f"tenex-calendar-{self.user.id}-{uuid.uuid4().hex[:8]}"
            
            channel_data = {
                'id': channel_id,
                'type': 'web_hook',
                'address': webhook_url,
                'params': {
                    'ttl': str(3600 * 24 * 7)  # 7 days TTL
                }
            }
            
            response = requests.post(
                f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events/watch",
                headers=headers,
                json=channel_data,
                timeout=30
            )
            
            if response.status_code == 200:
                channel_info = response.json()
                logger.info(f"✅ Created Google Calendar webhook channel: {channel_id}")
                logger.info(f"   - Resource ID: {channel_info.get('resourceId')}")
                logger.info(f"   - Expiration: {channel_info.get('expiration')}")
                return channel_info
            else:
                logger.error(f"Failed to create webhook channel: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error creating webhook channel: {str(e)}")
            return None
    
    def stop_webhook_channel(self, channel_id: str, resource_id: str) -> bool:
        """
        Stop a Google Calendar webhook channel
        
        Args:
            channel_id: Channel ID to stop
            resource_id: Resource ID from channel creation
            
        Returns:
            True if successful, False otherwise
        """
        if not self.user.is_google_token_valid:
            if not self.refresh_access_token():
                logger.error("Failed to refresh access token for stopping webhook channel")
                return False
        
        try:
            headers = {
                'Authorization': f'Bearer {self.user.google_access_token}',
                'Content-Type': 'application/json'
            }
            
            stop_data = {
                'id': channel_id,
                'resourceId': resource_id
            }
            
            response = requests.post(
                "https://www.googleapis.com/calendar/v3/channels/stop",
                headers=headers,
                json=stop_data,
                timeout=30
            )
            
            if response.status_code == 200:
                logger.info(f"✅ Stopped Google Calendar webhook channel: {channel_id}")
                return True
            else:
                logger.error(f"Failed to stop webhook channel: {response.status_code} - {response.text}")
                return False
                
        except requests.RequestException as e:
            logger.error(f"Error stopping webhook channel: {str(e)}")
            return False
    
    def get_calendar_event(self, event_id: str, calendar_id: str = 'primary') -> Optional[Dict[str, Any]]:
        """
        Get a specific calendar event by ID
        
        Args:
            event_id: Google Calendar event ID
            calendar_id: Calendar ID (default: 'primary')
            
        Returns:
            Event data or None if failed
        """
        if not self.user.is_google_token_valid:
            if not self.refresh_access_token():
                logger.error("Failed to refresh access token")
                return None
        
        try:
            headers = {
                'Authorization': f'Bearer {self.user.google_access_token}',
                'Content-Type': 'application/json'
            }
            
            response = requests.get(
                f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events/{event_id}",
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 404:
                logger.info(f"Calendar event {event_id} not found (may have been deleted)")
                return None
            else:
                logger.error(f"Failed to get calendar event: {response.status_code} - {response.text}")
                return None
                
        except requests.RequestException as e:
            logger.error(f"Error getting calendar event: {str(e)}")
            return None