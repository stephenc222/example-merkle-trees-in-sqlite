import hashlib
import sqlite3
from pathlib import Path
from typing import List, Tuple, Optional


class MerkleTree:
    """A Merkle tree implementation with SQLite storage for data integrity verification."""

    def __init__(self, db_path: str = "merkle_tree.db"):
        """Initialize the Merkle tree with a database connection."""
        self.db_path = Path(db_path)
        self.connection = None
        self.root_id = None

    def __enter__(self):
        """Context manager entry - establish database connection."""
        self.connection = sqlite3.connect(self.db_path)
        self.connection.execute("PRAGMA foreign_keys = ON;")
        self._init_db()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - close database connection."""
        if self.connection:
            self.connection.close()

    @staticmethod
    def _sha256(data_bytes: bytes) -> str:
        """Compute SHA256 hash of input data."""
        return hashlib.sha256(data_bytes).hexdigest()

    def _build_tree_levels(self, data_blocks: List[str]) -> List[List[str]]:
        """Build levels of the Merkle tree and return them as a list of lists."""
        leaves = [self._sha256(d.encode() if isinstance(d, str) else d) for d in data_blocks]
        tree_levels = [leaves]

        while len(tree_levels[-1]) > 1:
            level = tree_levels[-1]
            next_level = []
            for i in range(0, len(level), 2):
                left = level[i]
                right = level[i + 1] if i + 1 < len(level) else left
                parent_hash = self._sha256((left + right).encode())
                next_level.append(parent_hash)
            tree_levels.append(next_level)
        return tree_levels

    def _init_db(self):
        """Create database schema if it doesn't exist."""
        db_cursor = self.connection.cursor()
        db_cursor.execute(
            """
        CREATE TABLE IF NOT EXISTS merkle_nodes (
            id INTEGER PRIMARY KEY,
            parent_id INTEGER,
            left_child_id INTEGER,
            right_child_id INTEGER,
            hash TEXT NOT NULL,
            level INTEGER NOT NULL,
            is_leaf BOOLEAN NOT NULL,
            data TEXT,
            FOREIGN KEY(parent_id) REFERENCES merkle_nodes(id),
            FOREIGN KEY(left_child_id) REFERENCES merkle_nodes(id),
            FOREIGN KEY(right_child_id) REFERENCES merkle_nodes(id)
        );
        """
        )
        self.connection.commit()

    def build_tree(self, data_blocks: List[str]) -> int:
        """Build and store the Merkle tree from data blocks. Returns root node ID."""
        if not self.connection:
            raise RuntimeError("Database connection not established. Use as context manager.")

        db_cursor = self.connection.cursor()
        tree_levels = self._build_tree_levels(data_blocks)
        node_map = {}

        for level, hashes in enumerate(tree_levels):
            for idx, h in enumerate(hashes):
                is_leaf = level == 0
                node_data = data_blocks[idx] if is_leaf else None
                db_cursor.execute(
                    """
                    INSERT INTO merkle_nodes
                    (parent_id, left_child_id, right_child_id, hash, level, is_leaf, data)
                    VALUES (NULL, NULL, NULL, ?, ?, ?, ?)
                """,
                    (h, level, is_leaf, node_data),
                )
                node_map[(level, idx)] = db_cursor.lastrowid

        for level in range(len(tree_levels) - 1):
            for idx in range(len(tree_levels[level])):
                child_id = node_map[(level, idx)]
                parent_idx = idx // 2
                parent_id = node_map[(level + 1, parent_idx)]

                if idx % 2 == 0:
                    db_cursor.execute(
                        "UPDATE merkle_nodes SET left_child_id=? WHERE id=?",
                        (child_id, parent_id),
                    )
                else:
                    db_cursor.execute(
                        "UPDATE merkle_nodes SET right_child_id=? WHERE id=?",
                        (child_id, parent_id),
                    )

                db_cursor.execute(
                    "UPDATE merkle_nodes SET parent_id=? WHERE id=?",
                    (parent_id, child_id),
                )

        self.connection.commit()
        self.root_id = node_map[(len(tree_levels) - 1, 0)]
        return self.root_id

    def get_proof(self, node_id: int) -> List[Tuple[str, bool]]:
        """Get the Merkle proof for a given leaf node."""
        if not self.connection:
            raise RuntimeError("Database connection not established. Use as context manager.")

        db_cursor = self.connection.cursor()
        proof_path: List[Tuple[str, bool]] = []

        while True:
            db_cursor.execute("SELECT parent_id FROM merkle_nodes WHERE id=?", (node_id,))
            row = db_cursor.fetchone()
            if not row or row[0] is None:
                break
            parent_id = row[0]

            db_cursor.execute(
                "SELECT left_child_id, right_child_id FROM merkle_nodes WHERE id=?",
                (parent_id,),
            )
            left, right = db_cursor.fetchone()

            if node_id == left:
                sibling_id = right
                is_left_child = True
            else:
                sibling_id = left
                is_left_child = False

            db_cursor.execute("SELECT hash FROM merkle_nodes WHERE id=?", (sibling_id,))
            sibling_hash = db_cursor.fetchone()[0]

            proof_path.append((sibling_hash, is_left_child))
            node_id = parent_id
        return proof_path

    def get_leaf_by_data(self, data_item: str) -> Optional[Tuple[int, str]]:
        """Find a leaf node by its data. Returns (node_id, hash) or None if not found."""
        if not self.connection:
            raise RuntimeError("Database connection not established. Use as context manager.")

        db_cursor = self.connection.cursor()
        db_cursor.execute(
            "SELECT id, hash FROM merkle_nodes WHERE is_leaf=1 AND data=?",
            (data_item,),
        )
        result = db_cursor.fetchone()
        return result if result else None

    def get_root_hash(self) -> Optional[str]:
        """Get the root hash of the tree."""
        if not self.connection:
            return None

        db_cursor = self.connection.cursor()
        
        # If we have a cached root_id, use it
        if self.root_id:
            db_cursor.execute("SELECT hash FROM merkle_nodes WHERE id=?", (self.root_id,))
            result = db_cursor.fetchone()
            return result[0] if result else None
        
        # Otherwise, find the root node (node with no parent)
        db_cursor.execute("SELECT hash FROM merkle_nodes WHERE parent_id IS NULL")
        result = db_cursor.fetchone()
        return result[0] if result else None

    @staticmethod
    def verify_proof(
        data_item: str, proof_path: List[Tuple[str, bool]], expected_root: str
    ) -> bool:
        """Verify that a leaf + proof recomputes the given root hash."""
        current = hashlib.sha256(data_item.encode()).hexdigest()
        for sibling_hash, is_left_child in proof_path:
            if is_left_child:
                current = hashlib.sha256((current + sibling_hash).encode()).hexdigest()
            else:
                current = hashlib.sha256((sibling_hash + current).encode()).hexdigest()
        return current == expected_root

