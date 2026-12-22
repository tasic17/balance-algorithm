import json
import os
import re
import subprocess
import sys
from pathlib import Path

from gdtoolkit.parser import parser
from lark import Tree
from lark.exceptions import UnexpectedInput


parser._cache_dirpath = str(Path(__file__).resolve().parents[1] / ".cache" / "gdtoolkit")
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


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


def parse_source(source, filename):
    try:
        return parser.parse(source, gather_metadata=True)
    except UnexpectedInput as error:
        raise ValueError(
            f"{filename}:{error.line}:{error.column}: GDScript parse error\n"
            f"{error.get_context(source).strip()}"
        ) from error


def function_name(function):
    return str(function.children[0].children[0])


def function_id(filename, prefix, name):
    return "::".join((filename, *prefix, name))


def analyze_source(source, filename):
    return analyze_tree(parse_source(source, filename), filename)


def analyze_tree(tree, filename):
    graph = {}
    unresolved = []
    for prefix, functions, class_node in scopes(tree):
        methods = {}
        for function in functions:
            name = function_name(function)
            if name in methods:
                raise ValueError(f"{filename}: Duplicate function: {name}")
            methods[name] = function_id(filename, prefix, name)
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
            name = function_name(function)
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


def git_output(root, *args):
    completed = subprocess.run(
        ["git", "--literal-pathspecs", *args], cwd=root, capture_output=True
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"Git {args[0]} failed: {detail}")
    return completed.stdout


def function_bodies(tree, source, filename):
    bodies = {}
    for prefix, functions, _ in scopes(tree):
        for function in functions:
            statements = children(function)[1:]
            if not statements:
                continue
            first = statements[0].meta
            last = statements[-1].meta
            lines = source[first.start_pos:last.end_pos].rstrip().split("\n")
            if last.end_column == 1:
                while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("#")):
                    lines.pop()
            if lines:
                name = function_id(filename, prefix, function_name(function))
                bodies[name] = (first.line, first.line + len(lines) - 1, "\n".join(lines))
    return bodies


def changed_functions(root, filename, tree, source):
    patch = git_output(
        root, "diff", "--no-ext-diff", "--no-textconv", "--no-color",
        "--no-renames", "--text", "--unified=0", "--inter-hunk-context=0", "HEAD", "--", filename
    ).decode("utf-8", errors="replace")
    old_changes = []
    new_changes = []
    for line in patch.split("\n"):
        match = HUNK_HEADER.match(line)
        if match:
            old_start, old_count, new_start, new_count = match.groups()
            for start, count, changes in ((old_start, old_count, old_changes),
                                          (new_start, new_count, new_changes)):
                start = int(start)
                length = int(count) if count is not None else 1
                if length:
                    changes.append((start, start + length - 1))

    old_source = git_output(root, "show", f"HEAD:./{filename}").decode("utf-8-sig")
    old_source = old_source.replace("\r\n", "\n").replace("\r", "\n")
    old_tree = parse_source(old_source, f"HEAD:{filename}")
    old_bodies = function_bodies(old_tree, old_source, filename)
    new_bodies = function_bodies(tree, source, filename)
    changed = {}
    for name in old_bodies.keys() & new_bodies.keys():
        old_first, old_last, old_body = old_bodies[name]
        new_first, new_last, new_body = new_bodies[name]
        if old_body == new_body:
            continue
        added = count_changed_lines(new_first, new_last, new_changes)
        deleted = count_changed_lines(old_first, old_last, old_changes)
        if added or deleted:
            changed[name] = {
                "added": added,
                "deleted": deleted,
                "old-lines": old_last - old_first + 1,
                "new-lines": new_last - new_first + 1,
            }
    return changed


def count_changed_lines(first, last, changes):
    return sum(max(0, min(last, end) - max(first, start) + 1) for start, end in changes)


def analyze_project(project_path, from_diff=False):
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
    if not files and not from_diff:
        raise ValueError(f"No GDScript files found in: {project_path}")
    modified = set()
    if from_diff:
        modified = set(os.fsdecode(git_output(
            root, "diff", "--name-only", "-z", "--relative", "--no-renames",
            "--diff-filter=M", "HEAD", "--", "."
        )).split("\0"))

    graph = {}
    unresolved = []
    change_stats = {}
    for path in files:
        filename = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8-sig")
        tree = parse_source(source, filename)
        file_graph, file_unresolved = analyze_tree(tree, filename)
        graph.update(file_graph)
        unresolved.extend(file_unresolved)
        if filename in modified:
            change_stats.update(changed_functions(root, filename, tree, source))
    return {"graph": graph, "unresolved": unresolved, "files": len(files),
            "change-stats": change_stats}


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
    change_stats = "{" + " ".join(
        edn_string(name) + " {" + " ".join(f":{key} {value}" for key, value in stats.items()) + "}"
        for name, stats in sorted(result["change-stats"].items())
    ) + "}"
    return (f'{{:graph {graph} :unresolved {unresolved} :files {result["files"]} '
            f':change-stats {change_stats}}}')


def main():
    if len(sys.argv) != 2:
        print("Usage: gdscript_graph.py GODOT_PROJECT_DIRECTORY", file=sys.stderr)
        return 1
    try:
        print(result_edn(analyze_project(sys.argv[1], from_diff=True)))
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
