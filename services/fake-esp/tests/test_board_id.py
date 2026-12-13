import pytest

from fake_esp.board_id import (
    BOARD_ID_RE,
    BoardIdError,
    derive_board_id,
    resolve_board_id,
    seed_from_board_id,
)


def test_two_different_hostnames_give_two_different_ids():
    assert derive_board_id("host-a") != derive_board_id("host-b")


def test_same_hostname_gives_same_id():
    assert derive_board_id("3f2a9c1d7e44") == derive_board_id("3f2a9c1d7e44")


def test_derived_ids_have_contract_format_and_rarely_collide():
    ids = {derive_board_id(f"container-{i}") for i in range(50)}
    assert all(BOARD_ID_RE.match(board_id) for board_id in ids)
    assert len(ids) == 50


def test_configured_id_wins():
    assert resolve_board_id("esp-3fa2", "some-host") == ("esp-3fa2", "BOARD_ID")


def test_without_configured_id_the_hostname_is_used():
    board_id, source = resolve_board_id("", "some-host")
    assert board_id == derive_board_id("some-host")
    assert "some-host" in source


@pytest.mark.parametrize(
    "bad", ["esp-3FA2", "esp-3fa", "esp-3fa21", "3fa2", "esp_3fa2", "esp-zzzz"]
)
def test_invalid_configured_id_is_rejected_with_clear_error(bad):
    with pytest.raises(BoardIdError, match="esp-3fa2"):
        resolve_board_id(bad, "some-host")


def test_seed_from_board_id_is_stable_and_differs_per_board():
    assert seed_from_board_id("esp-3fa2") == seed_from_board_id("esp-3fa2")
    assert seed_from_board_id("esp-3fa2") != seed_from_board_id("esp-9c41")
