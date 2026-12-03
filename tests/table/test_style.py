import pytest

from skat.table.look_ids import DEFAULT_TABLE_STYLE, StyleId
from skat.table.records import Refusal
from skat.table.style import StyleCommand, decide_style, style_payload
from tests.support.pending_table import ANNA, BEN, CLEO, DORA, TABLE_VERSION, pending

# A style id scenario of the tests: the table takes any look's id as given.
BEACH = StyleId("beach")


def styled(style: StyleId, *, command_id: str = "command-style") -> StyleCommand:
    return StyleCommand(command_id=command_id, table_id="0" * 32, style=style)


class TestDecideStyle:
    def test_a_table_has_the_default_style_until_a_member_changes_it(self):
        assert pending().style == DEFAULT_TABLE_STYLE

    @pytest.mark.parametrize("actor", [ANNA, BEN, CLEO], ids=["seat-1", "seat-2", "seat-3"])
    def test_a_seated_member_changes_the_style_and_bumps_the_version_once(self, actor):
        decision = decide_style(pending(), actor, styled(BEACH))

        assert decision.refusal is None
        assert decision.table.style == BEACH
        assert decision.table.version == TABLE_VERSION + 1

    def test_a_member_changes_it_back(self):
        beach = decide_style(pending(), ANNA, styled(BEACH)).table

        decision = decide_style(beach, BEN, styled(DEFAULT_TABLE_STYLE))

        assert decision.table.style == DEFAULT_TABLE_STYLE

    def test_a_watcher_is_refused_and_the_table_stays_as_it_was(self):
        table = pending()

        decision = decide_style(table, DORA, styled(BEACH))

        assert decision.refusal is Refusal.NOT_SEATED
        assert decision.table == table

    def test_the_style_a_table_already_has_is_accepted_with_no_new_version(self):
        table = pending()

        decision = decide_style(table, ANNA, styled(DEFAULT_TABLE_STYLE))

        assert decision.refusal is None
        assert decision.table == table

    def test_only_the_style_changes(self):
        table = pending(1)

        changed = decide_style(table, BEN, styled(BEACH)).table

        assert (changed.chairs, changed.dealer, changed.game_list, changed.options, changed.visibility) == (
            table.chairs,
            table.dealer,
            table.game_list,
            table.options,
            table.visibility,
        )

    def test_the_receipt_payload_tells_one_style_from_another(self):
        assert style_payload(styled(DEFAULT_TABLE_STYLE)) != style_payload(styled(BEACH))

    def test_the_receipt_payload_keeps_the_text_the_release_before_wrote(self):
        assert style_payload(styled(BEACH)) == f"{'0' * 32}:beach"
