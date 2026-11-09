import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from gdscript_graph import analyze_project, analyze_source


class GDScriptGraphTest(unittest.TestCase):
    def test_nested_calls_and_self_calls(self):
        source = '''extends Node
func run():
    if is_alive():
        self.move_enemy(check_collision())
func is_alive():
    return true
func move_enemy(value):
    pass
func check_collision():
    return true
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::run"], {
            "enemy.gd::is_alive", "enemy.gd::move_enemy", "enemy.gd::check_collision"
        })
        self.assertEqual(unresolved, [])

    def test_comments_and_strings_are_not_calls(self):
        source = '''func run():
    # check_collision()
    var text = "check_collision()"
    var more = """self.check_collision()"""
func check_collision():
    pass
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::run"], set())
        self.assertEqual(unresolved, [])

    def test_external_calls_are_reported_but_nested_arguments_are_resolved(self):
        source = '''func run(player):
    player.hit(damage())
    print("hit()")
func hit(value):
    pass
func damage():
    return 10
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::run"], {"enemy.gd::damage"})
        self.assertEqual([item["target"] for item in unresolved], ["player.hit", "print"])
        self.assertEqual([item["line"] for item in unresolved], [2, 3])

    def test_parameters_and_local_bindings_do_not_become_method_edges(self):
        source = '''func run(hit):
    hit()
    self.hit()
func other():
    var hit = Callable()
    hit()
func hit():
    pass
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::run"], {"enemy.gd::hit"})
        self.assertEqual(graph["enemy.gd::other"], set())
        self.assertEqual(sum("shadowed" in item["reason"] for item in unresolved), 2)

    def test_lambdas_are_reported_without_attributing_their_bodies_to_parent(self):
        source = '''func run():
    var callback = func(): hit()
func hit():
    pass
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::run"], set())
        self.assertEqual(unresolved[0]["target"], "<lambda>")

    def test_inner_classes_and_static_functions_have_separate_scopes(self):
        source = '''func hit():
    pass
class Inner:
    static func run():
        hit()
    static func hit():
        pass
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(graph["enemy.gd::Inner::run"], {"enemy.gd::Inner::hit"})
        self.assertEqual(graph["enemy.gd::hit"], set())
        self.assertEqual(unresolved, [])

    def test_class_initializers_and_property_bodies_are_reported(self):
        source = '''var value = setup()
var health:
    get:
        return read_health()
func setup():
    return 0
func read_health():
    return 100
'''
        graph, unresolved = analyze_source(source, "enemy.gd")
        self.assertEqual(set(graph), {"enemy.gd::setup", "enemy.gd::read_health"})
        self.assertEqual(len(unresolved), 2)
        self.assertTrue(all(item["target"] == "<class-scope>" for item in unresolved))

    def test_syntax_errors_include_filename_and_position(self):
        with self.assertRaisesRegex(ValueError, r"broken.gd:1:"):
            analyze_source("func broken(:\n    pass\n", "broken.gd")

    def test_duplicate_functions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate function"):
            analyze_source("func hit(): pass\nfunc hit(): pass\n", "enemy.gd")

    def test_multiple_files_are_distinct_and_generated_directory_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.gd").write_text("func hit(): pass\n", encoding="utf-8")
            (root / "b.gd").write_text("func hit(): pass\n", encoding="utf-8")
            (root / ".godot").mkdir()
            (root / ".godot" / "invalid.gd").write_text("invalid", encoding="utf-8")
            result = analyze_project(root)
            self.assertEqual(result["files"], 2)
            self.assertEqual(set(result["graph"]), {"a.gd::hit", "b.gd::hit"})

    def test_empty_and_missing_directories_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "No GDScript files"):
                analyze_project(directory)
            with self.assertRaisesRegex(ValueError, "does not exist"):
                analyze_project(Path(directory) / "missing")


if __name__ == "__main__":
    unittest.main()
