import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HTTP_METHODS = {
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "options",
    "head"
}


def decorator_name(decorator):

    if isinstance(decorator, ast.Call):
        decorator = decorator.func

    return ast.unparse(decorator)


def inspect_file(path):

    source = path.read_text(encoding="utf-8")

    tree = ast.parse(source)

    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef)
        )
    ]

    return sorted(
        functions,
        key=lambda node: node.lineno
    )


def inspect_api(path):

    print(f"\n=== {path.relative_to(ROOT)} ===")

    for node in inspect_file(path):

        for decorator in node.decorator_list:

            if not isinstance(decorator, ast.Call):
                continue

            name = decorator_name(decorator)

            method = name.split(".")[-1]

            if method not in HTTP_METHODS:
                continue

            if not decorator.args:
                continue

            route = ast.unparse(
                decorator.args[0]
            )

            print(
                f"\n{method.upper()} {route}"
            )

            print(
                f"  Function: {node.name}"
            )

            print(
                f"  Line: {node.lineno}"
            )

            print(
                f"  Arguments: "
                f"{ast.unparse(node.args)}"
            )

            for keyword in decorator.keywords:

                if keyword.arg == "dependencies":

                    print(
                        "  Dependencies: "
                        f"{ast.unparse(keyword.value)}"
                    )


def inspect_bot(path):

    print("\n=== Discord Commands ===")

    for node in inspect_file(path):

        for decorator in node.decorator_list:

            if not isinstance(decorator, ast.Call):
                continue

            name = decorator_name(decorator)

            if not name.endswith(".command"):
                continue

            command_name = node.name

            for keyword in decorator.keywords:

                if keyword.arg == "name":

                    command_name = ast.unparse(
                        keyword.value
                    )

            print(
                f"\nCommand: {command_name}"
            )

            print(
                f"  Function: {node.name}"
            )

            print(
                f"  Line: {node.lineno}"
            )

            print(
                f"  Arguments: "
                f"{ast.unparse(node.args)}"
            )

            print("  Decorators:")

            for item in node.decorator_list:

                print(
                    f"    {ast.unparse(item)}"
                )


def main():

    api_files = [
        ROOT / "api.py",
        ROOT / "ontology" / "routes.py"
    ]

    for path in api_files:

        if path.exists():
            inspect_api(path)

    inspect_bot(
        ROOT / "bot.py"
    )


if __name__ == "__main__":

    main()
