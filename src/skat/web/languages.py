"""Which language a request is answered in.

webauth decides it, from the account's language the issuer gave at sign-in, else the browser's
`Accept-Language`, else the default; Skat offers the languages of its catalog files.
"""

from typing import TYPE_CHECKING

from webauth.dependencies import request_language
from webauth.languages import AppLanguages

from skat.web.words import LANGUAGES, SOURCE_LANGUAGE

if TYPE_CHECKING:
    from starlette.requests import HTTPConnection

    from skat.web.words import Language

APP_LANGUAGES = AppLanguages(offered=LANGUAGES, default=SOURCE_LANGUAGE)


def language_of_request(connection: HTTPConnection) -> Language:
    """webauth's answer from `APP_LANGUAGES`, narrowed to Skat's own language type."""
    tag = request_language(connection)
    return next(language for language in LANGUAGES if language == tag)
