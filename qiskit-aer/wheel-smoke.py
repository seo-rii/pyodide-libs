"""Validate actual Aer backend execution on the CPU WebAssembly extension."""

from pathlib import Path

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.providers import JobStatus
import qiskit_aer
from qiskit_aer import AerSimulator
from qiskit_aer.backends import controller_wrappers
from qiskit_aer.noise import NoiseModel, depolarizing_error


assert qiskit_aer.__version__ == "0.18.4+pyodide314.0.7.r1"
module = Path(controller_wrappers.__file__)
assert module.read_bytes().startswith(b"\0asm\x01\0\0\0")
assert controller_wrappers.aer_get_system_memory_mb() >= 512

bell = QuantumCircuit(2)
bell.h(0)
bell.cx(0, 1)
bell.measure_all()
simulator = AerSimulator(method="statevector")
backend_bell = transpile(bell, simulator, optimization_level=3)
job = simulator.run(backend_bell, shots=256, seed_simulator=217)
result = job.result()
assert job.status() == JobStatus.DONE
assert result.success
counts = result.get_counts()
assert set(counts) == {"00", "11"} and sum(counts.values()) == 256
assert 80 <= counts["00"] <= 176
assert result.results[0].metadata["method"] == "statevector"

noisy_circuit = QuantumCircuit(1)
noisy_circuit.x(0)
noisy_circuit.measure_all()
noise = NoiseModel()
noise.add_all_qubit_quantum_error(depolarizing_error(1.0, 1), "x")
noisy_backend = AerSimulator(method="density_matrix", noise_model=noise)
result = noisy_backend.run(noisy_circuit, shots=512, seed_simulator=123).result()
assert result.success
noisy_counts = result.get_counts()
assert set(noisy_counts) == {"0", "1"} and sum(noisy_counts.values()) == 512
assert 170 <= noisy_counts["0"] <= 342
assert result.results[0].metadata["method"] == "density_matrix"

# Explicitly exercise the f2c LAPACK path for matrix product decomposition.
mps = AerSimulator(method="matrix_product_state", mps_lapack=True)
state = bell.remove_final_measurements(inplace=False)
state.save_statevector()
result = mps.run(state, seed_simulator=7).result()
assert result.success
np.testing.assert_allclose(
    result.get_statevector().data,
    np.array([1, 0, 0, 1]) / np.sqrt(2),
    atol=1e-10,
)
print(f"AER_OK {qiskit_aer.__version__} bell={counts} noisy={noisy_counts} lapack=ok")
