"""2.1.3, CodeRabbit on PR #35: the findings that change what the code does or says."""
import argparse
import asyncio

from tapwright import thin


def _wait_on_a_frozen_app(other_acts: bool) -> tuple[list, str]:
    """A top touch's check left for agent a, then a's `wait 10` on a stuck app; `other_acts`: another agent's action
    lands during the sleep (the screen's generation moves)."""
    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright.device import AppNotAnswering

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        d._recheck["a"] = (("Lab", "com.example.lab"), d.control.clock(), d.control.person_generation)
        taken: list[tuple] = []

        async def taken_away(view, before, read=None, top=None, generation=None):
            taken.append(before)
            return "Mail came to the front after your touch; Lab was opened again."
        d._taken_away = taken_away
        fake_sleep = d.control.sleep

        async def sleep(seconds):
            await fake_sleep(seconds)
            if seconds == 10.0:
                if other_acts:  # agent b opens another app while a waits
                    await d.control.agent(lambda: asyncio.sleep(0))
                s.stuck = None  # the app answers again during the wait
                for _ in range(300):
                    if d.state == "live":
                        break
                    await asyncio.sleep(0.01)
        d.control.sleep = sleep
        r = await d.run_tool("a", "wait", {"seconds": 10.0, "screenshot": False})
        await finish(stop, task)
        return taken, r["text"]
    return asyncio.run(go())


def test_another_agents_action_during_a_long_wait_drops_the_deferred_banner_check():
    """CodeRabbit, PR #35 (daemon.py _wait_out): the check's age is measured to the wait's start, so another agent's action
    during the sleep went unseen and a's old app was opened again over it. Any action during the sleep drops the check."""
    taken, text = _wait_on_a_frozen_app(other_acts=True)
    assert taken == [] and "Mail came to the front" not in text, (taken, text)


def test_a_long_wait_with_no_other_action_keeps_the_deferred_banner_check():
    taken, text = _wait_on_a_frozen_app(other_acts=False)
    assert taken == [("Lab", "com.example.lab")] and "Mail came to the front after your touch" in text, (taken, text)


def test_another_agents_action_that_straddles_the_end_of_the_wait_drops_the_deferred_banner_check():
    """(2.1.3, REVIEW-LAST-213 M1) Agent b's action starts during a's sleep and is still going when it ends: the screen's
    generation moves only when it ends, so the compare after the sleep saw no move, and the real _taken_away (its read
    queued behind b's action) found b's app in front and opened a's again over it. The generation from before the sleep
    is compared inside the relaunch's own turn: no launch and no note."""
    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright.device import AppNotAnswering

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        d._recheck["a"] = (("Lab", "com.example.lab"), d.control.clock(), d.control.person_generation)
        fake_sleep = d.control.sleep
        b_go, b_task = asyncio.Event(), []

        async def b_opens_another_app():
            await b_go.wait()  # (b's open_app, still going when a's sleep ends)
            s.foreground = "com.example.mail"

        async def sleep(seconds):
            await fake_sleep(seconds)
            if seconds == 10.0:
                s.stuck = None  # the app answers again during the wait
                for _ in range(300):
                    if d.state == "live":
                        break
                    await asyncio.sleep(0.01)
                b_task.append(asyncio.ensure_future(d.control.agent(b_opens_another_app)))
                for _ in range(5):
                    await asyncio.sleep(0)  # (b holds the turn before a's wait goes on)
                asyncio.get_running_loop().call_later(0.05, b_go.set)
        d.control.sleep = sleep
        launched = len(s.launched)
        r = await d.run_tool("a", "wait", {"seconds": 10.0, "screenshot": False})
        await b_task[0]
        await finish(stop, task)
        return s.launched[launched:], s.foreground, r["text"]
    launched, front, text = asyncio.run(go())
    assert launched == [] and front == "com.example.mail", (launched, front, text)
    assert "came to the front after the touch" not in text and "Went back to" not in text, text


def _policy_warning(tmp_path, capsys) -> str:
    rules = tmp_path / "policy.json"
    rules.write_text('{"confirm": ["Archive"]}', encoding="utf-8")
    a = argparse.Namespace(client="a", phone=False, dedicated=False, apps=None, policy=str(rules), no_hints=False,
                           ux_rules=None, maps=None, accounts=None)
    thin._headers(a, "token", floor=False)
    return capsys.readouterr().err


def test_the_thin_calls_policy_warning_names_no_option_it_lacks(tmp_path, capsys, monkeypatch):
    """CodeRabbit, PR #35 (thin.py): `tapwright call` has no --no-policy, so its warning doesn't offer one; it names the
    bug check among what the words reach (server.FLOOR_TOOLS)."""
    monkeypatch.delenv("TAPWRIGHT_APPS", raising=False)
    err = _policy_warning(tmp_path, capsys)
    assert "--no-policy" not in err and "a bug check" in err, err
    assert "--no-policy" not in thin._parser().format_help()
