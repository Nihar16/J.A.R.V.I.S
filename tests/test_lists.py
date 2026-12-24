"""Shopping and to-do lists, kept in Home Assistant (the demo house here)."""

import pytest

import lists
import smarthome
import tools
from helpers import call


def open_items(entity_id="todo.shopping_list"):
    return [x["summary"] for x in smarthome.home.todo[entity_id] if x["status"] == "needs_action"]


def test_show_the_shopping_list():
    text = call("show_list")
    assert text == "Shopping List:\n- Milk\n- Eggs"  # Coffee is already ticked off


def test_add_items_skips_ones_already_on_the_list():
    assert call("add_to_list", items=["bread", "milk", " ", "Bananas"]) == \
        "Added to Shopping List: bread, Bananas. Already on it: milk."
    assert open_items() == ["Milk", "Eggs", "bread", "Bananas"]
    assert smarthome.home.entities["todo.shopping_list"]["state"] == "4"


def test_tick_off_by_part_of_the_name():
    call("add_to_list", items=["Oat milk 2L", "Almond milk"])
    assert call("check_off", items=["eggs", "milk"]) == "Ticked off Shopping List: Eggs, Milk."  # same words win
    text = call("check_off", items=["milk"])
    assert text == "Which one? milk (Oat milk 2L or Almond milk)."  # ask, don't guess
    assert call("check_off", items=["oat milk"]) == "Ticked off Shopping List: Oat milk 2L."
    assert call("check_off", items=["caviar"]) == "Not on the list: caviar."
    assert open_items() == ["Almond milk"]


def test_remove_deletes_instead_of_ticking_off():
    assert call("check_off", items=["eggs"], remove=True) == "Removed from Shopping List: Eggs."
    assert "Eggs" not in [x["summary"] for x in smarthome.home.todo["todo.shopping_list"]]


@pytest.mark.parametrize("name", ["chores", "Chores", "my chores list", "todo.chores"])
def test_other_lists_by_name(name):
    call("add_to_list", items=["fix the tap"], list_name=name)
    assert open_items("todo.chores") == ["Take out the bins", "fix the tap"]


def test_all_lists_and_unknown_list():
    text = call("show_list", list_name="all")
    assert "Shopping List:" in text and "Chores:\n- Take out the bins" in text
    text, is_error = tools.run_tool("show_list", {"list_name": "holiday packing"})
    assert is_error and "The lists are: Shopping List, Chores" in text


def test_chosen_shopping_list(monkeypatch):
    monkeypatch.setenv("JARVIS_SHOPPING_LIST", "chores")
    assert call("show_list").startswith("Chores:")


def test_real_home_assistant_requests(monkeypatch):
    """The calls a real Home Assistant gets: todo.get_items with ?return_response, then add_item."""
    sent = []

    class Reply:
        def __init__(self, body):
            self.status_code, self.body, self.text = 200, body, ""

        def json(self):
            return self.body

        def raise_for_status(self):
            pass

    def post(url, headers=None, json=None, timeout=None):
        sent.append((url, json))
        if "get_items" in url:
            return Reply({"changed_states": [], "service_response": {
                "todo.shopping_list": {"items": [{"summary": "Milk", "uid": "abc", "status": "needs_action"}]}}})
        return Reply([])

    ha = smarthome.HomeAssistant("http://ha.local:8123", "token")
    monkeypatch.setattr(ha, "states", lambda: [
        {"entity_id": "todo.shopping_list", "state": "1", "attributes": {"friendly_name": "Shopping List"}}])
    monkeypatch.setattr(smarthome, "home", ha)
    monkeypatch.setattr(smarthome.requests, "post", post)

    assert call("add_to_list", items=["milk", "tea"]) == "Added to Shopping List: tea. Already on it: milk."
    assert sent[0] == ("http://ha.local:8123/api/services/todo/get_items?return_response",
                       {"entity_id": "todo.shopping_list", "status": ["needs_action"]})
    assert sent[1] == ("http://ha.local:8123/api/services/todo/add_item", {"entity_id": "todo.shopping_list", "item": "tea"})
    call("check_off", items=["milk"])
    assert sent[-1] == ("http://ha.local:8123/api/services/todo/update_item",
                        {"entity_id": "todo.shopping_list", "item": "abc", "status": "completed"})


def test_no_lists_explains_how_to_add_one(monkeypatch):
    monkeypatch.setattr(smarthome.home, "entities", {k: v for k, v in smarthome.home.entities.items()
                                                      if not k.startswith("todo.")})
    text, is_error = tools.run_tool("show_list", {})
    assert is_error and "Shopping List integration" in text
    assert lists  # imported for its tools
