import io
import math
import os

import torch

original_library_path = os.environ.get("LD_LIBRARY_PATH")
import torchaudio
import torchaudio.functional as F

assert os.environ.get("LD_LIBRARY_PATH") == original_library_path
assert torch.__version__ == "2.13.0+pyodide314.0.2.r7", torch.__version__
assert torchaudio.__version__ == "2.11.1+pyodide314.0.7.r1", torchaudio.__version__
assert torchaudio._extension._IS_TORCHAUDIO_EXT_AVAILABLE
assert torchaudio._extension._IS_ALIGN_AVAILABLE
assert torch._C._dispatch_has_kernel_for_dispatch_key("torchaudio::_lfilter_core_loop", "CPU")

# Direct CPU dispatch ensures the numerical result isn't a Python fallback.
windows = torch.tensor([[[1.0, 0.0, 0.0, 0.0]]])
coefficients = torch.tensor([[-0.5, 0.0]])
padded = torch.zeros(1, 1, 5)
filtered_native = torch.ops.torchaudio._lfilter_core_loop(windows, coefficients, padded)
torch.testing.assert_close(filtered_native, torch.tensor([[[0.0, 1.0, 0.5, 0.25, 0.125]]]))
filtered = F.lfilter(windows.squeeze(), torch.tensor([1.0, -0.5]), torch.tensor([1.0, 0.0]), clamp=False)
torch.testing.assert_close(filtered, filtered_native.flatten()[1:])

signal = torch.sin(torch.arange(1600) * (2 * math.pi * 400 / 16000))
resampled = F.resample(signal, 16000, 8000)
reference = torch.sin(torch.arange(800) * (2 * math.pi * 400 / 8000))
assert resampled.shape == (800,), resampled.shape
torch.testing.assert_close(resampled[32:-32], reference[32:-32], atol=0.002, rtol=0)

mel = torchaudio.transforms.MelSpectrogram(
    sample_rate=16000, n_fft=128, n_mels=16, hop_length=32
)(signal)
assert mel.shape[0] == 16 and torch.isfinite(mel).all() and mel.max() > 0

# t=1, target=1 and two equiprobable labels imply a single path at p=1/4.
logits = torch.zeros(1, 1, 2, 2, requires_grad=True)
target = torch.tensor([[1]], dtype=torch.int32)
lengths = torch.tensor([1], dtype=torch.int32)
loss = F.rnnt_loss(logits, target, lengths, lengths, blank=0)
torch.testing.assert_close(loss, torch.tensor(math.log(4.0)))
loss.backward()
assert torch.isfinite(logits.grad).all() and logits.grad.abs().sum() > 0

emissions = torch.tensor([[[0.0, -10.0], [-10.0, 0.0], [0.0, -10.0]]]).log_softmax(-1)
path, scores = F.forced_align(emissions, target, blank=0)
assert path.tolist() == [[0, 1, 0]], path
assert torch.isfinite(scores).all()

waveform = torch.tensor([[0.05, 0.01, -0.02, 0.03, -0.01]])
driven = F.overdrive(waveform, gain=15.0, colour=20.0)
assert driven.shape == waveform.shape and torch.isfinite(driven).all()
assert not torch.equal(waveform, driven)

try:
    torch.ops.torchaudio._lfilter_core_loop(windows.to(torch.int32), coefficients, torch.zeros_like(padded))
except RuntimeError:
    pass
else:
    raise AssertionError("Native lfilter accepted invalid int32 input")

for operation in (
    lambda: torchaudio.load(io.BytesIO(b"")),
    lambda: torchaudio.save(io.BytesIO(), waveform, 16000, format="wav"),
):
    try:
        operation()
    except ImportError as error:
        assert "TorchCodec" in str(error), str(error)
    else:
        raise AssertionError("TorchCodec unexpectedly available in the CPU fixture")

print(
    "TORCHAUDIO_OK",
    f"torch={torch.__version__}", f"audio={torchaudio.__version__}",
    f"filter={filtered.tolist()}", f"resample={tuple(resampled.shape)}",
    f"mel={tuple(mel.shape)}", f"rnnt={loss.item():.6f}", f"align={path.tolist()}",
    "overdrive=ok native_exception=ok no_torchcodec_error=ok",
)
