from webauth.admission import AdmissionConfig, GroupPath, NoAdmins
from webauth.dependencies import LoginRedirect
from webauth.middleware import SessionGate
from webauth.policies import PathRules, PublicRule

from skat.web.constants import (
    CALL_SIGN_IN_PATH,
    IMMUTABLE_ASSET_PATH_RULES,
    LOGIN_PATH,
    NO_ACCESS_PATH,
    PROBE_PATHS,
    RETURN_PATH_QUERY_NAME,
    VERSION_FILE_PATH,
)

PUBLIC_PATHS = frozenset({*PROBE_PATHS, LOGIN_PATH, CALL_SIGN_IN_PATH, NO_ACCESS_PATH, VERSION_FILE_PATH})


def admission_for(issuer: str, login_group: GroupPath) -> AdmissionConfig:
    """Who is admitted, for a sign-in and for a token alike: the login group, and no admins."""
    return AdmissionConfig(bound_issuer=issuer, login_group=login_group, admin_group=NoAdmins.IN_THIS_APP)


def session_gate() -> SessionGate:
    """Every path needs a session but the public ones; webauth adds the sign-in routes and /mcp's own rule."""
    return SessionGate(
        login_redirect=LoginRedirect(LOGIN_PATH, RETURN_PATH_QUERY_NAME),
        public=(
            PublicRule(PathRules(exact=PUBLIC_PATHS)),
            PublicRule(IMMUTABLE_ASSET_PATH_RULES),
        ),
    )
