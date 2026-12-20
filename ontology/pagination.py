DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def paginate(items, limit=DEFAULT_PAGE_SIZE, offset=0):

    if not 1 <= limit <= MAX_PAGE_SIZE:

        raise ValueError(
            "Invalid pagination limit."
        )

    if offset < 0:

        raise ValueError(
            "Invalid pagination offset."
        )

    total = len(items)

    page = items[offset:offset + limit]

    return page, {
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(page) < total
    }
