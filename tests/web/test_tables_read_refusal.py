"""A read of a table no table has the id of writes Skat's own refusal line beside the request's."""

import pytest
from logline import REQUEST_EVENT, Outcome
from logline.testing import captured

from skat.web.tables import TABLES_PATH, TableReadRefusal
from tests.web.support.skat import UNKNOWN_ID

pytestmark = pytest.mark.integration


def test_a_read_of_an_unknown_table_writes_one_refusal_line_with_its_reason_and_no_id(skat):
    headers, _ = skat.member()

    with captured("skat") as logs:
        skat.client.get(f"{TABLES_PATH}/{UNKNOWN_ID}", headers=headers)

    (refusal,) = logs.events("table_read.refused")
    (request,) = logs.events(REQUEST_EVENT)
    assert (refusal["reason"], UNKNOWN_ID in str(refusal)) == (TableReadRefusal.NO_TABLE, False)
    assert (request["status"], request["outcome"]) == (404, Outcome.OK)
