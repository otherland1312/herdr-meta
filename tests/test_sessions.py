import json
import os
import time

import pytest

from herdr_meta import config, sessions
from herdr_meta.agents import of


def refused(*args):
    with pytest.raises(SystemExit) as e:
        sessions.main(list(args))
    assert str(e.value).startswith("NOT DONE")
    return str(e.value)


def prompts(herdr):
    return [c for c in herdr.calls() if c[:2] == ["agent", "prompt"]]


def test_blocked_first_then_finished(herdr, capsys):
    """@relation(R-SES-1, TC-SES-1, scope=function)"""
    herdr.add("w1:p1", "busy one", "working")
    herdr.add("w1:p2", "finished one", "done")
    herdr.add("w1:p3", "asking one", "blocked", name="other")
    herdr.add("w1:p4", "meta", "idle", name="meta")
    sessions.main(["sessions"])
    out = capsys.readouterr().out
    assert out.index("asking one") < out.index("finished one") < out.index("busy one")
    assert "w1:p4" not in out


def test_list_shows_last_words_of_both(herdr, capsys):
    """@relation(R-SES-1, TC-SES-1, scope=function)"""
    herdr.add("w1:p1", "shop", talk=[("user", "make it blue"), ("assistant", "Done. Shall I push it?"),
                                     ("user", "<task-notification>x</task-notification>")])
    sessions.main(["sessions"])
    out = capsys.readouterr().out
    assert "user last said: make it blue" in out and "Shall I push it?" in out


def test_peek_shows_the_conversation(herdr, capsys):
    """@relation(R-SES-2, TC-SES-2, scope=function)"""
    herdr.add("w1:p1", "shop", talk=[("user", "first"), ("assistant", "second")])
    sessions.main(["peek", "shop", "-n", "1"])
    out = capsys.readouterr().out
    assert "second" in out and "first" not in out


def test_show_goes_to_the_session(herdr):
    """@relation(R-SES-3, TC-SES-3, scope=function)"""
    herdr.add("w1:p1", "shop")
    sessions.main(["show", "sho"])
    assert ["agent", "focus", "w1:p1"] in herdr.calls()


def test_message_arrives_and_is_logged(herdr, capsys):
    """@relation(R-SEND-1, R-SEND-5, TC-SEND-1, TC-SEND-5, scope=function)"""
    path = herdr.add("w1:p1", "shop")
    sessions.main(["send", "w1:p1", "Add a “dark” button, für alle"])
    assert "für alle" in path.read_text()
    assert "SENT to w1:p1 shop" in capsys.readouterr().out
    log = json.loads((herdr.folder / "home" / "state" / "sent.jsonl").read_text())
    assert log["confirmed"] and log["title"] == "shop" and log["text"].startswith("(By voice, through meta) Add")


def test_says_when_arrival_is_not_confirmed(herdr, capsys):
    """@relation(R-SEND-1, TC-SEND-1, scope=function)"""
    herdr.add("w1:p1", "shop")
    herdr.state["agents"][0]["transcript"] = None
    herdr.save()
    sessions.main(["send", "w1:p1", "hello"])
    assert "not confirmed" in capsys.readouterr().out


@pytest.mark.parametrize("status", ["blocked", "unknown"])
def test_never_writes_into_a_question(herdr, status):
    """@relation(R-SEND-2, TC-SEND-2, scope=function)"""
    herdr.add("w1:p1", "shop", status)
    refused("send", "shop", "yes")
    assert not prompts(herdr)


def test_never_writes_into_an_unknown_dialog(herdr):
    """@relation(R-SEND-2, TC-SEND-2, scope=function)"""
    herdr.add("w1:p1", "shop", screen=" Trust this folder?\n   Yes")
    assert "dialog" in refused("send", "shop", "yes")
    assert not prompts(herdr)


def test_keeps_unsent_text_of_the_user(herdr):
    """@relation(R-SEND-3, TC-SEND-3, scope=function)"""
    herdr.add("w1:p1", "shop", screen="\x1b[0m❯\xa0\x1b[0mhalf a thought\x1b[0m")
    assert "half a thought" in refused("send", "shop", "hello")
    assert not prompts(herdr)


@pytest.mark.parametrize("box, left", [
    ("❯ first line\n  second line\n", "first line second line"),
    ("❯ \n  the first line is empty\n", "the first line is empty"),
    ("❯ \x1b[2mhint\x1b[22m real\n", "real"),
    ("❯ \x1b[0;2;38;5;7mhint\x1b[0m\n", ""),
    ("\x1b[38;2;168;168;168m❯ grey but typed\x1b[0m\n", "grey but typed"),
])
def test_reads_the_whole_input_box(herdr, box, left):
    """@relation(R-SEND-3, TC-SEND-3, scope=function)"""
    herdr.add("w1:p1", "shop", screen=f"❯ an old message\n● done\n────\n{box}────\n  auto mode on")
    assert of("claude").draft("w1:p1") == left


