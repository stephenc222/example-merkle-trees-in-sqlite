# Example: Merkle Trees in SQLite

Companion repository for the tutorial “Merkle Trees in SQLite with Python” — blog post [link](https://stephencollins.tech/posts/merkle-trees-sqlite-python-tutorial).

This repo illustrates how to:

- Build a Merkle tree from arbitrary data blocks.
- Persist the full tree (nodes, parent/child links, and leaf data) in SQLite.
- Generate inclusion proofs for leaves and verify them against the root.

It's a minimal Python 3.12 project with zero dependencies, using only the standard library (`hashlib`, `sqlite3`, `pathlib`).

## Requirements

- Python 3.12+
- `uv` (optional, for convenient console scripts)

Install `uv` (one option):

```bash
pipx install uv
# or: curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Quickstart

Run the example (choose your preferred method):

```bash
# With uv (recommended)
uv run main.py

# Or with plain Python
python3 main.py
```

You should see output similar to:

```
Root node ID: 31
Leaf: 3 5f9a...  
Proof for 'gamma': [('...', True), ...]
Verification: True
Merkle tree stored in /absolute/path/merkle_tree.db
```

Notes:

- On each run, `main.py` deletes any existing `merkle_tree.db` for a clean build.
- The example uses sample data: `['alpha', 'beta', 'gamma', 'delta', 'epsilon']`.

This project has zero dependencies, so both methods work identically.

## How it works

The core implementation lives in `merkle_tree.py` as the `MerkleTree` class. It provides:

- `build_tree(data_blocks)`: Hashes leaves with SHA‑256, pairs them level by level (duplicating the last hash if needed), and stores every node in SQLite. Returns the root node ID.
- `get_proof(leaf_node_id)`: Walks up to the root, collecting sibling hashes and whether the current node was a left/right child.
- `verify_proof(data_item, proof_path, expected_root)`: Recomputes the path hash to confirm inclusion against the root.
- `get_leaf_by_data(data_item)`: Looks up a leaf node by its original data string.
- `get_root_hash()`: Reads the current root hash from the DB (works with both new and existing databases).

The class uses a context manager pattern for automatic database connection management:

```python
with MerkleTree("merkle_tree.db") as tree:
    root_id = tree.build_tree(["alpha", "beta", "gamma"])
    proof = tree.get_proof(leaf_id)
    is_valid = MerkleTree.verify_proof("gamma", proof, tree.get_root_hash())
```

### Key Features

- **Context Manager**: Automatic database connection management with `with` statement
- **Type Hints**: Full type annotations for better IDE support and documentation
- **Error Handling**: Proper validation of database connection state
- **Flexible Root Access**: `get_root_hash()` works with both new and existing databases
- **Clean API**: Intuitive method names and consistent return types

### SQLite schema

All nodes (leaves and internal) are stored in a single table:

```sql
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
```

Implementation details:

- Leaves are `sha256(data.encode()).hexdigest()`.
- Internal nodes concatenate child hashes as hex strings and hash that bytestring: `sha256((left + right).encode()).hexdigest()`.
- For odd counts at any level, the last hash is duplicated (standard “Bitcoin‑style” padding).

## Inspect the database

After running, open `merkle_tree.db` in your favorite SQLite client, or use the CLI:

```bash
sqlite3 merkle_tree.db
sqlite> .schema merkle_nodes
sqlite> SELECT id, level, is_leaf, substr(hash,1,16) AS h, data FROM merkle_nodes ORDER BY level, id LIMIT 10;
```

To view the root:

```sql
SELECT id, hash FROM merkle_nodes WHERE parent_id IS NULL;
```

## Verify via SQL

Below shows how to extract the inclusion proof for a specific leaf using only SQL, then verify the hash path with a tiny Python snippet.

1) Open the DB:

```bash
sqlite3 merkle_tree.db
```

2) Find the leaf row for a value (e.g., 'gamma') and the root hash:

```sql
-- Leaf row and its hash
SELECT id AS leaf_id, hash AS leaf_hash FROM merkle_nodes WHERE is_leaf=1 AND data='gamma';

-- Root hash
SELECT hash AS root_hash FROM merkle_nodes WHERE parent_id IS NULL;
```

3) Extract the proof path (sibling hashes and left/right positions) from the leaf to the root using a recursive CTE:

```sql
-- Sibling hashes from leaf → root, with position info
WITH RECURSIVE path(node_id, parent_id, depth) AS (
  SELECT id, parent_id, 0 FROM merkle_nodes WHERE is_leaf=1 AND data='gamma'
  UNION ALL
  SELECT m.id, m.parent_id, depth + 1
  FROM merkle_nodes m
  JOIN path ON m.id = path.parent_id
  WHERE m.parent_id IS NOT NULL
), proof AS (
  SELECT
    c.node_id AS current_id,
    p.left_child_id,
    p.right_child_id,
    CASE WHEN c.node_id = p.left_child_id THEN p.right_child_id ELSE p.left_child_id END AS sibling_id,
    CASE WHEN c.node_id = p.left_child_id THEN 1 ELSE 0 END AS is_left_child,
    c.depth
  FROM path c
  JOIN merkle_nodes p ON p.id = c.parent_id
)
SELECT
  (SELECT hash FROM merkle_nodes WHERE id = sibling_id) AS sibling_hash,
  is_left_child,
  depth
FROM proof
ORDER BY depth;
```

4) Verify the proof by recomputing the hashes in Python (copy the `sibling_hash` and `is_left_child` rows from step 3, and the `root_hash` from step 2):

```python
import hashlib

data = 'gamma'
root_hash = '...paste root_hash here...'

# Paste rows from SQL (ORDER BY depth) as a list of tuples:
# [('sibling_hash_at_depth0', 1), ('sibling_hash_at_depth1', 0), ...]
proof = [
    # example:
    # ('3a1f...abcd', 1),
    # ('7b9e...1234', 0),
]

current = hashlib.sha256(data.encode()).hexdigest()
for sibling_hash, is_left_child in proof:
    if is_left_child:
        current = hashlib.sha256((current + sibling_hash).encode()).hexdigest()
    else:
        current = hashlib.sha256((sibling_hash + current).encode()).hexdigest()

print('Matches root:', current == root_hash)
```

## Project layout

- `main.py` — Simple demo script that imports and uses the MerkleTree class.
- `merkle_tree.py` — Core MerkleTree class implementation with SQLite storage.
- `print_proof.py` — Helper CLI to print a leaf's proof and verify.
- `visualize_tree.py` — Helper CLI to visualize the tree (ASCII or Graphviz DOT).
- `pyproject.toml` — Minimal project metadata and console script definitions.
- `uv.lock` — Lockfile generated by `uv`.
- `README.md` — This file.

## Limitations and notes

- This is an educational example; it does not address performance tuning, concurrency, or very large datasets.
- Hashing concatenates hex strings of child hashes; if you need byte‑level semantics or domain separation, adapt accordingly.
- The demo deletes the database file on each run.
- The MerkleTree class uses context managers for automatic database connection management.
- Cursors are automatically cleaned up when the connection closes (no explicit cursor.close() needed).

## Blog post

Read the full tutorial for background and tradeoffs: <BLOG_POST_URL>

## Helper: print a proof

After you've run the demo once (so `merkle_tree.db` exists), you can print a proof and verify it:

```bash
uv run python print_proof.py gamma
# or with a specific DB path
uv run python print_proof.py gamma --db merkle_tree.db

# JSON output
uv run python print_proof.py gamma --json
```

Example output:
```
Data: gamma
DB: merkle_tree.db
Leaf: id=3 hash=be9d587defa1f0c09ef49eb17e206983a5f8f8289e4281860bd0ee5a19592c67
Root: afc48ec3cfee769564b2d186a070fb68c37060d03f119e7869dbeab14369e6c3
Proof (sibling_hash, is_left_child):
   ('4f4a9410ffcdf895c4adb880659e9b5c0dd1f23a30790684340b3eaacb045398', True)
   ('0cb0309affcf4f994813ec26b8afc7e0b758605a04641de9871e04363de5e6b8', False)
   ('673e72bb4440299aa39d99c169e5d415f1fbd681ebc381155c48c3b4338830bd', True)
Verification: True
```

### Console scripts (optional)

Convenient console scripts are defined in the minimal `pyproject.toml`:

```bash
# Using uv (recommended)
uv run example-merkle-proof gamma
uv run example-merkle-proof gamma --json
uv run example-merkle-visualize --format ascii

# Or install as a tool (one-time setup)
pipx install .
example-merkle-proof gamma
example-merkle-visualize --format ascii
```

## Helper: visualize the tree

Generate an ASCII summary of the current tree:

```bash
uv run python visualize_tree.py --format ascii
```

Output looks like:

```
Root: id=31 hash=abc123def4
Level 0: [N id=31 h=abc123def4]
Level 1: [N id=25 h=1122aa33bb]  [N id=30 h=99ee77cc55]
Level 2: [L id=3 h=5f9a1b2c3d data='gamma']  [L id=4 h=...]
```

Export a Graphviz DOT graph (pipe to `dot` if installed):

```bash
uv run python visualize_tree.py --format dot > tree.dot
dot -Tpng tree.dot -o tree.png   # requires Graphviz installed locally
```

Console script alternative:

```bash
uv run example-merkle-visualize --format ascii
```

## Project Structure

This is a minimal, zero-dependency project with a flat structure:

```
├── main.py              # Demo script
├── merkle_tree.py       # Core MerkleTree class
├── print_proof.py       # Proof printing tool
├── visualize_tree.py    # Tree visualization tool
├── pyproject.toml       # Minimal project metadata (11 lines)
└── README.md           # This documentation
```

The `pyproject.toml` contains only the essentials:
- Project metadata (name, version, description)
- Python version requirement
- Console script definitions for convenient CLI access
