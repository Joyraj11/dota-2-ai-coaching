"""P2-A1 to P2-A4: pack validation, removed items, two patches, unknown IDs."""

import json
from pathlib import Path

from core.knowledge.pack import load_pack, load_packs
from core.knowledge.validate import validate_pack

ROOT = Path(__file__).resolve().parents[4]


def test_p2_a1_full_current_pack_validates(pack):
    validate_pack(pack)
    assert pack.patch == "7.42a"
    assert len(pack.heroes) >= 128
    ids = [hero["id"] for hero in pack.heroes.values()]
    assert len(ids) == len(set(ids))
    item_ids = [item["id"] for item in pack.items.values()]
    assert len(item_ids) == len(set(item_ids))
    mkb = pack.item("item_monkey_king_bar")
    assert mkb["components"] == ["demon_edge", "blitz_knuckles", "quarterstaff"]
    butterfly = pack.item("item_butterfly")
    assert "javelin" not in butterfly["components"]
    assert "quarterstaff" in butterfly["components"]


def test_p2_a2_items_removed_in_742_are_absent(pack):
    for name in (
        "item_javelin",
        "javelin",
        "item_angels_demise",
        "angels_demise",
        "item_khanda",
        "item_helm_of_the_overlord",
        "helm_of_the_overlord",
    ):
        found = pack.item(name)
        assert getattr(found, "unknown", False) or found.get("unknown")
        assert pack.display_item(name) == "unknown"


def test_p2_a3_two_patch_versions_keep_their_own_values():
    packs = load_packs("7.41", "7.42a")
    old = packs["7.41"]
    new = packs["7.42a"]
    assert old.display_item("item_javelin") == "Javelin"
    assert new.display_item("item_javelin") == "unknown"
    assert "javelin" in old.item("item_monkey_king_bar")["components"]
    assert "javelin" not in new.item("item_monkey_king_bar")["components"]
    assert old.timings["tormentor_first"] == 20 * 60
    assert new.timings["tormentor_first"] == 15 * 60
    assert old.timings["glyph_charges"] == 1
    assert new.timings["glyph_charges"] == 2


def test_p2_a4_unknown_hero_and_item_do_not_crash(pack):
    hero = pack.hero("npc_dota_hero_not_a_hero")
    item = pack.item("item_not_a_real_item")
    ability = pack.ability("not_a_real_ability")
    assert hero.unknown is True
    assert item.unknown is True
    assert ability.unknown is True
    assert pack.display_hero(9999) == "unknown"
    assert pack.display_item(9999) == "unknown"
    assert pack.hero(None).unknown is True


def test_f_pack_is_the_tiny_fixture(tiny_pack):
    assert len(tiny_pack.heroes) == 12
    assert len(tiny_pack.items) == 30
    validate_pack(tiny_pack)


def test_patch_pack_contract():
    example = json.loads((ROOT / "tests" / "contracts" / "patch_pack.v1.json").read_text("utf-8"))
    pack = load_pack("7.42a")
    assert pack.schema == example["schema"]
    assert pack.patch == example["patch"]
    assert len(pack.heroes) == example["heroes"]
    for name in example["removed"]:
        assert pack.display_item(name) == "unknown"
