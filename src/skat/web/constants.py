from webauth.sign_in_routes import SignInPaths


def _served(path: str | None) -> str:
    """The path of a sign-in route Skat serves; webauth's defaults name every one."""
    return next(served for served in (path,) if served is not None)


DEFAULT_HOST = "127.0.0.1"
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
# webauth serves the sign-in routes at the fleet's paths, its defaults.
SIGN_IN_PATHS = SignInPaths()
AUTH_START_PATH = SIGN_IN_PATHS.start
AUTH_CALLBACK_PATH = SIGN_IN_PATHS.callback
LOGOUT_PATH = _served(SIGN_IN_PATHS.logout)
BACKCHANNEL_LOGOUT_PATH = _served(SIGN_IN_PATHS.backchannel_logout)
# Answers 204 to a request whose session the gate admits, else the gate's 401.
AUTH_SESSION_PATH = _served(SIGN_IN_PATHS.session)
LOGIN_PATH = "/login"
# The sign-in page a table framed by the call opens; the call mode is the agreed marker of such a table address.
CALL_SIGN_IN_PATH = "/login/call"
MODE_QUERY_NAME = "mode"
CALL_MODE = "call"
NO_ACCESS_PATH = "/no-access"
# The query that carries the address a visitor asked for, from the gate's redirect to the start route.
RETURN_PATH_QUERY_NAME = "next"
# A table page opened through an automatic sign-in carries it, so the page can tell a refusal right after
# that sign-in from the first one without keeping anything on the device.
SIGNED_IN_AGAIN_QUERY_NAME = "signedInAgain"

OIDC_SCOPES = ("openid", "profile", "groups")
OIDC_LEEWAY_SECONDS = 30
SESSION_LIFETIME_SECONDS = 12 * 60 * 60

# An open table stream admits its session again this often when nothing changes, so an ended session's stream
# stops within one interval.
STREAM_HEARTBEAT_SECONDS = 15

# The server ends its open event streams itself when it stops; this limit is the backstop for any still open after that.
GRACEFUL_SHUTDOWN_SECONDS = 3
