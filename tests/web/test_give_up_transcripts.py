"""The wire transcripts of the give-up scenarios: what the real backend said to each viewer of a table, as the page's
browser tests replay it.

A scenario deals a table, plays its setup out, and then makes its moves one stage at a time. For each viewer (the
watcher and the three chairs) the transcript holds the answers the page reads on its mount and, per stage, the commands
the viewer's page sends itself with the backend's answers and the stream's events the viewer receives. Every payload
is the backend's own and is checked against the wire models. With `SKAT_WIRE_TRANSCRIPTS_DIR` set, each transcript is
written there as one JSON file named after its scenario and viewer.
"""

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from skat.engine.deal import Position
from skat.web.call import CALL_ORIGIN_PATH, CallOrigin
from skat.web.calling import TABLE_AGENTS_SUFFIX
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.playing import (
    TABLE_GIVE_UP_AGREE_SUFFIX,
    TABLE_GIVE_UP_DECLINE_SUFFIX,
    TABLE_GIVE_UP_SUFFIX,
    TABLE_SHORTEN_SUFFIX,
)
from skat.web.tables import TABLE_STAND_SUFFIX, TABLES_PATH, TableAnswer
from tests.web.support.giving_up import SEAT
from tests.web.support.playing import Table
from tests.web.support.skat import event_streams_of, read_the_first_events
from tests.web.test_playing_give_up_consent import HERZ_GAME

TRANSCRIPT_DIRECTORY_VARIABLE = "SKAT_WIRE_TRANSCRIPTS_DIR"
FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
AFTER_TWO_TRICKS = HERZ_GAME[:6]
THIRD_TRICK_LEAD = HERZ_GAME[6:7]
WATCHER = "watcher"
ROLES = {WATCHER: None, "declarer": MIDDLEHAND, "forehand": FOREHAND, "rearhand": REARHAND}
# Short names, as people have them: the generated accounts' own names are too long for a phone's bar.
NAMES = {MIDDLEHAND: "Anna", FOREHAND: "Ben", REARHAND: "Cleo"}
PARTNER_AGREES = {"give_up": {"partner_agrees": True}}


@dataclass(frozen=True)
class Move:
    """A command or a card of one position. A move `by_page` is sent by that position's own page, with the version the
    page showed before its stage; any other move is made behind the page's back."""

    position: Position
    suffix: str | None = None
    by_page: bool = False


@dataclass(frozen=True)
class Scenario:
    """The cards played and the requests made before the page opens, then the stages the page lives through."""

    options: dict | None
    setup: tuple[Move, ...]
    stages: tuple[tuple[Move, ...], ...]
    played: tuple = AFTER_TWO_TRICKS


