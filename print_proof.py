import argparse
import json
import sys
from pathlib import Path

from merkle_tree import MerkleTree


def main():
    parser = argparse.ArgumentParser(
        description="Print Merkle inclusion proof for a given leaf (data string) from an existing SQLite DB."
    )
    parser.add_argument("data", help="Leaf data string to prove (e.g., 'gamma')")
    parser.add_argument(
        "--db",
        default="merkle_tree.db",
        help="Path to SQLite database file (default: merkle_tree.db)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON (proof and verification)",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Database not found: {db_path}", file=sys.stderr)
        sys.exit(2)

    with MerkleTree(str(db_path)) as tree:
        leaf = tree.get_leaf_by_data(args.data)
        if not leaf:
            msg = f"Leaf not found for data: {args.data}"
            if args.json:
                print(json.dumps({"ok": False, "error": msg}))
            else:
                print(msg, file=sys.stderr)
            sys.exit(1)

        leaf_id, leaf_hash = leaf
        proof = tree.get_proof(leaf_id)
        root_hash = tree.get_root_hash()

        verified = MerkleTree.verify_proof(args.data, proof, root_hash)

        if args.json:
            # proof is List[Tuple[str, bool]] -> emit as list of {sibling_hash, is_left_child}
            proof_json = [
                {"sibling_hash": h, "is_left_child": is_left}
                for (h, is_left) in proof
            ]
            print(
                json.dumps(
                    {
                        "ok": True,
                        "data": args.data,
                        "leaf_id": leaf_id,
                        "leaf_hash": leaf_hash,
                        "root_hash": root_hash,
                        "verified": verified,
                        "proof": proof_json,
                    },
                    indent=2,
                )
            )
        else:
            print(f"Data: {args.data}")
            print(f"DB: {db_path}")
            print(f"Leaf: id={leaf_id} hash={leaf_hash}")
            print(f"Root: {root_hash}")
            print("Proof (sibling_hash, is_left_child):")
            for item in proof:
                print("  ", item)
            print(f"Verification: {verified}")


if __name__ == "__main__":
    main()