def test_a_dim_suggestion_is_not_unsent_text(herdr):
    """@relation(R-SEND-3, TC-SEND-3, scope=function)"""
    herdr.add("w1:p1", "shop", screen='\x1b[0m❯\xa0\x1b[2mTry "fix the bug"\x1b[0m')
    sessions.main(["send", "shop", "hello"])
    assert len(prompts(herdr)) == 1


def test_a_target_must_be_clear(herdr):
    """@relation(R-SEND-4, TC-SEND-4, scope=function)"""
    herdr.add("w1:p1", "shop front")
    herdr.add("w1:p2", "shop back")
    assert "0 sessions" in refused("send", "shop", "hello")      # a part of a title is not enough to send
    assert "2 things" in refused("jump", "shop")
    assert "0 sessions" in refused("send", "garden", "hello")
    assert not prompts(herdr)


@pytest.mark.parametrize("text", ["/clear", "!rm x", "#note", "  "])
def test_no_commands_as_messages(herdr, text):
    """@relation(R-SEND-4, TC-SEND-4, scope=function)"""
    herdr.add("w1:p1", "shop")
    refused("send", "shop", text)
    assert not prompts(herdr)


def test_any_other_agent_gets_messages_when_it_is_finished(herdr, capsys):
    """@relation(R-MOD-2, TC-MOD-2, scope=function)"""
    herdr.add("w1:p1", "shop", agent="codex", screen="codex is ready")
    sessions.main(["send", "shop", "hello"])
    assert "SENT to w1:p1 shop: it is starting" in capsys.readouterr().out
    herdr.state["agents"][0]["agent_status"] = "working"
    herdr.save()
    assert "is working" in refused("send", "shop", "hello")
    assert len(prompts(herdr)) == 1


def test_any_other_agent_is_read_from_its_screen(herdr, capsys):
    """@relation(R-MOD-2, TC-MOD-2, scope=function)"""
    herdr.add("w1:p1", "shop", "blocked", agent="gemini", screen="May I delete the photos?")
    sessions.main(["sessions"])
    sessions.main(["peek", "shop"])
    assert capsys.readouterr().out.count("May I delete the photos?") >= 2


def test_answer_without_a_hook(herdr):
    """@relation(R-MOD-1, R-TALK-5, TC-MOD-1, TC-TALK-5, scope=function)"""
    sessions.main(["answer", "It is in the shop."])
    assert config.read_json(config.state_file("reply"))["text"] == "It is in the shop."


def test_the_window_sees_what_meta_does(herdr):
    """@relation(R-TALK-5, TC-TALK-5, scope=function)"""
    herdr.add("w1:p1", "shop")
    (config.home() / "state").mkdir(parents=True)
    sessions.main(["send", "shop", "hello"])
    assert config.read_json(config.state_file("progress"))["text"] == "Putting the message in"


@pytest.fixture
def waiting(herdr):
    """Five sessions with a question, one finished, one that works, one that is seen. Gives the five, longest wait first."""
    order = ["garden", "shop", "thesis", "game", "taxes"]
    for i, name in enumerate(reversed(order)):
        path = herdr.add(f"w{i}:p1", name, "blocked")
        os.utime(path, (time.time() - 600 * (i + 1),) * 2)
    herdr.add("w5:p1", "letter", "done")
    herdr.add("w6:p1", "music", "working")
    herdr.add("w7:p1", "photos", "idle")
    return order


def in_front(herdr):
    herdr.state = json.loads((herdr.folder / "herdr.json").read_text())
    return next((a["terminal_title_stripped"] for a in herdr.state["agents"] if a.get("focused")), None)


def change(herdr, name, status):
    """The user answers, or the session asks again."""
    a = next(a for a in herdr.state["agents"] if a["terminal_title_stripped"] == name)
    a["agent_status"], a["state_change_seq"] = status, a["state_change_seq"] + 1
    herdr.save()


def test_one_after_another_through_five_questions(herdr, waiting):
    """@relation(R-SES-4, TC-SES-4, scope=function)"""
    for name in waiting:
        assert "asks you something" in sessions.go_on()
        assert in_front(herdr) == name
        change(herdr, name, "working")      # answered
    assert sessions.go_on() == "letter is finished. This is the last one."
    assert in_front(herdr) == "letter"
    assert sessions.go_on() == "Nothing is waiting for you."
    assert in_front(herdr) == "letter"


def test_skipped_questions_come_again_in_the_next_round(herdr, waiting):
    """@relation(R-SES-4, TC-SES-4, scope=function)"""
    shown = []
    for _ in range(6):
        sessions.go_on()
        shown.append(in_front(herdr))
        if shown[-1] in ("garden", "game"):
            change(herdr, shown[-1], "working")
    assert shown == [*waiting, "letter"]
    assert sessions.go_on() == "You have seen all. Still waiting: shop, thesis, taxes."
    assert "2 more after this" in sessions.go_on()
    assert in_front(herdr) == "shop"


