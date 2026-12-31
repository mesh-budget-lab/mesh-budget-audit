"""Command line interface for mesh-budget-audit."""
import argparse
import json
from pathlib import Path
import sys
from .audit import analyze


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review polygon counts and mesh budgets in an OBJ file.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--max-vertices", type=int)
    parser.add_argument("--max-triangles", type=int)
    parser.add_argument("--area-tolerance", type=float, default=1e-12)
    parser.add_argument("--json", action="store_true", help="emit full JSON report")
    parser.add_argument("--fail-on-issues", action="store_true", help="exit 1 for warnings or face issues")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8-sig") as file:
            report = analyze(file, args.max_vertices, args.max_triangles, args.area_tolerance)
    except (OSError, UnicodeError, ValueError, OverflowError) as exc:
        print(f"mesh-budget-audit: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        totals = report["totals"]
        print(f"Declared vertices: {totals['declared_vertices']} | Referenced: {totals['vertices']}")
        print(f"Validly indexed faces: {totals['faces']} | Estimated triangles: {totals['estimated_triangles']}")
        print(f"Objects: {len(report['objects'])} | Groups: {len(report['groups'])}")
        print(f"Degenerate faces: {totals['degenerate_faces']} | Invalid faces: {totals['invalid_faces']}")
        print(f"Budget warnings: {len(report['budget_warnings'])}")
        for issue in report["budget_warnings"]:
            name = "/".join(s for s in (issue["object"], issue["group"]) if s)
            print(f"  {issue['scope']} {name or 'total'}: {issue['metric']} {issue['count']} > {issue['limit']}")
        for issue in report["diagnostics"]:
            print(f"  Line {issue['line']}: {issue['kind']}: {issue['message']}")
        print("Use --json for per-object and per-group counts.")
    return int(args.fail_on_issues and bool(report["diagnostics"] or report["budget_warnings"]))


if __name__ == "__main__":
    raise SystemExit(main())
