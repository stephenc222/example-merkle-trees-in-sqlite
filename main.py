from pathlib import Path
from merkle_tree import MerkleTree


if __name__ == "__main__":
    # Remove existing db for a clean run
    db_file = Path("merkle_tree.db")
    if db_file.exists():
        db_file.unlink()

    # Example dataset
    data = ["alpha", "beta", "gamma", "delta", "epsilon"]

    # Use the MerkleTree class with context manager
    with MerkleTree("merkle_tree.db") as tree:
        # Build the tree
        root_id = tree.build_tree(data)
        print("Root node ID:", root_id)

        # Find a leaf node by data
        leaf_result = tree.get_leaf_by_data("gamma")
        if leaf_result:
            leaf_id, leaf_hash = leaf_result
            print("Leaf:", leaf_id, leaf_hash)
            
            # Get proof for the leaf
            proof = tree.get_proof(leaf_id)
            print("Proof for 'gamma':", proof)

            # Get root hash and verify
            root_hash = tree.get_root_hash()
            is_valid = MerkleTree.verify_proof("gamma", proof, root_hash)
            print("Verification:", is_valid)
        else:
            print("Leaf 'gamma' not found!")

    print(f"Merkle tree stored in {db_file.resolve()}")
