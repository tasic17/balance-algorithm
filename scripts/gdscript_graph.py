import json
import os
import sys
from pathlib import Path

from gdtoolkit.parser import parser
from lark import Tree
from lark.exceptions import UnexpectedInput


parser._cache_dirpath = str(Path(__file__).resolve().parents[1] / ".cache" / "gdtoolkit")


def children(node):
    return [child for child in node.children if isinstance(child, Tree)]


def walk(node):
    yield node
    if node.data == "lambda":
        return
    for child in children(node):
        yield from walk(child)


def scopes(node, prefix=()):
    functions = []
    for child in children(node):
        if child.data == "func_def":
            functions.append(child)
        elif child.data == "static_func_def":
            functions.extend(part for part in children(child) if part.data == "func_def")
    yield prefix, functions, node
    for child in children(node):
        if child.data == "class_def":
            yield from scopes(child, prefix + (str(child.children[0]),))


def shadowed_names(function):
    names = set()
    for node in walk(function):
        if node.data in {
            "func_arg_regular", "func_arg_typed", "func_arg_inf",
            "func_var_empty", "func_var_assigned", "func_var_typed",
            "func_var_typed_assgnd", "func_var_inf", "const_assigned",
            "const_typed_assigned", "const_inf", "for_stmt", "for_stmt_typed",
            "var_capture_pattern",
        }:
            names.add(str(node.children[0]))
    return names


def analyze_source(source, filename):
    try:
        tree = parser.parse(source, gather_metadata=True)
    except UnexpectedInput as error:
        raise ValueError(
            f"{filename}:{error.line}:{error.column}: GDScript parse error\n"
            f"{error.get_context(source).strip()}"
        ) from error
    graph = {}
    unresolved = []
    for prefix, functions, class_node in scopes(tree):
        methods = {}
        for function in functions:
            name = str(function.children[0].children[0])
            if name in methods:
                raise ValueError(f"{filename}: Duplicate function: {name}")
            methods[name] = f"{filename}::" + "::".join(prefix + (name,))
        graph.update({identifier: set() for identifier in methods.values()})
        for statement in children(class_node):
            if statement.data not in {"func_def", "static_func_def", "class_def"}:
                if any(part.data in {"standalone_call", "getattr_call", "lambda"}
                       for part in walk(statement)):
                    unresolved.append({
                        "caller": f"{filename}::" + "::".join(prefix + ("<class-scope>",)),
                        "target": "<class-scope>", "line": statement.meta.line,
                        "reason": "Calls outside named function bodies are not analyzed.",
                    })
        for function in functions:
            name = str(function.children[0].children[0])
            caller = methods[name]
            shadowed = shadowed_names(function)
            for node in walk(function):
                target = None
                label = None
                reason = "Call target is not resolved to a method in the same class."
                if node.data == "standalone_call":
                    label = str(node.children[0])
                    if label in methods and label not in shadowed:
                        target = methods[label]
                    elif label in shadowed:
                        reason = "The call name is shadowed by a parameter or local binding."
                elif node.data == "getattr_call":
                    attribute = node.children[0]
                    parts = attribute.children
                    label = "".join(str(part) if not isinstance(part, Tree) else "<expression>"
                                    for part in parts)
                    if len(parts) == 3 and str(parts[0]) == "self":
                        target = methods.get(str(parts[2]))
                elif node.data == "lambda":
                    label = "<lambda>"
                    reason = "Anonymous function bodies are not analyzed."
                if target:
                    graph[caller].add(target)
                elif label is not None:
                    unresolved.append({"caller": caller, "target": label,
                                       "line": node.meta.line, "reason": reason})
    return graph, unresolved


def analyze_project(project_path):
    root = Path(project_path).resolve()
    if not root.is_dir():
        raise ValueError(f"Godot project directory does not exist: {project_path}")
    files = []
    for directory, folders, filenames in os.walk(root, followlinks=False):
        folders[:] = sorted(name for name in folders
                            if name not in {".godot", ".git", ".venv", ".cache"}
                            and not (Path(directory) / name).is_symlink())
        files.extend(Path(directory) / name for name in sorted(filenames)
                     if name.endswith(".gd") and not (Path(directory) / name).is_symlink())
    if not files:
        raise ValueError(f"No GDScript files found in: {project_path}")
    graph = {}
    unresolved = []
    for path in files:
        filename = path.relative_to(root).as_posix()
        file_graph, file_unresolved = analyze_source(path.read_text(encoding="utf-8-sig"), filename)
        graph.update(file_graph)
        unresolved.extend(file_unresolved)
    return {"graph": graph, "unresolved": unresolved, "files": len(files)}


def edn_string(value):
    return json.dumps(value, ensure_ascii=False)


def result_edn(result):
    graph = "{" + " ".join(
        edn_string(name) + " #{" + " ".join(edn_string(callee) for callee in sorted(callees)) + "}"
        for name, callees in sorted(result["graph"].items())
    ) + "}"
    unresolved = "[" + " ".join(
        "{" + " ".join(":" + key + " " + (str(value) if isinstance(value, int)
                                            else edn_string(value))
                       for key, value in item.items()) + "}"
        for item in result["unresolved"]
    ) + "]"
    return f'{{:graph {graph} :unresolved {unresolved} :files {result["files"]}}}'


def main():
    if len(sys.argv) != 2:
        print("Usage: gdscript_graph.py GODOT_PROJECT_DIRECTORY", file=sys.stderr)
        return 1
    try:
        print(result_edn(analyze_project(sys.argv[1])))
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
