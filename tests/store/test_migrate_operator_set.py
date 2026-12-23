from dataclasses import replace

import pytest

from skat.engine.bock import BockOptions, BockOverlap, BockTrigger
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.store.migrations.operator_set import install_operator_set
from skat.store.schema import rule_sets
from skat.table.records import GiveUpOptions, RuleSetId, TableOptions
from skat.table.rule_sets import SWITCH_ON_OPTIONS, RuleSet
from tests.support.migrations import upgrade_to
from tests.support.rule_set_rows import a_set, row_count, save, sets_of
from tests.support.step_tables import add_columns

pytestmark = pytest.mark.integration


@pytest.fixture
def set_name():
    return "Abend"


@pytest.fixture
def with_bock():
    """The option values as a revision writes them: its column names to the database's own representations."""
    return {
        "show_running_points": True,
        "bock_triggers": ["re", "sixty-sixty"],
        "bock_overlap": "append",
    }


@pytest.fixture
def with_bock_options():
    """The options the store reads the `with_bock` values back as."""
    return TableOptions(
        show_running_points=True,
        bock=BockOptions(frozenset({BockTrigger.RE, BockTrigger.SIXTY_SIXTY}), BockOverlap.APPEND),
    )


@pytest.fixture
def install(engine, set_name):
    def install_into(account_id, options):
        with engine.begin() as connection:
            install_operator_set(connection, account_id, set_name, options)

    return install_into


def test_a_list_value_binds_and_reads_back_without_naming_its_column(
    engine, operator_account_id, set_name, with_bock, with_bock_options, install
):
    install(operator_account_id, with_bock)

    [installed] = sets_of(engine, operator_account_id)
    assert (installed.name, installed.options) == (set_name, with_bock_options)
    assert RuleSetId.parse(installed.id.value) == installed.id


def test_a_set_of_that_name_is_replaced_keeping_its_id(
    engine, operator_account_id, set_name, with_bock, with_bock_options, install
):
    earlier = a_set(operator_account_id, set_name)
    save(engine, earlier)

    install(operator_account_id, with_bock)

    assert sets_of(engine, operator_account_id) == (
        RuleSet(earlier.id, operator_account_id, set_name, with_bock_options),
    )
    assert row_count(engine) == 1


class TestTheRefusalVariantOfFelix:
    BEFORE_THE_VARIANT = "0074"
    THE_VARIANT = "0075"

    @pytest.fixture
    def set_name(self):
        return "Felix"

    @pytest.fixture
    def felix_before(self):
        """Felix as the operator holds it after deleting and saving it again: other Kontra, Bock and running-points
        values than the revision that first wrote it, and give-up rules the revision names none of.
        """
        return replace(
            SWITCH_ON_OPTIONS,
            show_running_points=True,
            kontra=KontraOptions(KontraSayer.ANY_OPPONENT, KontraReach.KONTRA_RE, KontraDeadline.FIRST_CARD),
            bock=BockOptions(frozenset({BockTrigger.SCHWARZ}), BockOverlap.MULTIPLY),
            give_up=GiveUpOptions(partner_agrees=True, any_time=True),
        )

    @pytest.fixture
    def felix_after(self, felix_before):
        return replace(felix_before, give_up=replace(felix_before.give_up, refusing_costs_schneider=True))

    @pytest.fixture
    def before_the_variant(self, unmigrated_engine):
        upgrade_to(unmigrated_engine, self.BEFORE_THE_VARIANT)
        add_columns(unmigrated_engine, (rule_sets.c.baguette_penalty,))
        return unmigrated_engine

    def test_felix_is_replaced_keeping_its_id_with_the_variant_on_and_every_other_option_unchanged(
        self, before_the_variant, operator_account_id, set_name, felix_before, felix_after
    ):
        earlier = a_set(operator_account_id, set_name, felix_before)
        save(before_the_variant, earlier)

        upgrade_to(before_the_variant, self.THE_VARIANT, operator_account_id)

        assert sets_of(before_the_variant, operator_account_id) == (
            RuleSet(earlier.id, operator_account_id, set_name, felix_after),
        )

    def test_a_migration_without_the_operator_account_leaves_felix_as_it_was(
        self, before_the_variant, operator_account_id, set_name, felix_before
    ):
        earlier = a_set(operator_account_id, set_name, felix_before)
        save(before_the_variant, earlier)

        upgrade_to(before_the_variant, self.THE_VARIANT)

        assert sets_of(before_the_variant, operator_account_id) == (earlier,)
