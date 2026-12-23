"""P1-A5 and P1-A6: no duplicate events; buy, sell, move and combine differ."""

from pipeline_helpers import apply_all, filtered
from synthetic import message

from core.state.models import initial_state
from core.state.reducer import reduce


def kinds(events):
    return [event.kind for event in events]


def test_p1_a5_same_message_ten_times_makes_no_duplicate_events():
    payload = filtered(message(gold=600, slots={"slot0": "tango"}))
    state = initial_state()
    events = []
    for i in range(10):
        state, produced = reduce(state, payload, float(i))
        events.extend(produced)
    interesting = [k for k in kinds(events) if k not in {"match_started", "lifecycle"}]
    assert interesting == []
    assert state.snapshots_applied == 1
    assert state.snapshots_skipped == 9


def test_p1_a6_move_combine_sell_and_buy_are_four_events():
    start = message(gold=1000, slots={"slot0": "boots", "slot1": "gloves"})
    moved = message(gold=1000, slots={"slot1": "boots", "slot0": "gloves"})
    combined = message(gold=1000, slots={"slot0": "power_treads"})
    sold = message(gold=1400, slots={})
    bought = message(gold=900, slots={"slot0": "broadsword"})
    for payload in (start, moved, combined, sold, bought):
        payload["player"]["last_hits"] = 40
    _, events = apply_all([start, moved, combined, sold, bought])
    found = kinds(events)
    assert "item_moved" in found
    assert "item_combined" in found
    assert "item_sold" in found
    assert "item_bought" in found
    assert found.index("item_moved") < found.index("item_combined")
    assert found.index("item_combined") < found.index("item_sold")
    assert found.index("item_sold") < found.index("item_bought")


def test_courier_delivery_is_not_a_sale():
    start = message(gold=600, slots={"slot0": "tango"})
    paid = message(gold=100, slots={"slot0": "tango"})
    delivered = message(gold=110, slots={"slot0": "tango", "slot1": "boots"})
    _, events = apply_all([start, paid, delivered])
    found = kinds(events)
    assert "item_pending_delivery" in found
    assert "item_delivered" in found
    assert "item_sold" not in found
    assert "item_bought" not in found
