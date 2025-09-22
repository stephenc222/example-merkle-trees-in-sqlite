import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional

import sqlite3


def _short(h: Optional[str], n: int = 10) -> str:
    return (h or "")[0:n]


def load_nodes(db_path: Path) -> Dict[int, dict]:
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute(
        """
        SELECT id, parent_id, left_child_id, right_child_id, hash, level, is_leaf, data
        FROM merkle_nodes
        """
    )
    rows = cur.fetchall()
    con.close()
    nodes: Dict[int, dict] = {}
    for r in rows:
        nid, pid, left, right, h, level, is_leaf, data = r
        nodes[nid] = {
            "id": nid,
            "parent_id": pid,
            "left": left,
            "right": right,
            "hash": h,
            "level": level,
            "is_leaf": bool(is_leaf),
            "data": data,
        }
    return nodes


def find_root(nodes: Dict[int, dict]) -> Optional[int]:
    roots = [n["id"] for n in nodes.values() if n["parent_id"] is None]
    return roots[0] if roots else None


def bfs_levels(nodes: Dict[int, dict], root_id: int) -> List[List[int]]:
    levels: List[List[int]] = []
    current = [root_id]
    while current:
        levels.append(current[:])
        nxt: List[int] = []
        for nid in current:
            node = nodes.get(nid)
            if not node:
                continue
            if node.get("left") is not None:
                nxt.append(node["left"])
            if node.get("right") is not None:
                nxt.append(node["right"])
        current = nxt
    return levels


def render_ascii(nodes: Dict[int, dict], root_id: int) -> str:
    levels = bfs_levels(nodes, root_id)
    lines: List[str] = []
    lines.append(f"Root: id={root_id} hash={_short(nodes[root_id]['hash'])}")
    for depth, lvl in enumerate(levels):
        parts = []
        for nid in lvl:
            n = nodes[nid]
            tag = "L" if n["is_leaf"] else "N"
            data = f" data='{n['data']}'" if n["is_leaf"] and n.get("data") is not None else ""
            parts.append(f"[{tag} id={nid} h={_short(n['hash'])}{data}]")
        lines.append(f"Level {depth}: " + "  ".join(parts))
    return "\n".join(lines)


def render_dot(nodes: Dict[int, dict], root_id: int) -> str:
    out: List[str] = []
    out.append("digraph MerkleTree {")
    out.append("  rankdir=TB;")
    out.append("  node [shape=box, fontname=\"Menlo\", fontsize=10];")

    # Nodes
    for n in nodes.values():
        nid = n["id"]
        label = [f"id: {nid}", f"lvl: {n['level']}", f"hash: {_short(n['hash'], 12)}"]
        if n["is_leaf"] and n.get("data") is not None:
            label.append(f"data: {n['data']}")
        fill = "lightgreen" if n["is_leaf"] else "lightblue"
        if nid == root_id:
            fill = "gold"
        out.append(
            f"  n{nid} [label=\"" + "\\n".join(label) + f"\", style=filled, fillcolor={fill}];"
        )

    # Edges
    for n in nodes.values():
        pid = n["id"]
        for child in (n.get("left"), n.get("right")):
            if child is not None and child in nodes:
                out.append(f"  n{pid} -> n{child};")

    # Group by SQL level (optional ranks)
    levels: Dict[int, List[int]] = {}
    for n in nodes.values():
        levels.setdefault(n["level"], []).append(n["id"])
    for lvl, ids in sorted(levels.items(), key=lambda x: x[0], reverse=True):
        # SQL levels: leaves=0, root=max; reverse to place root at top
        same_rank = " ".join(f"n{i}" for i in ids)
        out.append(f"  {{ rank=same; {same_rank}; }}")

    out.append("}")
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(description="Visualize the current Merkle tree from SQLite.")
    p.add_argument("--db", default="merkle_tree.db", help="Path to SQLite DB (default: merkle_tree.db)")
    p.add_argument(
        "--format",
        choices=["ascii", "dot"],
        default="ascii",
        help="Output format: ascii (levels) or dot (Graphviz)",
    )
    args = p.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Database not found: {db_path}", file=sys.stderr)
        sys.exit(2)

    nodes = load_nodes(db_path)
    if not nodes:
        print("No nodes found in merkle_nodes.", file=sys.stderr)
        sys.exit(1)

    root_id = find_root(nodes)
    if root_id is None:
        print("No root found (no node with parent_id IS NULL).", file=sys.stderr)
        sys.exit(1)

    if args.format == "ascii":
        print(render_ascii(nodes, root_id))
    else:
        print(render_dot(nodes, root_id))


if __name__ == "__main__":
    main()

