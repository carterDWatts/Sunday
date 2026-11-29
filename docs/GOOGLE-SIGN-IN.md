# Enable Google sign-in

The implementation is deployed but remains disabled until Sunday has its own Google OAuth web client.

In Google Cloud Console, configure Google Auth Platform for Sunday and create a Web application OAuth client. For general users choose an External audience and publish the consent configuration as appropriate; Testing mode only allows configured test users.

Authorized redirect URI (exact):
https://sunday.example.com:8443/auth/google/callback

Requested scopes: openid, email, profile. No Sheets or Drive permissions.

Store GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in /srv/sunday/runtime/service.env (0600), then run python3 deploy.py from /srv/sunday. The deployment preserves existing environment entries. Never add credentials to source control or chat. The /auth/options endpoint reports whether both credentials are present; it exposes neither value.

Existing users: sign in normally, then Your Sunday → Link Google account. The original owner can alternatively use their unconsumed setup link and Continue with Google to claim their imported records. Ordinary Google sign-in creates an empty account if the Google subject is unknown. Accounts are never merged based on email matches. Linking a Google identity already used by another account is rejected.

The authorization code is exchanged server-side over verified TLS with PKCE. State is single-use and bound to a secure HttpOnly SameSite=Lax browser cookie. The returned ID token is accepted only from Google's token endpoint, never from the browser; issuer, audience, authorized party, expiration, nonce and verified email are checked. OAuth access tokens are not persisted. Google subjects, not mutable email addresses, identify accounts.

End-to-end verification still requires real OAuth credentials and a consenting Google account. Unit tests cover browser binding, replay rejection, owner setup, link conflicts, data preservation, and empty-account creation.