ASK = Move(MIDDLEHAND, TABLE_GIVE_UP_SUFFIX)
ASK_BY_PAGE = Move(MIDDLEHAND, TABLE_GIVE_UP_SUFFIX, by_page=True)
CARD = Move(FOREHAND)
NO_BY = {position: Move(position, TABLE_GIVE_UP_DECLINE_SUFFIX, by_page=True) for position in (FOREHAND, REARHAND)}
YES_BY = {position: Move(position, TABLE_GIVE_UP_AGREE_SUFFIX, by_page=True) for position in (FOREHAND, REARHAND)}
OPPONENT_ASKS = Move(FOREHAND, TABLE_GIVE_UP_SUFFIX)
GIVE_UP_BY_THE_OPPONENT = Move(FOREHAND, TABLE_GIVE_UP_SUFFIX, by_page=True)
SCENARIOS = {
    "declarer-asks": Scenario(None, (), ((ASK_BY_PAGE,),)),
    "a-no": Scenario(None, (ASK,), ((NO_BY[FOREHAND],),)),
    "request-with-a-no": Scenario(None, (ASK, Move(FOREHAND, TABLE_GIVE_UP_DECLINE_SUFFIX)), ()),
    "two-nos": Scenario(None, (ASK,), ((NO_BY[FOREHAND],), (NO_BY[REARHAND],))),
    "after-two-nos": Scenario(
        None, (ASK, Move(FOREHAND, TABLE_GIVE_UP_DECLINE_SUFFIX), Move(REARHAND, TABLE_GIVE_UP_DECLINE_SUFFIX)), ()
    ),
    "a-yes-after-a-no-from-the-one-who-said-no": Scenario(None, (ASK,), ((NO_BY[FOREHAND],), (YES_BY[FOREHAND],))),
    "a-yes-after-a-no-from-the-other": Scenario(None, (ASK,), ((NO_BY[FOREHAND],), (YES_BY[REARHAND],))),
    "a-chair-changes-hands": Scenario(None, (ASK,), ((NO_BY[FOREHAND],), (Move(MIDDLEHAND, TABLE_STAND_SUFFIX),))),
    "a-card-after-a-no": Scenario(None, (ASK,), ((NO_BY[FOREHAND],), (CARD,))),
    "a-card-took-the-request-back": Scenario(None, (ASK,), ((CARD, YES_BY[REARHAND]),)),
    "a-card-played": Scenario(None, (), ((CARD,),)),
    "opponent-asks": Scenario(PARTNER_AGREES, (OPPONENT_ASKS,), ()),
    "partner-agrees": Scenario(PARTNER_AGREES, (OPPONENT_ASKS,), ((YES_BY[REARHAND],),)),
    "partner-declines": Scenario(PARTNER_AGREES, (OPPONENT_ASKS,), ((NO_BY[REARHAND],),)),
    "ten-cards": Scenario(None, (), ((ASK_BY_PAGE,),), played=()),
    "nine-cards": Scenario(None, (), ((ASK_BY_PAGE,),), played=HERZ_GAME[:3]),
    "opponent-gives-up-at-once": Scenario(None, (), ((GIVE_UP_BY_THE_OPPONENT,),)),
    "opponent-taps-while-the-request-stands": Scenario(None, (ASK,), ((GIVE_UP_BY_THE_OPPONENT,),)),
    "declarer-gives-up-after-the-opponent-asked": Scenario(
        PARTNER_AGREES, (), ((OPPONENT_ASKS, Move(MIDDLEHAND, TABLE_GIVE_UP_SUFFIX, by_page=True)),)
    ),
    "declarer-shortens-after-the-opponent-asked": Scenario(
        PARTNER_AGREES, (), ((OPPONENT_ASKS, Move(MIDDLEHAND, TABLE_SHORTEN_SUFFIX, by_page=True)),)
    ),
    "a-chair-left-open": Scenario(None, (), ((Move(FOREHAND, TABLE_STAND_SUFFIX),),)),
    "a-request-with-the-running-points": Scenario({"show_running_points": True}, (ASK,), ()),
}


class Recording:
    """What one viewer's page reads and receives, filled while the scenario runs."""

    def __init__(self, table: Table, role: str, headers: dict) -> None:
        self.role = role
        self.headers = headers
        self.table = table
        self.reads: dict[str, dict] = {}
        self.stages: list[list[dict]] = []

    def read(self, path: str, *, found: bool = True) -> None:
        """The viewer's answer to a read of `path`; with `found` false, a table that has no such page leaves it out."""
        self.table.skat.client.cookies.clear()
        answer = self.table.skat.client.get(path, headers=self.headers)
        if not found and answer.status_code == 404:
            return
        assert answer.status_code == 200, answer.text
        self.reads[path] = {"status": answer.status_code, "body": answer.json()}

    def document(self, scenario: str, people: dict[str, str]) -> dict:
        return {
            "scenario": scenario,
            "role": self.role,
            "table": self.table.table_id,
            "people": people,
            "reads": self.reads,
            "stages": self.stages,
        }


def play(table: Table, move: Move, version: int):
    """The move's answer; a card is the holder's, whoever the move names."""
    if move.suffix is None:
        played = HERZ_GAME[len(table.record.progress.plays)]
        return table.send(table.at[table.holder_of(played)], played, version=version)
    if move.suffix == TABLE_STAND_SUFFIX:
        return table.skat.stand(table.at[move.position], table.table_id, command_id=table.fresh_id())
    return table.act(move.suffix, table.at[move.position], body={"version": version})


def named(table: Table) -> None:
    """The people of the three chairs under the names of `NAMES`."""
    chairs = list(table.record.chairs)
    for position, name in NAMES.items():
        chair = chairs[SEAT[position] - 1]
        chairs[SEAT[position] - 1] = replace(chair, occupant=replace(chair.occupant, display_name=name))
    table.skat.store.tables[table.table_id] = replace(table.record, chairs=tuple(chairs))


