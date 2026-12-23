"""Describes what changed for the player's own hero. Display only.

It reads filtered snapshots, so it can only show what policy.yaml allows. It
draws no conclusion for the player and nothing else depends on it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from capture_kit.snapshot import format_clock, get, held_items, short

LEVEL, ABILITY, HEALTH = "level", "ability", "health"
DEATH, RESPAWN, BUYBACK = "death", "respawn", "buyback"
ITEMS, OTHER = "items", "other"

# Hits closer together than this become one line.
QUIET_SECONDS = 3.0
# A long fight is shown in parts, so that the live window does not stay silent.
LONGEST_LOSS = 5.0
# A respawn timer may be this far off when the hero returns normally.
TIMER_SLACK = 1.5
# Income between two messages hides a little of the price that was paid.
PRICE_SEEN = 0.9


@dataclass(frozen=True)
class Change:
    t: float
    clock: int | None
    kind: str
    text: str

    def line(self) -> str:
        return f"{format_clock(self.clock):>7}  {self.text}"


@dataclass
class _HealthLoss:
    since: float
    t: float
    clock: int | None
    lost: int = 0
    left: int = 0
    of: int | None = None


class HeroChanges:
    """Feed it snapshots in order. A missing value is never read as a change."""

    def __init__(self) -> None:
        self._known: dict[str, Any] = {}
        self._abilities: dict[str, int] = {}
        self._items: dict[str, str] | None = None
        self._loss: _HealthLoss | None = None
        self._died = False
        self._bought_back_at: float | None = None
        self._last_t = 0.0

    def update(self, snapshot: dict[str, Any]) -> list[Change]:
        hero = get(snapshot, "hero") or {}
        if snapshot.get("spectating") or not (hero.get("name") or hero.get("level")):
            return []
        t, clock = snapshot["t"], get(snapshot, "map", "clock_time")
        found: list[Change] = []

        def say(kind: str, text: str) -> None:
            found.append(Change(t, clock, kind, text))

        loss = self._loss
        if loss and (t - loss.t > QUIET_SECONDS or t - loss.since >= LONGEST_LOSS):
            found += self.finish()
        name = hero.get("name")
        if name and name != self._known.get("name"):
            again = "name" in self._known
            found += self.finish()
            self.__init__()
            self._known["name"] = name
            level = f", level {hero['level']}" if hero.get("level") is not None else ""
            say(OTHER, f"{'now ' if again else ''}playing {short(name, 'npc_dota_hero_')}{level}")

        gold_before = self._known.get("gold")
        gold = get(snapshot, "player", "gold")
        self._changed("gold", gold)
        gold_text = f"gold {_shown(gold_before)} -> {_shown(gold)}"

        if (old := self._changed("level", hero.get("level"))) is not None:
            say(LEVEL, f"hero level {old} -> {hero['level']}")
        self._note_abilities(snapshot, say)
        self._note_score(snapshot, say)
        self._note_health(hero, t, clock)
        self._note_life(hero, t, gold_before, gold, gold_text, found, say)
        self._note_items(snapshot, gold_text, say)
        self._last_t = t
        return found

    def finish(self) -> list[Change]:
        """Report health loss that is still being added up."""
        loss, self._loss = self._loss, None
        if loss is None:
            return []
        of = f" of {loss.of}" if loss.of is not None else ""
        text = f"lost {loss.lost} health, {loss.left}{of} left"
        return [Change(loss.t, loss.clock, HEALTH, text)]

    def _changed(self, key: str, new: Any) -> Any:
        """Remember a value. Return the old one if it was known and different."""
        if new is None:
            return None
        old = self._known.get(key)
        self._known[key] = new
        return old if old != new else None

    def _note_abilities(self, snapshot: dict[str, Any], say: Any) -> None:
        abilities = get(snapshot, "abilities") or {}
        levels: dict[str, int] = {}
        for ability in abilities.values():
            name, level = ability.get("name"), ability.get("level")
            if name is not None and level is not None:
                levels[name] = max(level, levels.get(name, 0))
        first = not self._abilities
        for name, level in levels.items():
            old = self._abilities.get(name)
            if old is not None and level != old:
                say(ABILITY, f"ability {name}: level {old} -> {level}")
            elif old is None and level and not first:
                say(ABILITY, f"ability {name}: appeared at level {level}")
        # Kept by name, because heroes such as Rubick swap abilities in and out.
        self._abilities |= levels

        for key, value in (get(snapshot, "hero") or {}).items():
            if key.startswith("talent_") and self._changed(key, value) is False:
                say(ABILITY, f"talent {key.removeprefix('talent_')} taken")
        attributes = get(snapshot, "hero", "attributes_level")
        if attributes is None:
            attributes = get(snapshot, "abilities", "attributes", "level")
        if (old := self._changed("attributes", attributes)) is not None:
            say(ABILITY, f"attribute bonus: level {old} -> {attributes}")

    def _note_score(self, snapshot: dict[str, Any], say: Any) -> None:
        keys = ("kills", "deaths", "assists")
        score = [get(snapshot, "player", key) for key in keys]
        if None in score:
            return
        text = "/".join(map(str, score))
        if (old := self._changed("score", text)) is not None:
            say(OTHER, f"K/D/A {old} -> {text}")

    def _note_health(self, hero: dict[str, Any], t: float, clock: int | None) -> None:
        health, most = hero.get("health"), hero.get("max_health")
        most_before = self._known.get("max_health")
        old = self._changed("health", health)
        self._changed("max_health", most)
        # Dropping an item can lower both numbers without any damage.
        if old is None or health >= old or (most or 0) < (most_before or 0):
            return
        self._loss = self._loss or _HealthLoss(t, t, clock)
        self._loss.t, self._loss.clock = t, clock
        self._loss.lost += old - health
        self._loss.left, self._loss.of = health, most

    def _note_life(
        self,
        hero: dict[str, Any],
        t: float,
        gold_before: int | None,
        gold: int | None,
        gold_text: str,
        found: list[Change],
        say: Any,
    ) -> None:
        alive = hero.get("alive")
        if alive is None and hero.get("health") is not None:
            alive = hero["health"] > 0
        timer = (self._known.get("respawn_seconds") or 0) - (t - self._last_t)
        cost = self._known.get("buyback_cost")
        for key in ("respawn_seconds", "buyback_cost"):
            self._changed(key, hero.get(key))
        was_alive = self._changed("alive", alive)
        cooldown = hero.get("buyback_cooldown")
        old_cooldown = self._changed("buyback_cooldown", cooldown)

        if was_alive is True:
            found += self.finish()
            wait = hero.get("respawn_seconds")
            say(DEATH, "died" + (f", respawn in {wait} s" if wait else ""))
            self._died, self._bought_back_at = True, None

        recently = self._bought_back_at is not None and t - self._bought_back_at <= QUIET_SECONDS
        if old_cooldown is not None and cooldown > old_cooldown + 1 and not recently:
            say(BUYBACK, f"bought back, {gold_text}, next buyback in {cooldown} s")
            self._bought_back_at = t

        if was_alive is False and self._died:
            self._died = False
            early = timer > TIMER_SLACK
            paid = (
                None not in (gold_before, gold, cost)
                and gold_before - gold >= cost * PRICE_SEEN > 0
            )
            if self._bought_back_at is not None:
                say(RESPAWN, "alive again after the buyback")
            elif early and paid:
                say(BUYBACK, f"bought back (judged by the price of {cost}), {gold_text}")
                say(RESPAWN, "alive again after the buyback")
                self._bought_back_at = t
            elif early:
                say(
                    RESPAWN,
                    f"alive again {timer:.0f} s early, {gold_text}: a free buyback or a demo reset",
                )
            else:
                say(RESPAWN, "respawned")

    def _note_items(self, snapshot: dict[str, Any], gold_text: str, say: Any) -> None:
        if get(snapshot, "items") is None:
            return
        # Charges are left out: they change so often that they bury the rest.
        old, new = self._items, held_items(snapshot, charges=False)
        self._items = new
        if old is None or old == new:
            return
        slots = [
            f"{slot}: {old.get(slot, 'empty')} -> {new.get(slot, 'empty')}"
            for slot in sorted(old.keys() | new.keys())
            if old.get(slot) != new.get(slot)
        ]
        say(ITEMS, f"{gold_text}  {'; '.join(slots)}")


def _shown(value: object) -> str:
    return "unknown" if value is None else str(value)


def hero_changes(snapshots: Iterable[dict[str, Any]]) -> list[Change]:
    tracker = HeroChanges()
    found = [change for snapshot in snapshots for change in tracker.update(snapshot)]
    return sorted(found + tracker.finish(), key=lambda change: change.t)


# What each kind of change is read from.
SOURCES = (
    ("Level-up", ("hero.level",)),
    ("Ability levelled", ("abilities.ability#.name", "abilities.ability#.level")),
    ("Health lost", ("hero.health", "hero.max_health")),
    ("Death", ("hero.alive",)),
    ("Respawn timer", ("hero.respawn_seconds",)),
    ("Buyback", ("hero.buyback_cooldown", "hero.buyback_cost", "player.gold")),
    ("Items", ("items.slot#.name",)),
)


def source_status(sent: dict[str, list[str]], refused: list[str]) -> list[tuple[str, str, str]]:
    """(change, path, what happened to that field) for one recording."""
    rows = []
    for what, paths in SOURCES:
        for path in paths:
            kinds = sent.get(path)
            if not kinds:
                status = "NOT SENT by Dota in this recording"
            elif kinds == ["null"]:
                status = "sent, but always empty"
            elif path in refused:
                status = f"SENT, but at least one value was refused (types: {', '.join(kinds)})"
            else:
                status = "sent and saved"
            rows.append((what, path, status))
    return rows
