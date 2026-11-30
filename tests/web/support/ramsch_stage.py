from skat.engine.deal import positions_from
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.mcp import AUCTION_PASS_TOOL
from skat.web.pushing import (
    TABLE_PUSHING_GRAND_HAND_SUFFIX,
    TABLE_PUSHING_PUSH_SUFFIX,
    TABLE_PUSHING_PUT_BACK_SUFFIX,
    TABLE_PUSHING_TAKE_SUFFIX,
)
from skat.web.tables import TABLES_PATH
from tests.support.payload_cards import DEALER_SEAT, with_known_deal
from tests.web.support.playing import (
    FOREHAND,
    MIDDLEHAND,
    PLAIN_DEAL,
    REARHAND,
    Table,
    card_body,
    three_pass,
)

SEATS = {position: seat for seat, position in positions_from(DEALER_SEAT).items()}
FOREHAND_SEAT, MIDDLEHAND_SEAT, REARHAND_SEAT = SEATS[FOREHAND], SEATS[MIDDLEHAND], SEATS[REARHAND]
VIEWERS = (FOREHAND, MIDDLEHAND, REARHAND, None)
SUFFIXES = {
    "take": TABLE_PUSHING_TAKE_SUFFIX,
    "put-back": TABLE_PUSHING_PUT_BACK_SUFFIX,
    "push": TABLE_PUSHING_PUSH_SUFFIX,
    "grand-hand": TABLE_PUSHING_GRAND_HAND_SUFFIX,
}
POINTS = {"occasion": "passed-in", "scoring": "points", "jungfrau": "doubles-loser", "durchmarsch": "wins-120"}


def stage_table(skat, rule="jacks-stay", deal=PLAIN_DEAL, extra=None, grand_hand=None, **changed):
    """A Ramsch table whose hand all three passed, so its stage runs; `rule` None leaves pushing off and `grand_hand`
    names the Grand Hand the stage allows or leaves off.
    """
    allowed = {} if grand_hand is None else {"grand_hand": grand_hand}
    pushing = {} if rule is None else {"pushing": {"rule": rule, **allowed}}
    table = Table(skat, {"ramsch": {**POINTS, **changed, **pushing}, **(extra or {})})
    table.with_deal(deal)
    three_pass(table)
    return table


def read(table, position=None):
    headers = table.watcher if position is None else table.at[position]
    return table.read_as(headers).json()


def step_body(put):
    return {"cards": [card_body(each) for each in put]} if put else None


def step(table, position, kind, put=()):
    return table.act(SUFFIXES[kind], table.at[position], body=step_body(put))


def accepted(table, position, kind, put=()):
    before = table.record.version
    answer = step(table, position, kind, put)
    assert answer.status_code == 200, answer.text
    assert table.record.version == before + 1
    return answer.json()


def refused(table, position, kind, reason, put=()):
    table.refused_act(SUFFIXES[kind], table.at[position], reason, body=step_body(put))


def play_stage(table, *plan):
    """Each seat in turn pushes the skat on ("push") or takes it and puts the very cards back ("back"); fewer than three
    choices leave the stage running at the next seat.
    """
    skat_cards = table.record.hand.skat
    for position, choice in zip((FOREHAND, MIDDLEHAND, REARHAND), plan, strict=len(plan) == 3):
        if choice == "push":
            accepted(table, position, "push")
        else:
            accepted(table, position, "take")
            accepted(table, position, "put-back", skat_cards)


def list_rows(table):
    table.skat.client.cookies.clear()
    answer = table.skat.client.get(f"{TABLES_PATH}/{table.table_id}{TABLE_LIST_SUFFIX}", headers=table.watcher)
    assert answer.status_code == 200, answer.text
    return answer.json()["entries"]


PUSHING = {"ramsch": {**POINTS, "pushing": {"rule": "jacks-stay"}}}
GRAND_HAND_ALLOWED = {"ramsch": {**POINTS, "pushing": {"rule": "jacks-stay", "grand_hand": "allowed"}}}


class AgentRamschTable(Table):
    """The agent opens a Ramsch table (with pushing unless the options say otherwise) and holds seat 1, the middlehand;
    two people sit at 2 and 3.
    """

    def __init__(self, skat, agent, options=PUSHING):
        self.skat = skat
        self._commands = iter(range(1, 1000))
        agent_headers = agent.admitted()
        self.table_id = agent.open_table(options=options).json()["id"]
        people = [skat.member() for _ in range(3)]
        for seat, (headers, _) in zip((2, 3), people[:2], strict=True):
            skat.sit(headers, self.table_id, seat, command_id=f"command-sit-{seat}")
        with_known_deal(skat, self.table_id)
        self.with_deal(PLAIN_DEAL)
        self.at = {MIDDLEHAND: agent_headers, REARHAND: people[0][0], FOREHAND: people[1][0]}
        self.watcher = people[2][0]


def at_the_agents_turn_in_the_stage(skat, agent, options):
    """Everyone passed and the forehand pushed the skat on, so the stage asks the agent in the middlehand chair."""
    table = AgentRamschTable(skat, agent, options)
    assert not agent.take_step(AUCTION_PASS_TOOL, table, command_id="agent-pass").is_error
    table.passes(REARHAND)
    table.passes(FOREHAND)
    table.act(SUFFIXES["push"], table.at[FOREHAND])
    return table
