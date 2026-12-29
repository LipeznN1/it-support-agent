"""Registry of the tools the model can call.

To create a tool, write a function in a file of this folder and decorate it:

    @tool("Returns the phone extension of a department.", department="Department name")
    def department_extension(department: str) -> str:
        return "Extension 2010"

Then import the file in load_all(). The model uses the description to decide
when to call the tool.
"""
import inspect
import json

REGISTRY = {}

_TYPES = {int: "integer", float: "number", bool: "boolean"}


def tool(description: str, **parameters: str):
    """Registers the function. `parameters` = parameter_name="what it means".
    Parameters without a default value are required."""

    def decorate(func):
        props, required = {}, []
        for name, p in inspect.signature(func).parameters.items():
            props[name] = {
                "type": _TYPES.get(p.annotation, "string"),
                "description": parameters.get(name, ""),
            }
            if p.default is inspect.Parameter.empty:
                required.append(name)
        REGISTRY[func.__name__] = {
            "func": func,
            "schema": {
                "type": "function",
                "function": {
                    "name": func.__name__,
                    "description": description,
                    "parameters": {"type": "object", "properties": props, "required": required},
                },
            },
        }
        return func

    return decorate


def schemas() -> list:
    return [t["schema"] for t in REGISTRY.values()]


def run(name: str, arguments) -> str:
    """Runs the requested tool. Errors are returned as text, so the model can
    explain the problem to the user."""
    item = REGISTRY.get(name)
    if not item:
        return f"Tool '{name}' does not exist."
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            arguments = {}
    func = item["func"]
    params = inspect.signature(func).parameters
    args = {}
    for k, v in (arguments or {}).items():
        if k not in params:
            continue  # parameters invented by the model are ignored
        kind = params[k].annotation
        try:
            args[k] = kind(v) if kind in (int, float, str) else v
        except (TypeError, ValueError):
            args[k] = v
    try:
        return str(func(**args))
    except TypeError as e:
        return f"Invalid parameters for {name}: {e}"
    except Exception as e:  # noqa: BLE001
        return f"Error running {name}: {type(e).__name__}: {e}"


def load_all():
    """Importing the modules registers their tools."""
    from . import knowledge, network, ocs, spreadsheets  # noqa: F401
