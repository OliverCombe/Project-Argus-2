from config import ALLOWED_GUILDS

from ontology.repository import OntologyRepository


def print_tree(repository, obj, depth=0):

    if (
        obj.object_type.value == "server"
        and obj.platform.value == "discord"
        and int(obj.external_id) not in ALLOWED_GUILDS
    ):

        return

    indentation = "    " * depth

    print(
        f"{indentation}"
        f"[{obj.object_type.value.upper()}] "
        f"{obj.name}"
    )

    for child in repository.get_children(
        obj.object_id
    ):

        print_tree(
            repository,
            child,
            depth + 1
        )


def main():

    repository = OntologyRepository()

    platforms = repository.list_objects(
        object_type="platform"
    )

    print("\nARGUS ONTOLOGY")
    print("=" * 50)

    for platform in platforms:

        print_tree(
            repository,
            platform
        )


if __name__ == "__main__":

    main()
