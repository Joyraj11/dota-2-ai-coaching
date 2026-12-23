import re

import pytest
from capture_kit import gsi_config
from capture_kit.gsi_config import (
    CONFIG_FOLDER,
    CONFIG_NAME,
    DOTA_FOLDER,
    SetupError,
    find_dota,
    load_settings,
    remove,
    set_up,
)


@pytest.fixture
def dota(tmp_path, home):
    folder = tmp_path / "Second Drive" / DOTA_FOLDER
    (folder / "game" / "dota" / "cfg").mkdir(parents=True)
    return folder


def quiet(_):
    pass


def yes(_):
    return "y"


def test_finds_dota_in_a_second_library(tmp_path, dota):
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    second = str(tmp_path / "Second Drive").replace("\\", "\\\\")
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n "0"\n {{\n  "path"  "{steam}"\n }}\n'
        f' "1"\n {{\n  "path"  "{second}"\n  "label"  ""\n }}\n}}\n',
        encoding="utf-8",
    )
    assert find_dota([steam]) == [dota]


def test_windows_paths_in_the_library_file(tmp_path):
    (tmp_path / "steamapps").mkdir()
    (tmp_path / "steamapps" / "libraryfolders.vdf").write_text(
        r'"libraryfolders" { "1" { "path" "D:\\Steam Library" "totalsize" "0" } }'
    )
    libraries = gsi_config.library_folders(tmp_path)
    assert [str(p) for p in libraries][1:] == [r"D:\Steam Library"]


def test_nothing_found_without_steam(tmp_path):
    assert find_dota([tmp_path / "nowhere"]) == []


@pytest.mark.parametrize("reply", ["", "n", "no", "yep"])
def test_writes_nothing_without_consent(dota, home, reply):
    assert not set_up(dota, ask=lambda _: reply, say=quiet)
    assert not (dota / CONFIG_FOLDER).exists()
    assert not home.exists()


def test_shows_the_file_before_asking_and_hides_the_token(dota):
    said = []

    def ask(_):
        assert any(CONFIG_NAME in line for line in said)
        assert any('"minimap"  "0"' in line for line in said)
        return "yes"

    assert set_up(dota, ask=ask, say=said.append)
    text = (dota / CONFIG_FOLDER / CONFIG_NAME).read_text()
    token = load_settings().token
    assert f'"token"  "{token}"' in text
    assert '"uri"        "http://127.0.0.1:47630/gsi"' in text
    assert len(token) >= 40
    assert token not in "\n".join(said)
    assert text.count("{") == text.count("}")


def test_token_survives_a_second_setup_and_differs_between_installs(dota):
    set_up(dota, ask=yes, say=quiet)
    first = load_settings().token
    set_up(dota, rate="0.1", ask=yes, say=quiet)
    assert load_settings().token == first
    text = (dota / CONFIG_FOLDER / CONFIG_NAME).read_text()
    assert re.search(r'"buffer"\s+"0.1"', text)
    assert re.search(r'"throttle"\s+"0.1"', text)
    remove(ask=yes, say=quiet)
    set_up(dota, ask=yes, say=quiet)
    assert load_settings().token != first


def test_minimap_needs_its_own_typed_confirmation(dota):
    assert not set_up(dota, minimap=True, ask=yes, say=quiet)
    replies = iter(["BOTS ONLY", "y"])
    assert set_up(dota, minimap=True, ask=lambda _: next(replies), say=quiet)
    config = dota / CONFIG_FOLDER / CONFIG_NAME
    assert '"minimap"  "1"' in config.read_text()
    set_up(dota, ask=yes, say=quiet)
    assert '"minimap"  "0"' in config.read_text()


def test_remove_asks_first_and_restores_the_folder(dota):
    set_up(dota, ask=yes, say=quiet)
    assert not remove(ask=lambda _: "n", say=quiet)
    assert (dota / CONFIG_FOLDER / CONFIG_NAME).exists()
    assert remove(ask=yes, say=quiet)
    assert not (dota / CONFIG_FOLDER).exists()
    assert load_settings() is None
    assert not remove(dota, ask=yes, say=quiet)


def test_remove_leaves_other_tools_alone(dota):
    other = dota / CONFIG_FOLDER / "gamestate_integration_other.cfg"
    other.parent.mkdir()
    other.write_text("other")
    set_up(dota, ask=yes, say=quiet)
    remove(ask=yes, say=quiet)
    assert [p.name for p in other.parent.iterdir()] == [other.name]


def test_a_foreign_file_with_our_name_is_not_touched(dota):
    target = dota / CONFIG_FOLDER / CONFIG_NAME
    target.parent.mkdir()
    target.write_text('"Someone else"')
    with pytest.raises(SetupError):
        set_up(dota, ask=yes, say=quiet)
    with pytest.raises(SetupError):
        remove(dota, ask=yes, say=quiet)
    assert target.read_text() == '"Someone else"'


def test_wrong_folder_is_refused(tmp_path, home):
    with pytest.raises(SetupError):
        set_up(tmp_path, ask=yes, say=quiet)


def test_damaged_settings_can_be_repaired(dota, home):
    home.mkdir()
    (home / "settings.json").write_text("{")
    with pytest.raises(SetupError):
        load_settings()
    assert set_up(dota, ask=yes, say=quiet)
    assert load_settings()
