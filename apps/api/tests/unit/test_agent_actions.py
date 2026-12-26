"""Everything a person can do in the pages has a tool, or a written reason why not."""

from pathlib import Path

import pytest

from tavan_api.mcp import Authority
from tavan_api.mcp.actions import ACTIONS, COVERED, DRAFT, NO_TOOL, OURS, PERSON, document
from tavan_api.mcp.registry import REQUIRED, _clip, _dependants, inputs, routes
from tavan_api.mcp.tools import CATALOG, FIRST

# asked with a body, but nothing is saved
LOOKS: set[str] = {
    "POST /assessments/from-job",
    "POST /assessments/{assessment_id}/comparisons",
    "POST /badges/verify",
}
REPO = Path(__file__).resolve().parents[4]


def test_every_route_has_a_tool_or_a_reason() -> None:
    named = [{a.route for a in ACTIONS}, set(COVERED), set(NO_TOOL)]
    assert set().union(*named) == set(routes())
    assert sum(len(part) for part in named) == len(routes()), "a route is named twice"
    assert set(COVERED.values()) <= set(CATALOG)
    assert len({a.name for a in ACTIONS} | set(FIRST)) == len(ACTIONS) + len(FIRST)


def test_a_tool_asks_for_the_scope_its_route_asks_for() -> None:
    for action in ACTIONS:
        scopes: set[str] = set()
        for dependant in _dependants(routes()[action.route].dependant):
            call = dependant.call
            for cell in getattr(call, "__closure__", None) or ():
                value = cell.cell_contents
                scopes |= {
                    v
                    for v in (value if isinstance(value, tuple) else (value,))
                    if isinstance(v, str) and v.startswith("tavan.")
                }
        # a route without a scope checks the person itself
        assert not scopes or action.scope in scopes, f"{action.name}: the route asks for {scopes}"


def test_classes_fit_what_the_route_does() -> None:
    for action in ACTIONS:
        method = action.route.split(" ")[0]
        if action.authority is Authority.READ:
            assert method == "GET" or action.route in LOOKS, action.name
        elif method == "GET":  # a file with personal data: the person takes it on the page
            assert action.authority is Authority.CRITICAL, action.name
        if action.authority is Authority.WRITE and method != "DELETE":
            assert action.undo, action.name


def test_every_change_the_owner_allowed_with_a_yes_always_waits() -> None:
    """``outward`` runs without a yes when a company lets its assistant act alone; ``critical`` never.
    Only a private draft may be written without asking, and the route itself checks that it is one."""
    new = {"create_question", "draft_test_questions"}
    for action in ACTIONS:
        if {action.scope, action.name} & OURS and action.authority is not Authority.READ:
            draft = action.name in new or action.headers == DRAFT
            assert action.authority is (Authority.WRITE if draft else Authority.CRITICAL), (
                action.name
            )
        if action.after_yes:
            assert action.authority is Authority.CRITICAL, action.name
            assert action.undo or action.name == "send_question_to_review", action.name


def test_tools_of_person_only_routes_are_listed() -> None:
    """An agent never acts through a route for people only: it gets the page."""
    found = set()
    for action in ACTIONS:
        for dependant in _dependants(routes()[action.route].dependant):
            cells = getattr(dependant.call, "__closure__", None) or ()
            names = getattr(getattr(dependant.call, "__code__", None), "co_freevars", ())
            named = dict(zip(names, (cell.cell_contents for cell in cells), strict=True))
            if named.get("human") is True or named.get("human_only") is True:
                found.add(action.name)
    assert found - {a.name for a in ACTIONS if a.page_only} == (
        PERSON
        - {
            "list_grading_tasks",
            "get_grading_task",
            "take_grading_task",
            "return_grading_task",
            "get_test_usage",
        }
    ) | {name for name in OURS if ":" not in name}


@pytest.mark.parametrize("action", ACTIONS, ids=lambda a: a.name)
def test_the_name_and_the_first_sentence_say_the_action(action) -> None:
    assert "_" in action.name and action.name == action.name.lower()
    assert action.text.endswith(".") and 20 < len(action.text) < 260
    names = [one.name for one in inputs(action)]
    assert len(names) == len(set(names))


def test_the_document_is_current() -> None:
    path = REPO / "docs" / "agent-actions.md"
    assert path.read_text() == document(), (
        "run: python -m tavan_api.mcp.actions > docs/agent-actions.md"
    )


def test_a_long_list_says_how_many_there_are_and_has_a_way_to_the_rest() -> None:
    """A tool that cut its list in silence made the model ask again and again (another product)."""
    lists = [
        a
        for a in ACTIONS
        if a.authority is Authority.READ and a.name.startswith(("list_", "search_"))
    ]
    names = {a.name: {one.name for one in inputs(a)} for a in lists}
    assert all(names[a.name] & {"limit", "page"} for a in lists)
    rows = [{"id": str(n)} for n in range(45)]
    paged = next(a for a in lists if "page" in names[a.name])
    second, left = _clip({"items": rows}, paged, "", page=2)
    assert [row["id"] for row in second["items"]] == [str(n) for n in range(20, 40)]
    assert left == "21-40 of 45 shown; call again with page=3 for the next ones"
    assert _clip(rows, paged, "", page=3)[1] == "41-45 of 45 shown"
    assert _clip(rows[:20], paged, "") == (rows[:20], None)
    # a route with its own limit gave these rows and a cursor behind the last: none may be dropped
    for a in lists:
        if "cursor" in names[a.name]:
            kept, left = _clip({"items": rows, "next_cursor": "c"}, a, "", limit=45)
            assert len(kept["items"]) == 45 and left and "cursor=next_cursor" in left
        elif "limit" in names[a.name]:
            kept, left = _clip({"items": rows}, a, "", limit=45)
            assert len(kept["items"]) == 45 and left and "there may be more" in left


def test_what_decides_who_when_or_how_much_is_never_left_to_a_default() -> None:
    for action in ACTIONS:
        needed = {one.source for one in inputs(action) if one.default is REQUIRED}
        assert set(action.must) <= needed, action.name
