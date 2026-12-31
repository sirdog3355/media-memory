import pytest

from media_memory.errors import MediaMemoryError
from media_memory.position import MediaType, Status, advance, describe, move_to

TV, ANIME, MOVIE = MediaType.TV, MediaType.ANIME, MediaType.MOVIE
MANGA, COMIC, BOOK = MediaType.MANGA, MediaType.COMIC, MediaType.BOOK


@pytest.mark.parametrize(
    ("media_type", "current", "count", "group", "expected"),
    [
        (TV, {}, 1, None, {"season": "1", "episode": "1"}),
        (TV, {"season": "2", "episode": "4"}, 1, None, {"season": "2", "episode": "5"}),
        (TV, {"season": "2", "episode": "9"}, 1, "season", {"season": "3", "episode": "1"}),
        (TV, {"season": "3"}, 1, None, {"season": "3", "episode": "1"}),
        (ANIME, {}, 1, None, {"episode": "1"}),
        (ANIME, {"episode": "24"}, 1, "season", {"season": "2", "episode": "1"}),
        (MANGA, {"chapter": "10.5"}, 1, None, {"chapter": "11"}),
        (MANGA, {"volume": "3", "chapter": "20"}, 3, None, {"volume": "3", "chapter": "23"}),
        (MANGA, {"volume": "3"}, 1, None, {"volume": "4"}),
        (COMIC, {"issue": "54"}, 1, None, {"issue": "55"}),
        (BOOK, {"chapter": "14", "page": "212"}, 1, None, {"chapter": "15"}),
    ],
)
def test_advance(media_type, current, count, group, expected):
    assert advance(media_type, current, count, group) == expected


@pytest.mark.parametrize(
    ("media_type", "current", "group"),
    [(MOVIE, {}, None), (BOOK, {"page": "10"}, None), (BOOK, {}, "season")],
)
def test_advance_refuses(media_type, current, group):
    with pytest.raises(MediaMemoryError):
        advance(media_type, current, 1, group)


@pytest.mark.parametrize(
    ("media_type", "current", "changes", "expected"),
    [
        (TV, {}, {"episode": "5"}, {"season": "1", "episode": "5"}),
        (TV, {"season": "1", "episode": "9"}, {"season": "2"}, {"season": "2"}),
        (TV, {"season": "1", "episode": "9"}, {"season": "1"}, {"season": "1", "episode": "9"}),
        (BOOK, {"chapter": "1", "page": "9"}, {"page": "12"}, {"chapter": "1", "page": "12"}),
        (BOOK, {"chapter": "1", "page": "9"}, {"chapter": "2"}, {"chapter": "2"}),
        (BOOK, {}, {"page": "40", "chapter": "3"}, {"chapter": "3", "page": "40"}),
        (MANGA, {}, {"chapter": "010.50"}, {"chapter": "10.5"}),
        (MOVIE, {}, {"time": "1:12:30"}, {"time": "4350"}),
        (MOVIE, {}, {"time": "1:12"}, {"time": "4320"}),
    ],
)
def test_move_to(media_type, current, changes, expected):
    assert move_to(media_type, current, changes) == expected


@pytest.mark.parametrize(
    ("media_type", "changes"),
    [
        (TV, {"page": "4"}),
        (TV, {"episode": "-1"}),
        (TV, {"episode": "five"}),
        (MOVIE, {"time": "1:75"}),
        (MOVIE, {"time": "90"}),
    ],
)
def test_move_to_refuses(media_type, changes):
    with pytest.raises(MediaMemoryError):
        move_to(media_type, {}, changes)


@pytest.mark.parametrize(
    ("media_type", "position", "status", "expected"),
    [
        (TV, {"season": "2", "episode": "5"}, Status.ACTIVE, "Season 2, Episode 5"),
        (BOOK, {"page": "212", "chapter": "14"}, Status.ACTIVE, "Chapter 14, Page 212"),
        (MOVIE, {"time": "4350"}, Status.ACTIVE, "Stopped at 1:12:30"),
        (MOVIE, {}, Status.DONE, "Watched"),
        (MOVIE, {}, Status.PLANNED, "Not started"),
        (BOOK, {}, Status.DONE, "Finished"),
    ],
)
def test_describe(media_type, position, status, expected):
    assert describe(media_type, position, status) == expected
