"""
Shopping and to-do lists, kept in Home Assistant, so the same list is on your phone:
"add milk and bread to the shopping list", "what's on the shopping list?", "I got the milk",
"add 'fix the tap' to my chores".

Home Assistant's built-in Shopping List integration gives you todo.shopping_list, and the
Home Assistant phone app shows it (and any other to-do list) and lets you tick things off.
JARVIS_SHOPPING_LIST picks a different list as "the shopping list" (an entity id or a name).
Needs Home Assistant 2024.8 or newer, to read a list's items.
"""

import os

import smarthome
from tools import tool


def _lists():
    return [e for e in smarthome.home.states() if e["entity_id"].startswith("todo.")]


def _find_list(name=None):
    lists = _lists()
    if not lists:
        raise ValueError("There are no to-do lists in Home Assistant. Add the Shopping List integration "
                         "(Settings > Devices & services > Add integration > Shopping List).")
    wanted = (name or "").strip().lower() or os.getenv("JARVIS_SHOPPING_LIST", "").strip().lower()
    if not wanted or wanted in ("shopping", "shopping list", "groceries", "grocery list"):
        wanted = wanted or "shopping"
        shopping = [e for e in lists if "shopping" in e["entity_id"] or "shopping" in smarthome._name(e).lower()
                    or "grocer" in smarthome._name(e).lower()]
        if shopping:
            return shopping[0]
        if len(lists) == 1:
            return lists[0]
    for e in lists:  # exact entity id or name first, then a word match ("chores" -> "Chores List")
        if wanted in (e["entity_id"].lower(), smarthome._name(e).lower()):
            return e
    words = [w for w in wanted.replace("todo.", "").replace("_", " ").split() if w not in ("list", "my", "the")]
    found = [e for e in lists if words and all(w in (e["entity_id"] + " " + smarthome._name(e)).lower() for w in words)]
    if len(found) == 1:
        return found[0]
    names = ", ".join(smarthome._name(e) for e in lists)
    raise ValueError(f"I don't know which list '{name or wanted}' is. The lists are: {names}.")


def _items(entity_id, status=("needs_action",)):
    answer = smarthome.home.ask("todo", "get_items", {"entity_id": entity_id, "status": list(status)})
    return answer.get(entity_id, {}).get("items", [])


def _match(items, name):
    """The list items that `name` means: the same words first, then a part ("milk" -> "Oat milk")."""
    n = name.strip().lower()
    exact = [x for x in items if x["summary"].strip().lower() == n]
    return exact or [x for x in items if n in x["summary"].lower() or x["summary"].lower() in n]


if smarthome.home is not None:

    @tool("Add items to the shopping list, or to another to-do list the user names (e.g. 'chores'). "
          "One item per entry: 'milk and two loaves of bread' is ['milk', 'bread (2 loaves)'].",
          {"items": {"type": "array", "items": {"type": "string"}, "description": "The things to add."},
           "list_name": {"type": "string", "description": "Optional list name. Default: the shopping list."}},
          optional=("list_name",))
    def add_to_list(items, list_name=None):
        todo = _find_list(list_name)
        on_it = {x["summary"].strip().lower() for x in _items(todo["entity_id"])}
        added, already = [], []
        for item in (i.strip() for i in items if i and i.strip()):
            if item.lower() in on_it:
                already.append(item)
                continue
            smarthome.home.call("todo", "add_item", {"entity_id": todo["entity_id"], "item": item})
            on_it.add(item.lower())
            added.append(item)
        parts = []
        if added:
            parts.append(f"Added to {smarthome._name(todo)}: {', '.join(added)}.")
        if already:
            parts.append(f"Already on it: {', '.join(already)}.")
        return " ".join(parts) or "Nothing to add."

    @tool("Show what's on the shopping list, or on another to-do list the user names. "
          "Leave list_name out for the shopping list; use 'all' to see every list.",
          {"list_name": {"type": "string", "description": "Optional list name, or 'all'. Default: the shopping list."}},
          optional=("list_name",))
    def show_list(list_name=None):
        todos = _lists() if (list_name or "").strip().lower() == "all" else [_find_list(list_name)]
        out = []
        for todo in todos:
            items = _items(todo["entity_id"])
            body = "\n".join(f"- {x['summary']}" for x in items) if items else "(empty)"
            out.append(f"{smarthome._name(todo)}:\n{body}")
        return "\n\n".join(out)

    @tool("Tick items off the shopping list (or another to-do list) when the user has bought or done them, "
          "e.g. 'I got the milk'. Set remove=true only if the user wants them deleted rather than ticked off.",
          {"items": {"type": "array", "items": {"type": "string"}, "description": "The things to tick off."},
           "list_name": {"type": "string", "description": "Optional list name. Default: the shopping list."},
           "remove": {"type": "boolean", "description": "Delete instead of ticking off. Default false."}},
          optional=("list_name", "remove"))
    def check_off(items, list_name=None, remove=False):
        todo = _find_list(list_name)
        open_items = _items(todo["entity_id"])
        done, missing, unclear = [], [], []
        for name in (i.strip() for i in items if i and i.strip()):
            found = _match(open_items, name)
            if not found:
                missing.append(name)
                continue
            if len(found) > 1:
                unclear.append(f"{name} ({' or '.join(x['summary'] for x in found)})")
                continue
            item = found[0]
            if remove:
                smarthome.home.call("todo", "remove_item", {"entity_id": todo["entity_id"], "item": item["uid"]})
            else:
                smarthome.home.call("todo", "update_item",
                                    {"entity_id": todo["entity_id"], "item": item["uid"], "status": "completed"})
            open_items.remove(item)
            done.append(item["summary"])
        parts = []
        if done:
            parts.append(f"{'Removed from' if remove else 'Ticked off'} {smarthome._name(todo)}: {', '.join(done)}.")
        if missing:
            parts.append(f"Not on the list: {', '.join(missing)}.")
        if unclear:
            parts.append(f"Which one? {'; '.join(unclear)}.")
        return " ".join(parts)
