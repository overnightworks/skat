from typing import TYPE_CHECKING

from webauth.admission import AdmissionConfig, GroupPath, NoAdmins
from webauth.dependencies import LoginRedirect
from webauth.middleware import SessionGate
from webauth.policies import PathRules, PublicRule

from skat.web.constants import LOGIN_PATH, PROBE_PATHS, RETURN_PATH_QUERY_NAME

if TYPE_CHECKING:
    from collections.abc import Sequence


def admission_for(issuer: str, login_group: GroupPath) -> AdmissionConfig:
    """Who is admitted, for a sign-in and for a token alike: the login group, and no admins."""
    return AdmissionConfig(bound_issuer=issuer, login_group=login_group, admin_group=NoAdmins.IN_THIS_APP)


def session_gate(page_rules: Sequence[PublicRule]) -> SessionGate:
    """Every path needs a session but the probe paths and the build's public pages; webauth adds the sign-in routes
    and /mcp's own rule."""
    return SessionGate(
        login_redirect=LoginRedirect(LOGIN_PATH, RETURN_PATH_QUERY_NAME),
        public=(
            PublicRule(PathRules(exact=PROBE_PATHS)),
            *page_rules,
        ),
    )
