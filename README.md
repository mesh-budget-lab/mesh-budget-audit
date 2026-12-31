# Mesh Budget Audit

A small, experimental command-line tool for game developers who want to inspect Wavefront OBJ mesh complexity before importing assets into a game engine such as Roblox Studio. It uses only Python's standard library at runtime and works locally without network requests.

## Quick start

Python 3.10 or later is required. From the repository directory:

```sh
python -m mesh_budget_audit examples/demo.obj --max-vertices 4 --max-triangles 2
python -m mesh_budget_audit examples/demo.obj --json
python -m mesh_budget_audit examples/demo.obj --fail-on-issues
python -m unittest discover -s tests -v
```

The example is intentionally synthetic and includes faults. The first command begins:

```text
Declared vertices: 6 | Referenced: 5
Validly indexed faces: 3 | Estimated triangles: 4
Objects: 2 | Groups: 3
Degenerate faces: 1 | Invalid faces: 1
Budget warnings: 2
```

The subsequent lines identify the budget violations and the source lines of bad faces. To install locally, use `python -m pip install .`; the installed command is `mesh-budget-audit`.

## What is counted?

- Declared vertex positions, unique referenced position indices, and unused declared positions.
- Faces with valid indices (including separately reported degenerates); invalid-index and underspecified faces are excluded.
- Triangle count estimated as `n - 2` for each indexed polygon with `n` corners.
- Counts by OBJ object and group. Repeated object names are merged. Groups are scoped to their object; objects and groups without faces are not listed. Faces in multiple groups count in each group, but only once in the whole-file totals.
- Position, texture and normal indices. Positive and negative relative indices are supported, and references are checked against previously declared records.
- Faces with repeated corner coordinates or near-zero Newell polygon area; these are possible degenerates and still count toward the estimated triangle budget.
- Unrecognized directives are listed in the JSON report and not interpreted.

Use `--max-vertices N` and `--max-triangles N` to enforce your own total and per-object/group review budgets. Both are optional and have no default: this tool does not assume limits for any specific engine. Total vertex budgets compare all declared positions; object/group budgets compare distinct position indices referenced by indexed faces. Values equal to the budget are accepted.

`--area-tolerance` is a nonnegative near-zero polygon area threshold, default `1e-12`, measured in squared OBJ coordinate units. OBJ units are not standardized, so adapt it to the scale of your assets.

Exit statuses: 0 if the file was analyzed (even with reported issues); 1 if any reported face issue or budget warning is found when using `--fail-on-issues`; 2 for unreadable files, invalid numerical records or invalid command line arguments. The full report is available with `--json`.

## Limitations

This is not a mesh importer or a renderer and has not been validated against particular engine versions. Actual triangulation and engine vertex counts may differ; UV seams, split normals, material boundaries and importer settings can duplicate vertices. Concave or nonplanar polygons may triangulate differently. The Newell area heuristic can flag self-intersecting polygons with a cancelling normal but does not detect every self-intersection, collinear corner, nonmanifold edge or winding problem.

The parser accepts standard OBJ polygon records (`v`, `vt`, `vn`, `f`, `o`, `g`) with comments and line continuation. Vertex-color extensions, geometry components such as points, curves, free-form surfaces, material files and texture contents are not interpreted. Forward vertex references are not supported. No STL, FBX, glTF or Roblox files are parsed. Inspect geometry in your actual 3D editor and test its import into your engine before shipping. This is an early independent utility, not an official Roblox product.

## License

Released under the [MIT License](LICENSE).
