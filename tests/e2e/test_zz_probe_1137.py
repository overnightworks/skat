"""Temporary probe of lane 1137: never committed."""

import itertools
import json
import os
import uuid
from pathlib import Path

import pytest
from agents.turn import StopOutcome
from playwright.sync_api import expect

from skat.web.calling import AGENT_ADDERS_GROUP
from skat.web.tables import TABLE_STAND_SUFFIX, TABLES_PATH
from tests.e2e.support.lampe import stopped_line, thinking_eyes
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.people import DESKTOP, PHONE
from tests.e2e.support.tables import call_through_the_api, chair_of, open_new_table, sit_in, table_id_of, watch
from tests.e2e.support.turn_key import let_it_move

pytestmark = pytest.mark.e2e
OUT = Path(os.environ.get("PROBE_OUT", "/nonexistent"))
FORMS = {
    "360": {"viewport": {"width": 360, "height": 780}, "is_mobile": True, "has_touch": True},
    "390": PHONE,
    "1280": DESKTOP,
}
numbers = itertools.count(1)
TRACE = """(eyes) => new Promise((done) => {
    const samples = [];
    const start = performance.now();
    const step = (now) => {
        samples.push([Math.round(now - start), new DOMMatrixReadOnly(getComputedStyle(eyes).transform).m41]);
        if (now - start < 3400) requestAnimationFrame(step); else done(samples);
    };
    requestAnimationFrame(step);
})"""


def seat_of(owner, server, path, name):
    chairs = owner.request.get(f"{server.base_url}{TABLES_PATH}/{table_id_of(path)}").json()["chairs"]
    return next(chair["seat"] for chair in chairs if chair["occupant_name"] == name)


@pytest.mark.parametrize("width", ["360", "390", "1280"])
@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_probe_widths(width, open_person, e2e_server, member_of):
    form = FORMS[width]
    out = OUT / width
    out.mkdir(parents=True, exist_ok=True)
    size = {"record_video_size": form["viewport"]}
    n = next(numbers)
    owner = open_person(
        username=f"probe-owner-{n}", groups=(AGENT_ADDERS_GROUP,), record_video_dir=str(out / "video-owner"), **size, **form
    )
    path = open_new_table(owner, e2e_server)
    ben = open_person(username=f"probe-ben-{n}", **form)
    watch(ben, e2e_server, path)
    sit_in(ben, 2)
    watcher = open_person(username=f"probe-dora-{n}", record_video_dir=str(out / "video-watcher"), **size, **form)
    watch(watcher, e2e_server, path)
    pages = {"owner": owner, "ben": ben, "watcher": watcher}
    agent = ListeningAgent(e2e_server, member_of(owner).account.id, "Nova", f"agent-subject-probe-1137-{n}")
    try:
        call_through_the_api(owner, e2e_server, path, "Nova", 15)
        place = agent.invitation_within(owner, 15)
        agent.accept(place, keep_days=30) if width == "390" else agent.accept(place)
        seat = seat_of(owner, e2e_server, path, "Nova")
        let_it_move(owner)
        let_it_move(watcher)
        owner.wait_for_timeout(3500)

        def shot(state):
            for name, page in pages.items():
                page.screenshot(path=str(out / f"{name}-{state}.png"))
                chair_of(page, seat).screenshot(path=str(out / f"chair-{name}-{state}.png"))

        shot("idle")
        agent.state_turn(place, thinking=True)
        for page in pages.values():
            expect(thinking_eyes(page, seat)).to_have_count(1)
        trace = thinking_eyes(owner, seat).evaluate(TRACE)
        (out / "trace.json").write_text(json.dumps(trace))
        names = {name: chair_of(page, seat).get_attribute("aria-label") for name, page in pages.items()}
        (out / "names.json").write_text(json.dumps(names, ensure_ascii=False))
        owner.wait_for_timeout(3500)
        shot("thinking")
        for outcome in StopOutcome:
            agent.state_turn(place, stopped=outcome)
            for page in pages.values():
                expect(stopped_line(page, seat)).to_be_visible()
            owner.wait_for_timeout(900)
            shot(f"stopped-{outcome.value}")
        owner.wait_for_timeout(1500)
        agent.state_turn(place)
        owner.wait_for_timeout(1200)
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_probe_three_agents(open_person, e2e_server, member_of):
    out = OUT / "three"
    out.mkdir(parents=True, exist_ok=True)
    owner = open_person(username="probe-owner-three", groups=(AGENT_ADDERS_GROUP,), **DESKTOP)
    path = open_new_table(owner, e2e_server)
    stood = owner.request.post(
        f"{e2e_server.base_url}{TABLES_PATH}/{table_id_of(path)}{TABLE_STAND_SUFFIX}",
        data={"command_id": uuid.uuid4().hex},
        headers={"Origin": e2e_server.base_url},
    )
    assert stood.ok, stood.text()
    watcher = open_person(username="probe-dora-three", **PHONE)
    watch(watcher, e2e_server, path)
    agents = []
    try:
        places = []
        for name in ("Nova", "Raphael", "Leonardo"):
            agent = ListeningAgent(e2e_server, member_of(owner).account.id, name, f"agent-subject-probe-three-{name}")
            agents.append(agent)
            call_through_the_api(owner, e2e_server, path, name, 15)
            place = agent.invitation_within(owner, 15)
            agent.accept(place)
            places.append(place)
        let_it_move(watcher)
        watcher.wait_for_timeout(4000)
        session = watcher.context.new_cdp_session(watcher)
        session.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        watcher.evaluate(
            """() => {
                window.loafs = [];
                new PerformanceObserver((list) => {
                    for (const entry of list.getEntries()) window.loafs.push(Math.round(entry.duration));
                }).observe({ type: 'long-animation-frame' });
            }"""
        )
        watcher.wait_for_timeout(8000)
        before = watcher.evaluate("() => window.loafs.splice(0)")
        for agent, place in zip(agents, places, strict=True):
            agent.state_turn(place, thinking=True)
        expect(watcher.locator(".agent-eyes[data-thinking='true']")).to_have_count(3)
        watcher.wait_for_timeout(12000)
        during = watcher.evaluate("() => window.loafs.splice(0)")
        frames = watcher.evaluate(
            """() => new Promise((done) => {
                const gaps = []; let last = performance.now(); const start = last;
                const step = (now) => { gaps.push(Math.round(now - last)); last = now;
                    if (now - start < 5000) requestAnimationFrame(step); else done(gaps); };
                requestAnimationFrame(step);
            })"""
        )
        watcher.screenshot(path=str(out / "three-thinking.png"))
        (out / "loaf.json").write_text(
            json.dumps({"before": before, "during": during, "max_frame_gap": max(frames), "frames": len(frames)})
        )
    finally:
        for agent in agents:
            agent.close()
