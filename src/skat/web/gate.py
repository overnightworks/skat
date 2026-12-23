from dataclasses import replace
from typing import TYPE_CHECKING

from webauth.admission import AdmissionConfig, GroupPath, NoAdmins
from webauth.dependencies import LoginRedirect
from webauth.middleware import MachinePaths, SessionGate
from webauth.people import PEOPLE_PATH_PREFIX
from webauth.policies import AuthorizedParties, PathRules, PublicRule

from skat.web.constants import LOGIN_PATH, PROBE_PATHS, RETURN_PATH_QUERY_NAME

if TYPE_CHECKING:
    from collections.abc import Sequence

    from webauth.middleware import BearerGate


def admission_for(issuer: str, login_group: GroupPath, admin_group: GroupPath | None) -> AdmissionConfig:
    """Who is admitted, for a sign-in and for a token alike: the login group, with the admin group's members as its
    admins; without an admin group there are none.
    """
    return AdmissionConfig(
        bound_issuer=issuer,
        login_group=login_group,
        admin_group=NoAdmins.IN_THIS_APP if admin_group is None else admin_group,
    )


def taking_people_tokens(gate: BearerGate, people_client_id: str) -> BearerGate:
    """`gate`, which also admits on the people routes the access token of the people client that an admin holds."""
    machine_paths = MachinePaths(
        PathRules(prefixes=(PEOPLE_PATH_PREFIX,)), AuthorizedParties(frozenset({people_client_id}))
    )
    return replace(gate, machine_paths=machine_paths)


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