def test_a_new_question_comes_in_the_same_round(herdr, waiting):
    """@relation(R-SES-4, TC-SES-4, scope=function)"""
    sessions.go_on()
    change(herdr, "garden", "working")
    sessions.go_on()
    change(herdr, "garden", "blocked")
    sessions.go_on()
    assert in_front(herdr) == "garden"


def test_the_session_in_front_is_not_shown_again(herdr):
    """@relation(R-SES-4, TC-SES-4, scope=function)"""
    herdr.add("w1:p1", "garden", "blocked", focused=True)
    assert sessions.go_on() == "Only the session in front of you is still waiting."
    herdr.add("w2:p1", "shop", "blocked")
    assert "shop" in sessions.go_on()


def test_meta_itself_is_never_shown(herdr):
    """@relation(R-SES-4, TC-SES-4, scope=function)"""
    herdr.add("w1:p1", "Claude Code", "blocked", cwd=str(config.home()))      # it starts and has no name yet
    assert sessions.go_on() == "Nothing is waiting for you."


def test_nothing_is_written_while_going_through(herdr, waiting):
    """@relation(R-SES-4, R-SEND-2, TC-SES-4, TC-SEND-2, scope=function)"""
    for _ in range(8):
        sessions.go_on()
    assert {tuple(c[:2]) for c in herdr.calls()} == {("agent", "list"), ("agent", "focus"), ("agent", "read")}


def test_a_name_that_is_a_title_and_a_tab_is_refused(herdr):
    """@relation(R-SEND-1, TC-SEND-1, scope=function)"""
    herdr.add("w1:p1", "Fix login bug", tab_id="w1:t1")
    herdr.add("w2:p1", "shop", tab_id="w2:t1")
    herdr.state["tabs"] = [{"tab_id": "w1:t1", "label": "Shop"}, {"tab_id": "w2:t1", "label": "old things"}]
    herdr.save()
    assert "2 sessions match" in refused("send", "shop", "hello")
    assert not prompts(herdr)
    sessions.main(["send", "old things", "hello"])
    assert len(prompts(herdr)) == 1


def test_a_finished_session_with_a_question_stays_until_it_works_again(herdr):
    """@relation(R-SES-7, TC-SES-7, scope=function)"""
    herdr.add("w1:p1", "thesis", "done", [("assistant", "Chapter 3 is finished. Shall I start with chapter 4?")])
    os.utime(herdr.state["agents"][0]["transcript"], (1, time.time() - 60))      # it waits longest
    herdr.add("w2:p1", "letter", "done", [("assistant", "The letter is written and lies in the folder.")])
    herdr.add("w3:p1", "photos", "idle", [("assistant", "Shall I sort them?")])      # the user went there without us
    first, second = sessions.go_on(), sessions.go_on()
    assert "Shall I start with chapter 4?" in first + second and "The letter is written" in first + second
    assert sessions.go_on() == "You have seen all. Still waiting: thesis."
    assert sessions.go_on().startswith("thesis still waits. This is the last one.")
    in_front(herdr)
    change(herdr, "thesis", "working")
    change(herdr, "thesis", "idle")
    assert sessions.go_on() == "Nothing is waiting for you."


def test_a_key_brings_a_session_back_later_and_takes_it_out(herdr, capsys):
    """@relation(R-SES-7, TC-SES-7, scope=function)"""
    herdr.add("w1:p1", "photos", "idle", focused=True)
    herdr.add("w2:p1", "shop", "blocked")
    sessions.main(["later"])
    assert any(c[:2] == ["notification", "show"] and "photos waits for you again" in c[-1] for c in herdr.calls())
    sessions.main(["sessions"])
    assert "wants to come back" in capsys.readouterr().out
    assert sessions.go_on().startswith("shop asks")      # photos was in front, so it comes in the next round
    assert sessions.go_on() == "You have seen all. Still waiting: shop, photos."
    assert sessions.go_on().startswith("photos still waits")
    assert sessions.later() == "photos no longer waits."
    assert "photos" not in sessions.go_on() + sessions.go_on()


@pytest.mark.parametrize("status, says", [("blocked", "waits anyway"), ("working", "when it is finished")])
def test_later_says_when_it_is_not_needed(herdr, status, says):
    """@relation(R-SES-7, TC-SES-7, scope=function)"""
    assert sessions.later() == "There is no session in front of you."
    herdr.add("w1:p1", "shop", status, focused=True)
    assert says in sessions.later()


def test_a_typed_message_does_not_say_by_voice(herdr):
    """@relation(R-TALK-10, TC-TALK-10, scope=function)"""
    herdr.add("w1:p1", "shop")
    config.state_file("request").parent.mkdir(parents=True, exist_ok=True)
    config.write_json(config.state_file("request"), {"time": time.time(), "typed": True})
    sessions.main(["send", "shop", "hello"])
    assert prompts(herdr)[0][3] == "(Through meta) hello"
