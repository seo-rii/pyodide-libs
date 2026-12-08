"""Check vector search, persisted indexes and the serial Python API in Pyodide."""

from pathlib import Path
import pickle
import struct
import sys
from tempfile import TemporaryDirectory

import hnswlib
import numpy as np


assert sys.platform == "emscripten"
assert sys.version_info[:3] == (3, 14, 2)
assert struct.calcsize("P") == 4
assert hnswlib.__file__.endswith(".cpython-314-wasm32-emscripten.so")

random = np.random.default_rng(147)
vectors = random.normal(size=(256, 8)).astype(np.float32)
ids = np.arange(1000, 1000 + len(vectors), dtype=np.uint32)
queries = vectors[::19] + np.float32(0.025)

for space in ("l2", "cosine"):
    if space == "l2":
        distances = np.square(queries[:, None, :] - vectors[None, :, :]).sum(axis=2)
    else:
        directions = queries / np.linalg.norm(queries, axis=1, keepdims=True)
        unit_vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        distances = 1 - directions @ unit_vectors.T
    nearest = np.argsort(distances, axis=1)[:, :5]
    expected_distances = np.take_along_axis(distances, nearest, axis=1)

    index = hnswlib.Index(space=space, dim=vectors.shape[1])
    index.init_index(max_elements=len(vectors), random_seed=123)
    index.set_num_threads(4)
    index.num_threads = 8
    assert index.num_threads == 1
    index.add_items(vectors, ids, num_threads=8)
    index.set_ef(len(vectors))
    assert index.get_current_count() == len(vectors)
    labels, actual_distances = index.knn_query(queries, k=5, num_threads=8)
    np.testing.assert_array_equal(labels, ids[nearest])
    np.testing.assert_allclose(actual_distances, expected_distances, atol=1e-6)

    with TemporaryDirectory() as directory:
        path = Path(directory) / "index.bin"
        index.save_index(str(path))
        assert path.stat().st_size == index.index_file_size()
        restored = hnswlib.Index(space=space, dim=vectors.shape[1])
        restored.load_index(str(path))
        restored.set_ef(len(vectors))
        np.testing.assert_array_equal(restored.knn_query(queries, k=5)[0], labels)

    copied = pickle.loads(pickle.dumps(index))
    assert copied.num_threads == 1
    np.testing.assert_array_equal(copied.knn_query(queries, k=5)[0], labels)

    if space == "l2":
        np.testing.assert_array_equal(index.get_items(ids[:3]), vectors[:3])
        np.testing.assert_array_equal(index.get_items(ids[:3], return_type="list"), vectors[:3])
        brute_force = hnswlib.BFIndex(space=space, dim=vectors.shape[1])
        brute_force.init_index(len(vectors))
        brute_force.add_items(vectors, ids)
        brute_force.num_threads = 8
        assert brute_force.num_threads == 1
        np.testing.assert_array_equal(
            brute_force.knn_query(queries, k=5, num_threads=8)[0], labels,
        )
        filtered = index.knn_query(queries, k=3, filter=lambda label: label % 2 == 0)[0]
        assert np.all(filtered % 2 == 0)

print("HNSWLIB_OK l2=5 cosine=5 save_reload=true pickle=true threads=1")
