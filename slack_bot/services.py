"""
Legacy services - redirecting to new Recall.ai Slack integration
"""

# Import the real implementation
from .services_recall_slack import RecallSlackHuddleService

# Legacy aliases for compatibility
SlackHuddleService = RecallSlackHuddleService

class SlackOAuthService:
    """OAuth service for Slack integration"""
    
    def __init__(self):
        from django.conf import settings
        self.client_id = settings.SLACK_CLIENT_ID
        self.client_secret = settings.SLACK_CLIENT_SECRET
    
    @staticmethod
    def exchange_code_for_tokens(code):
        """Exchange OAuth code for access tokens"""
        import requests
        import os
        
        from django.conf import settings
        client_id = settings.SLACK_CLIENT_ID
        client_secret = settings.SLACK_CLIENT_SECRET
        
        url = "https://slack.com/api/oauth.v2.access"
        data = {
            'client_id': client_id,
            'client_secret': client_secret,
            'code': code
        }
        
        try:
            response = requests.post(url, data=data)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"❌ Error exchanging OAuth code: {e}")
            return None
    
    @staticmethod
    def create_workspace_integration(user, oauth_response):
        """Create workspace integration from OAuth response"""
        from .models import SlackWorkspace
        from django.contrib.auth import get_user_model
        
        if not oauth_response or not oauth_response.get('ok'):
            return None
        
        # Get team info from OAuth response
        team = oauth_response.get('team', {})
        authed_user = oauth_response.get('authed_user', {})
        access_token = oauth_response.get('access_token')
        
        if not team or not access_token:
            return None
        
        # If no user provided, get the first available user
        if not user:
            User = get_user_model()
            user = User.objects.first()
            if not user:
                return None
        
        # Create or update workspace
        workspace, created = SlackWorkspace.objects.get_or_create(
            team_id=team['id'],
            defaults={
                'user': user,
                'team_name': team.get('name', 'Unknown Team'),
                'team_domain': team.get('domain', ''),
                'bot_access_token': access_token,
                'user_access_token': access_token,
                'bot_user_id': authed_user.get('id', ''),
                'bot_scopes': ','.join(oauth_response.get('scope', [])),
                'is_active': True,
                'auto_transcribe_huddles': True,
            }
        )
        
        if not created:
            # Update existing workspace
            workspace.bot_access_token = access_token
            workspace.user_access_token = access_token
            workspace.is_active = True
            workspace.save()
        
        return workspace
    
    def handle_oauth_callback(self, code, state):
        """Handle OAuth callback"""
        # Implementation would go here
        return None

