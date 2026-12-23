import pytest

from skat.store.migrate import contraction_order_defect
from tests.support.migrations import FixtureRevision, revisions_with, write_revisions

pytestmark = pytest.mark.integration

EXPANDING = FixtureRevision("expand_one")
EXPANDING_LATER = FixtureRevision("expand_two")
CONTRACTING = FixtureRevision("contract_one", contracts=True)
CONTRACTING_LATER = FixtureRevision("contract_two", contracts=True)

ORDERS = {
    "no new revision passes": ((), None),
    "expansions only pass": ((EXPANDING, EXPANDING_LATER), None),
    "one contraction first passes": ((CONTRACTING, EXPANDING), None),
    "a lone contraction passes": ((CONTRACTING,), None),
    "a contraction second is named with the revision before it": (
        (EXPANDING, CONTRACTING),
        ["contract_one", "expand_one"],
    ),
    "two contractions are both named": ((CONTRACTING, CONTRACTING_LATER), ["contract_one", "contract_two"]),
    "a contraction first and a later one name the later one": (
        (CONTRACTING, EXPANDING, CONTRACTING_LATER),
        ["contract_one", "contract_two"],
    ),
}


def defect_after(tmp_path, revisions):
    write_revisions(tmp_path, *revisions)
    scripts, released = revisions_with(tmp_path)
    return contraction_order_defect(scripts, released)


@pytest.mark.parametrize(("revisions", "named"), ORDERS.values(), ids=ORDERS)
def test_contraction_order_defect_names_the_revisions_that_break_the_order(tmp_path, revisions, named):
    defect = defect_after(tmp_path, revisions)

    if named is None:
        assert defect is None
    else:
        assert defect is not None
        assert all(revision in defect for revision in named)


DEFECTS = {case: revisions for case, (revisions, named) in ORDERS.items() if named}


@pytest.mark.parametrize("revisions", DEFECTS.values(), ids=DEFECTS)
def test_contraction_order_defect_names_the_release_the_contraction_waits_for(tmp_path, revisions):
    defect = defect_after(tmp_path, revisions)

    assert defect is not None
    assert "next release" in defect
