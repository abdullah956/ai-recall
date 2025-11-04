from rest_framework.authentication import TokenAuthentication
from rest_framework import exceptions


class BearerTokenAuthentication(TokenAuthentication):
    """
    Custom authentication that accepts both 'Token' and 'Bearer' prefixes
    """
    keyword = ['Token', 'Bearer']
    
    def get_authorization_header(self, request):
        """
        Return request's 'Authorization:' header, as a bytestring.
        """
        auth = request.META.get('HTTP_AUTHORIZATION', b'')
        if isinstance(auth, str):
            auth = auth.encode('iso-8859-1')
        return auth
    
    def authenticate(self, request):
        auth = self.get_authorization_header(request).split()

        if not auth or len(auth) != 2:
            return None

        # Check if it starts with either 'Token' or 'Bearer'
        prefix = auth[0].decode('utf-8')
        if prefix.lower() not in [k.lower() for k in self.keyword]:
            return None

        try:
            token = auth[1].decode('utf-8')
        except UnicodeError:
            msg = 'Invalid token header. Token string should not contain invalid characters.'
            raise exceptions.AuthenticationFailed(msg)

        return self.authenticate_credentials(token)
