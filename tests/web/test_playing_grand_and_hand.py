import pytest

from skat.engine.deal import Deal
from skat.engine.tricks import PlayRefusal
from skat.table.hand_state import playing_of
from skat.web.auction import TABLE_AUCTION_PASS_SUFFIX
from skat.web.declaration_tokens import GameToken
from skat.web.tables import TABLES_PATH
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.playing import (
    FOREHAND,
    MIDDLEHAND,
    REARHAND,
    card,
    cards,
    gains,
    game_of,
)

pytestmark = pytest.mark.integration

GRAND = "grand"


class TestGrandAndHandGamesReachTheirResult:
    def test_a_grand_after_taking_the_skat_is_won_with_the_matadors_the_skat_completes(self, table):
        # The skat holds the Kreuz jack, so middlehand has Kreuz, Pik and Herz jacks without the Karo jack: mit 3.
        # Spiel adds 1: (3 + 1) x 24 = 96. Won, so the score is 96 and the declarer gains 96 + 50 = 146.
        # Declarer points: tricks 3 to 8 are 64, the two cards put back (CQ 3, HK 4) add 7, so 71; opponents 120 - 71.
        table.with_deal(
            Deal(
                forehand=cards("DJ C7 SQ SK HA HQ CK S7 DA H7"),
                middlehand=cards("DT SJ CT D7 HK CA HJ CQ S9 D8"),
                rearhand=cards("HT SA H8 DK DQ ST S8 H9 C8 D9"),
                skat=cards("C9 CJ"),
            )
        )
        table.declared_after_putting_back(cards("CQ HK"), GameToken.GRAND)

        table.played_out(
            game_of(
                "SK S9 SA / DQ DA DT / C7 CA C8 / CJ ST DJ / SJ H8 HA",
                "HJ D9 H7 / CT HT CK / C9 S8 S7 / D8 DK SQ / H9 HQ D7",
            )
        )

        assert table.result() == table.result_fields(
            game=GRAND,
            matadors={"mit": True, "count": 3},
            base_value=24,
            levels=["spiel"],
            multiplier=4,
            list_bonus=50,
            won=True,
            game_value=96,
            settled_value=96,
            score=96,
            declarer_points=71,
            opponents_points=49,
            gains=gains(146, 0),
        )

    def test_a_lost_suit_game_ohne_three_counts_doubled_and_the_opponents_gain_forty_each(self, table):
        # Herz is ohne 3 (no Kreuz, Pik or Herz jack). Spiel adds 1: (3 + 1) x 10 = 40. The declarer has 31 points, so
        # the game is lost without Schneider: score -80, he gains -80 - 50 = -130 and each opponent 40.
        table.with_deal(
            Deal(
                forehand=cards("CA HA SJ DA DK CK HQ HJ DT S7"),
                middlehand=cards("C8 DJ H8 SK SQ HT DQ H9 CQ HK"),
                rearhand=cards("C9 S9 H7 CT CJ D9 SA ST D8 D7"),
                skat=cards("S8 C7"),
            )
        )
        table.declared_after_putting_back(cards("C8 S8"))

        table.played_out(
            game_of(
                "SJ DJ CJ / ST S7 SK / C9 CA CQ / DK DQ D9 / DT HT D7",
                "HK H7 HJ / CK C7 CT / D8 DA H9 / H8 S9 HQ / HA SQ SA",
            )
        )

        assert table.result() == table.result_fields(
            game="herz",
            matadors={"mit": False, "count": 3},
            base_value=10,
            levels=["spiel"],
            multiplier=4,
            list_bonus=-50,
            doubled=True,
            won=False,
            game_value=40,
            settled_value=40,
            score=-80,
            declarer_points=31,
            opponents_points=89,
            gains=gains(-130, 40),
        )

    def test_a_won_null_hand_game_has_a_fixed_value_and_no_base_matadors_or_levels(self, table):
        # Null Hand is worth 35 whatever the hand. The declarer takes two points only (no trick), so he wins:
        # score 35, he gains 35 + 50 = 85.
        table.with_deal(
            Deal(
                forehand=cards("HK SK DT CA HJ HA DQ HQ C9 H7"),
                middlehand=cards("DK C8 D7 HT H8 SA ST SJ CT S7"),
                rearhand=cards("D9 SQ DA CJ H9 S9 CK CQ C7 S8"),
                skat=cards("DJ D8"),
            )
        )
        table.declared_hand_game(GameToken.NULL)

        table.played_out(
            game_of(
                "HA H8 H9 / DQ D7 D9 / HJ HT S9 / H7 S7 CQ / C9 C8 CK",
                "DA DT DK / C7 CA CT / SK ST SQ / HQ SJ CJ / HK SA S8",
            )
        )

        assert table.result() == table.result_fields(
            game="null",
            hand=True,
            matadors=None,
            base_value=None,
            levels=[],
            multiplier=None,
            list_bonus=50,
            won=True,
            game_value=35,
            settled_value=35,
            score=35,
            declarer_points=2,
            opponents_points=118,
            gains=gains(85, 0),
        )

    def test_a_passed_in_hand_has_no_result(self, table):
        for position in (MIDDLEHAND, REARHAND, FOREHAND):
            answer = table.skat.client.post(
                f"{TABLES_PATH}/{table.table_id}{TABLE_AUCTION_PASS_SUFFIX}",
                json={"command_id": table.fresh_id(), "version": table.record.version},
                headers={"origin": TEST_PUBLIC_ORIGIN, **table.at[position]},
            )
            assert answer.status_code == 200, answer.text

        assert table.result() is None


class TestAJackInGrand:
    def test_a_jack_played_to_a_lead_of_its_printed_suit_is_refused_and_stays_in_the_hand(self, table):
        # Forehand leads SK. In Grand only the jacks are trump, so middlehand's SJ is trump and does not follow Pik.
        table.with_deal(
            Deal(
                forehand=cards("C7 C8 C9 CT CJ CQ CK CA SK S8"),
                middlehand=cards("S9 ST SJ SQ S7 SA H7 H8 H9 HT"),
                rearhand=cards("HJ HQ HK HA D7 D8 D9 DT DJ DQ"),
                skat=cards("DK DA"),
            )
        )
        table.declared_hand_game(GameToken.GRAND)
        table.accepted(card("SK"))

        table.refused(table.at[MIDDLEHAND], card("SJ"), PlayRefusal.MUST_FOLLOW)

        assert card("SJ") in playing_of(table.record).hands[MIDDLEHAND]