def people_of(table: Table) -> dict[str, str]:
    return {
        role: table.record.chairs[SEAT[position] - 1].occupant.display_name
        for role, position in ROLES.items()
        if position is not None
    }


def viewers_of(table: Table) -> dict[str, dict]:
    return {role: table.watcher if position is None else table.at[position] for role, position in ROLES.items()}


def the_events_up_to(events, version: int) -> list[dict]:
    """The stream's events up to the first view of `version`, as the wire carried them."""
    reached = []
    for name, data in events:
        reached.append({"kind": "stream", "event": name, "data": data})
        if name == "message" and TableAnswer.model_validate_json(data).version == version:
            break
    return reached


def transcripts_of(skat, name: str) -> dict[str, dict]:
    scenario = SCENARIOS[name]
    table = Table(skat, options=scenario.options)
    named(table)
    table.declared_hand_game()
    table.played_out(scenario.played)
    for move in scenario.setup:
        assert play(table, move, table.record.version).status_code == 200
    people = people_of(table)
    viewers = viewers_of(table)
    recordings = {role: Recording(table, role, headers) for role, headers in viewers.items()}
    for recording in recordings.values():
        recording.read(f"{TABLES_PATH}/{table.table_id}")
        recording.read(CALL_ORIGIN_PATH)
        recording.read(f"{TABLES_PATH}/{table.table_id}{TABLE_AGENTS_SUFFIX}")
    first_rounds = []

    def first_round(events) -> None:
        first_rounds.append(
            [{"kind": "stream", "event": name, "data": data} for name, data in read_the_first_events(events)]
        )

    with event_streams_of(
        skat, table.table_id, [(headers, None) for headers in viewers.values()], opened=first_round
    ) as streams:
        for recording, first in zip(recordings.values(), first_rounds, strict=True):
            recording.stages.append(first)
        for stage in scenario.stages:
            seen = table.record.version
            exchanges = {role: [] for role in ROLES}
            for move in stage:
                answer = play(table, move, seen)
                if not move.by_page:
                    assert answer.status_code == 200, answer.text
                if move.by_page:
                    role = next(role for role, position in ROLES.items() if position == move.position)
                    exchanges[role].append(
                        {
                            "kind": "exchange",
                            "method": "POST",
                            "path": f"{TABLES_PATH}/{table.table_id}{move.suffix}",
                            "body": {"version": seen},
                            "status": answer.status_code,
                            "answer": answer.json(),
                        }
                    )
            for (role, recording), events in zip(recordings.items(), streams, strict=True):
                pushed = [] if table.record.version == seen else the_events_up_to(events, table.record.version)
                recording.stages.append([*exchanges[role], *pushed])
    for recording in recordings.values():
        recording.read(f"{TABLES_PATH}/{table.table_id}{TABLE_LIST_SUFFIX}")
        recording.read(f"{TABLES_PATH}/{table.table_id}{TABLE_LIST_SUFFIX}/1", found=False)
    return {role: recording.document(name, people) for role, recording in recordings.items()}


def written(documents: dict[str, dict], directory: Path) -> None:
    for role, document in documents.items():
        (directory / f"{document['scenario']}.{role}.json").write_text(json.dumps(document), encoding="utf-8")


@pytest.mark.parametrize("name", SCENARIOS)
def test_every_payload_of_a_scenario_is_a_backend_answer_of_the_wire_models(skat, name):
    documents = transcripts_of(skat, name)

    for document in documents.values():
        TableAnswer.model_validate(document["reads"][f"{TABLES_PATH}/{document['table']}"]["body"])
        CallOrigin.model_validate(document["reads"][CALL_ORIGIN_PATH]["body"])
        for step in (step for stage in document["stages"] for step in stage):
            if step["kind"] == "stream" and step["event"] == "message":
                TableAnswer.model_validate_json(step["data"])
            if step["kind"] == "exchange" and step["status"] == 200:
                TableAnswer.model_validate(step["answer"])
    if (directory := os.environ.get(TRANSCRIPT_DIRECTORY_VARIABLE)) is not None:
        written(documents, Path(directory))
