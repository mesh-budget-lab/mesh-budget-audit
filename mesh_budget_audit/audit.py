"""Read basic Wavefront OBJ polygon geometry and report configurable budgets."""

from dataclasses import dataclass, field
from math import hypot, isfinite


@dataclass
class Counts:
    vertices: set = field(default_factory=set)
    faces: int = 0
    triangles: int = 0
    degenerate_faces: int = 0
    invalid_faces: int = 0

    def add(self, indices, degenerate=False):
        self.vertices.update(indices)
        self.faces += 1
        self.triangles += len(indices) - 2
        self.degenerate_faces += int(degenerate)

    def report(self):
        return {
            "vertices": len(self.vertices), "faces": self.faces,
            "estimated_triangles": self.triangles,
            "degenerate_faces": self.degenerate_faces,
            "invalid_faces": self.invalid_faces,
        }


def finite(values):
    result = tuple(float(v) for v in values)
    if not all(isfinite(x) for x in result):
        raise ValueError("nonfinite numeric value")
    return result


def index(value, count, label):
    try:
        n = int(value)
    except ValueError as exc:
        raise ValueError(f"invalid {label} index {value!r}") from exc
    if n == 0:
        raise ValueError(f"{label} index zero is invalid")
    resolved = n - 1 if n > 0 else count + n
    if not 0 <= resolved < count:
        raise ValueError(f"{label} index {n} out of range (defined: {count})")
    return resolved


def face_index(token, positions, textures, normals):
    parts = token.split("/")
    if not 1 <= len(parts) <= 3 or not parts[0]:
        raise ValueError(f"invalid face reference {token!r}")
    if len(parts) == 2 and not parts[1] or len(parts) == 3 and not parts[2]:
        raise ValueError(f"invalid face reference {token!r}")
    p = index(parts[0], positions, "position")
    if len(parts) > 1 and parts[1]:
        index(parts[1], textures, "texture")
    if len(parts) == 3:
        index(parts[2], normals, "normal")
    return p


def degenerate_polygon(points, tolerance):
    # Repeated coordinates (including duplicated vertex records) or index
    # references create a zero-length edge or a repeated polygon corner.
    if len(set(points)) != len(points):
        return True
    # Newell area normal; shift to a local origin for numerical stability.
    origin = points[0]
    pts = [tuple(p[i] - origin[i] for i in range(3)) for p in points]
    nx = ny = nz = 0.0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        nx += a[1]*b[2] - a[2]*b[1]
        ny += a[2]*b[0] - a[0]*b[2]
        nz += a[0]*b[1] - a[1]*b[0]
    return hypot(nx, ny, nz) / 2 <= tolerance


def logical_lines(lines):
    pending = ""
    start = 1
    for lineno, raw in enumerate(lines, 1):
        content = raw.split("#", 1)[0].strip()
        if not pending:
            start = lineno
        if content.endswith("\\"):
            pending += content[:-1] + " "
            continue
        yield start, pending + content
        pending = ""
    if pending:
        raise ValueError(f"line {start}: unterminated continuation")


def analyze(lines, max_vertices=None, max_triangles=None, area_tolerance=1e-12):
    """Analyze an iterable of OBJ lines; return a JSON-compatible dictionary."""
    for name, value in (("max_vertices", max_vertices), ("max_triangles", max_triangles)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
            raise ValueError(f"{name} must be a positive integer")
    if not isfinite(area_tolerance) or area_tolerance < 0:
        raise ValueError("area_tolerance must be finite and nonnegative")
    positions = []
    textures = normals = 0
    total = Counts()
    objects = {}
    groups = {}
    obj = "default"
    active_groups = ["default"]
    diagnostics = []
    ignored = set()

    for lineno, line in logical_lines(lines):
        tokens = line.split()
        if not tokens:
            continue
        command, args = tokens[0], tokens[1:]
        try:
            if command == "v":
                if len(args) not in (3, 4):
                    raise ValueError("v requires x y z and optional homogeneous w")
                vals = finite(args)
                w = vals[3] if len(vals) == 4 else 1.0
                if w == 0:
                    raise ValueError("homogeneous vertex weight cannot be zero")
                point = tuple(v/w for v in vals[:3])
                if not all(isfinite(v) for v in point):
                    raise ValueError("homogeneous conversion produced a nonfinite position")
                positions.append(point)
            elif command == "vt":
                if not 1 <= len(args) <= 3:
                    raise ValueError("vt requires one to three coordinates")
                finite(args)
                textures += 1
            elif command == "vn":
                if len(args) != 3:
                    raise ValueError("vn requires three coordinates")
                finite(args)
                normals += 1
            elif command == "o":
                obj = " ".join(args) or "default"
            elif command == "g":
                active_groups = list(dict.fromkeys(args)) or ["default"]
            elif command == "f":
                sinks = [total, objects.setdefault(obj, Counts())]
                for group in active_groups:
                    sinks.append(groups.setdefault((obj, group), Counts()))
                try:
                    if len(args) < 3:
                        raise ValueError("a polygon face needs at least three references")
                    indices = [face_index(t, len(positions), textures, normals) for t in args]
                except ValueError as exc:
                    for sink in sinks:
                        sink.invalid_faces += 1
                    diagnostics.append({"line": lineno, "kind": "invalid_face", "message": str(exc)})
                    continue
                degenerate = degenerate_polygon([positions[i] for i in indices], area_tolerance)
                for sink in sinks:
                    sink.add(indices, degenerate)
                if degenerate:
                    diagnostics.append({"line": lineno, "kind": "degenerate_face",
                                        "message": "repeated polygon corner or near-zero Newell area"})
            else:
                ignored.add(command)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"line {lineno}: {exc}") from exc

    obj_reports = [{"object": name, **count.report()} for name, count in sorted(objects.items())]
    group_reports = [{"object": name, "group": group, **count.report()}
                     for (name, group), count in sorted(groups.items())]
    aggregate = total.report()
    aggregate["declared_vertices"] = len(positions)
    aggregate["unused_vertices"] = len(positions) - len(total.vertices)
    aggregate["declared_texture_coordinates"] = textures
    aggregate["declared_normals"] = normals
    warnings = []
    for scope, rows in (("mesh", [aggregate]), ("object", obj_reports), ("group", group_reports)):
        for row in rows:
            for field, limit in (("vertices", max_vertices), ("estimated_triangles", max_triangles)):
                # For the whole file include unused declared positions in the vertex budget.
                count = row["declared_vertices"] if scope == "mesh" and field == "vertices" else row[field]
                if limit is not None and count > limit:
                    warnings.append({"scope": scope, "object": row.get("object"),
                                     "group": row.get("group"), "metric": field,
                                     "count": count, "limit": limit})
    return {
        "totals": aggregate, "objects": obj_reports, "groups": group_reports,
        "diagnostics": diagnostics, "budget_warnings": warnings,
        "settings": {"max_vertices": max_vertices, "max_triangles": max_triangles,
                     "area_tolerance": area_tolerance},
        "ignored_directives": sorted(ignored),
    }
