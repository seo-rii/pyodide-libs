import io
import math
import os
import struct
import tempfile
import wave
from pathlib import Path

import torch
import torchaudio

library_path = os.environ.get("LD_LIBRARY_PATH")
import torchcodec
from torchcodec._core import get_ffmpeg_library_versions
from torchcodec.decoders import AudioDecoder
from torchcodec.encoders import AudioEncoder

assert os.environ.get("LD_LIBRARY_PATH") == library_path
assert torch.__version__ == "2.13.0+pyodide314.0.2.r7", torch.__version__
assert torchaudio.__version__ == "2.11.1+pyodide314.0.7.r1", torchaudio.__version__
assert torchcodec.__version__ == "1.0.0+pyodide314.0.7.r1", torchcodec.__version__
versions = get_ffmpeg_library_versions()
assert versions["ffmpeg_version"] == "7.1.6", versions
for operation in ("get_frames_by_pts_in_range_audio", "streaming_encoder_add_samples"):
    assert torch._C._dispatch_has_kernel_for_dispatch_key(f"torchcodec_ns::{operation}", "CPU"), operation

sample_rate = 16000
num_samples = 8192
left = [(index % 191 - 95) * 128 for index in range(num_samples)]
right = [(index % 71 - 35) * -256 for index in range(num_samples)]
pcm = b"".join(struct.pack("<hh", first, second) for first, second in zip(left, right))
reference = torch.tensor([left, right], dtype=torch.float32) / 32768

# Give the decoder a WAV built independently of the package.
source = io.BytesIO()
with wave.open(source, "wb") as stream:
    stream.setnchannels(2)
    stream.setsampwidth(2)
    stream.setframerate(sample_rate)
    stream.writeframes(pcm)

source.seek(0)
decoder = AudioDecoder(source)
assert decoder.stream_index == 0
assert decoder.metadata.codec == "pcm_s16le", decoder.metadata
assert decoder.metadata.sample_rate == sample_rate
assert decoder.metadata.num_channels == 2
assert math.isclose(decoder.metadata.duration_seconds, num_samples / sample_rate, abs_tol=1e-6)
all_samples = decoder.get_all_samples()
assert all_samples.sample_rate == sample_rate
assert all_samples.pts_seconds == 0
assert math.isclose(all_samples.duration_seconds, num_samples / sample_rate, abs_tol=1e-6)
torch.testing.assert_close(all_samples.data, reference, atol=0, rtol=0)

# Reuse the decoder, first crossing a packet boundary and then seeking backwards.
for start, stop in ((4073, 4255), (23, 215)):
    selected = decoder.get_samples_played_in_range(start / sample_rate, stop / sample_rate)
    assert math.isclose(selected.pts_seconds, start / sample_rate, abs_tol=1e-6)
    assert selected.sample_rate == sample_rate
    torch.testing.assert_close(selected.data, reference[:, start:stop], atol=0, rtol=0)

data, rate = torchaudio.load(io.BytesIO(source.getvalue()), frame_offset=173, num_frames=257, channels_first=False)
assert rate == sample_rate
torch.testing.assert_close(data, reference[:, 173:430].T, atol=0, rtol=0)

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "audio.wav"
    torchaudio.save(path, reference.T, sample_rate, channels_first=False)
    with wave.open(str(path), "rb") as written:
        assert written.getnchannels() == 2
        assert written.getsampwidth() == 2
        assert written.getframerate() == sample_rate
        assert written.getnframes() == num_samples
        assert written.readframes(num_samples) == pcm
    data, rate = torchaudio.load(path)
    assert rate == sample_rate
    torch.testing.assert_close(data, reference, atol=0, rtol=0)
    empty, rate = torchaudio.load(path, frame_offset=num_samples, channels_first=False)
    assert rate == sample_rate and empty.shape == (0, 2)

encoder = AudioEncoder(reference, sample_rate=sample_rate)
wav = io.BytesIO()
encoder.to_file_like(wav, format="wav")
assert not wav.closed
with wave.open(io.BytesIO(wav.getvalue()), "rb") as written:
    assert written.getnframes() == num_samples
    assert written.readframes(num_samples) == pcm

flac = encoder.to_tensor(format="flac")
assert flac.ndim == 1 and flac.dtype == torch.uint8
assert bytes(flac[:4].tolist()) == b"fLaC"
decoder = AudioDecoder(flac)
assert decoder.metadata.codec == "flac", decoder.metadata
assert decoder.metadata.num_channels == 2
data = decoder.get_all_samples()
assert data.sample_rate == sample_rate
torch.testing.assert_close(data.data, reference, atol=0, rtol=0)
assert os.environ.get("LD_LIBRARY_PATH") == library_path

print(
    "TORCHCODEC_OK",
    f"torch={torch.__version__}",
    f"torchaudio={torchaudio.__version__}",
    f"torchcodec={torchcodec.__version__}",
    f"ffmpeg={versions['ffmpeg_version']}",
    f"samples={num_samples}",
    "pcm_wav=ok flac=ok metadata=ok seek=ok paths=ok file_like=ok",
)
