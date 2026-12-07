from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import onnx
from onnx import TensorProto, helper
from onnxruntime_on_pyodide import InferenceError, Session, runtime_version

assert runtime_version() == "1.32.0"
make_tensor = helper.make_tensor_value_info
graph = helper.make_graph(
    [
        helper.make_node("MatMul", ["x", "weights"], ["product"]),
        helper.make_node("Add", ["product", "bias"], ["sum"]),
        helper.make_node("Relu", ["sum"], ["output"]),
    ],
    "small-network",
    [make_tensor("x", TensorProto.FLOAT, ["batch", 2]),
     make_tensor("bias", TensorProto.FLOAT, [2])],
    [make_tensor("output", TensorProto.FLOAT, ["batch", 2]),
     make_tensor("sum", TensorProto.FLOAT, ["batch", 2])],
    [helper.make_tensor("weights", TensorProto.FLOAT, [2, 2], [2, -1, 1, 2])],
)
model = helper.make_model(graph, ir_version=10, opset_imports=[helper.make_opsetid("", 13)])
onnx.checker.check_model(model)
model_bytes = model.SerializeToString()

x = np.array([[-2, 1], [3, 2]], dtype=np.float32)
bias = np.array([1, -2], dtype=np.float32)
expected_sum = x @ np.array([[2, -1], [1, 2]], dtype=np.float32) + bias
expected_output = np.maximum(expected_sum, 0)
with TemporaryDirectory() as folder:
    path = Path(folder, "network.onnx")
    path.write_bytes(model_bytes)
    with Session(path) as session:
        assert session.output_names == ("output", "sum")
        result = session.run({"x": x, "bias": bias})
        assert tuple(result) == session.output_names
        np.testing.assert_array_equal(result["output"], expected_output)
        np.testing.assert_array_equal(result["sum"], expected_sum)
        selected = session.run({"x": x[::-1], "bias": bias}, output_names=["sum"])
        assert tuple(selected) == ("sum",)
        np.testing.assert_array_equal(selected["sum"], expected_sum[::-1])
        try:
            session.run({"x": x, "bias": bias.astype(np.float64)})
        except InferenceError as error:
            assert "tensor" in str(error).lower(), error
        else:
            raise AssertionError("Unexpected dtype was accepted")
        np.testing.assert_array_equal(session.run({"x": x, "bias": bias})["output"], expected_output)
    np.testing.assert_array_equal(result["output"], expected_output)
    session.close()
    try:
        session.run({"x": x, "bias": bias})
    except RuntimeError as error:
        assert "closed" in str(error), error
    else:
        raise AssertionError("The closed session was reused")

with Session(model_bytes) as session:
    np.testing.assert_array_equal(session.run({"x": x[:1], "bias": bias})["output"], expected_output[:1])
    assert session.run({"x": x[:0], "bias": bias})["output"].shape == (0, 2)

try:
    Session(b"not a protobuf model")
except InferenceError:
    pass
else:
    raise AssertionError("Invalid model was accepted")

print("ONNXRUNTIME_CPU_OK", runtime_version(), "dynamic_batch=true outputs=2 invalid_model=checked")
