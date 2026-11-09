# GameChange Radar

A Clojure application that analyzes GDScript function calls, uses BFS to find
potentially affected functions, and estimates the risk of a code change.

## Setup

Requires Java, Leiningen, and Python 3.9+.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On Windows, use `.venv\Scripts\python.exe` instead of `.venv/bin/python`.

## Usage

Run the included example:

```bash
lein run
```

Analyze your own project:

```bash
lein run /path/to/godot-project scripts/enemy.gd::move_enemy 70 50
```

Arguments are the project directory, function identifier, criticality score,
and change-size score. Both scores must be between 0 and 100. Script paths in
function identifiers are relative to the analyzed directory. Run commands
from this repository's root directory.

The [gdtoolkit](https://github.com/Scony/godot-gdscript-toolkit) parser extracts
direct calls to named functions in the same class. The application reverses
these edges and uses BFS to find direct and indirect callers. Each affected
function is counted once; the changed function is excluded.

Cross-object, inherited, and dynamic calls are reported as unresolved.
Lambda bodies and calls in class initializers or property bodies are excluded
and reported. Signal connections and property-access dependencies are not
inferred. This is a partial static analysis, not a complete runtime graph.

The dependency score is the percentage of other analyzed functions affected
by the change. It is zero when the graph has only one function.
Risk is calculated as `0.4 * dependency-score + 0.4 * criticality + 0.2 * change-size`.
Scores below 30 are Low, below 60 are Medium, and the rest are High.
The score is a heuristic, not a validated probability of a defect.

## Tests

Install the Python requirements, then run:

```bash
lein test
.venv/bin/python -m unittest discover -s test -p '*_test.py'
```

## License

Eclipse Public License 2.0.
