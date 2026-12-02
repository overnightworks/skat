from webauth.sign_in_routes import SignInPaths

DEFAULT_HOST = "0.0.0.0"  # noqa: S104 - the container must listen on every interface and SKAT_HOST overrides it
DEFAULT_PORT = 8080

HOME_PATH = "/"
HEALTH_PATH = "/health"
HEALTH_LIVE_PATH = f"{HEALTH_PATH}/live"
# The edge probes, open without a session and outside the request limits and the Redis outage refusal.
PROBE_PATHS = frozenset({HEALTH_PATH, HEALTH_LIVE_PATH})
APP_ASSET_PATH = "/_app"
# SvelteKit's client fetches it whenever a page regains focus; it holds only the build's id.
VERSION_FILE_PATH = f"{APP_ASSET_PATH}/version.json"
ACCOUNT_PATH = "/api/account"
ACCOUNT_CONSOLE_PATH = "/account"
AUTH_START_PATH = "/auth/start"
AUTH_CALLBACK_PATH = "/auth/callback"
LOGIN_PATH = "/login"
# The sign-in page a table framed by the call opens; the call mode is the agreed marker of such a table address.
CALL_SIGN_IN_PATH = "/login/call"
MODE_QUERY_NAME = "mode"
CALL_MODE = "call"
NO_ACCESS_PATH = "/no-access"
LOGOUT_PATH = "/logout"
# The sign-in page ignores it; the gate's redirect type requires a name for the address the visitor asked for.
RETURN_PATH_QUERY_NAME = "next"
# A table page opened through an automatic sign-in carries it, so the page can tell a refusal right after
# that sign-in from the first one without keeping anything on the device.
SIGNED_IN_AGAIN_QUERY_NAME = "signedInAgain"
BACKCHANNEL_LOGOUT_PATH = "/auth/backchannel-logout"
SIGN_IN_PATHS = SignInPaths(
    start=AUTH_START_PATH, callback=AUTH_CALLBACK_PATH, logout=LOGOUT_PATH, backchannel_logout=BACKCHANNEL_LOGOUT_PATH
)

OIDC_SCOPES = ("openid", "profile", "groups")
OIDC_LEEWAY_SECONDS = 30
SESSION_LIFETIME_SECONDS = 12 * 60 * 60

# An open table stream admits its session again this often when nothing changes, so an ended session's stream
# stops within one interval.
STREAM_HEARTBEAT_SECONDS = 15

# The server ends its open event streams itself when it stops; this limit is the backstop for any still open after that.
GRACEFUL_SHUTDOWN_SECONDS = 3
