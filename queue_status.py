import json

from ingestion import ActivityBuffer


if __name__ == "__main__":

    buffer = ActivityBuffer()

    statistics = buffer.get_queue_statistics()

    print(
        json.dumps(
            statistics,
            indent=4
        )
    )
