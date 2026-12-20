import pytest

from ontology.pagination import paginate


def test_default_pagination():

    items = list(range(100))

    page, metadata = paginate(items)

    assert page == list(range(50))

    assert metadata == {
        "limit": 50,
        "offset": 0,
        "has_more": True
    }


def test_second_page():

    page, metadata = paginate(
        list(range(100)),
        limit=50,
        offset=50
    )

    assert page == list(range(50, 100))
    assert metadata["has_more"] is False


def test_partial_final_page():

    page, metadata = paginate(
        list(range(55)),
        limit=50,
        offset=50
    )

    assert page == list(range(50, 55))
    assert metadata["has_more"] is False


def test_empty_collection():

    page, metadata = paginate([])

    assert page == []
    assert metadata["has_more"] is False


def test_offset_beyond_collection():

    page, metadata = paginate(
        [1, 2, 3],
        offset=100
    )

    assert page == []
    assert metadata["has_more"] is False


def test_maximum_page_size():

    page, metadata = paginate(
        list(range(300)),
        limit=200
    )

    assert len(page) == 200
    assert metadata["has_more"] is True


@pytest.mark.parametrize(
    "limit,offset",
    [
        (0, 0),
        (-1, 0),
        (201, 0),
        (50, -1)
    ]
)
def test_invalid_pagination(limit, offset):

    with pytest.raises(ValueError):

        paginate(
            [1, 2, 3],
            limit=limit,
            offset=offset
        )


def test_pagination_does_not_modify_collection():

    items = [1, 2, 3, 4]

    paginate(items, limit=2)

    assert items == [1, 2, 3, 4]


def test_pagination_preserves_order():

    items = [5, 3, 9, 1]

    page, _ = paginate(
        items,
        limit=2,
        offset=1
    )

    assert page == [3, 9]
