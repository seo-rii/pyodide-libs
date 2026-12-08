"""Check PyAV's native MP4 codec and RGB conversion in the browser Worker."""

from pathlib import Path
import io

import av
import numpy as np


def decode_rgb(source):
    with av.open(source) as container:
        assert len(container.streams.video) == 1
        frames = list(container.decode(video=0))
        return [frame.pts for frame in frames], [
            frame.to_ndarray(format="rgb24") for frame in frames
        ]


def main():
    assert av.__version__ == "19.0.2+pyodide314.0.7.r1"
    assert av.library_versions["libavcodec"][0] == 62
    assert av.library_versions["libavutil"][0] == 60

    colors = ((220, 20, 25), (22, 205, 30), (20, 33, 215))
    encoded = io.BytesIO()
    with av.open(encoded, mode="w", format="mp4") as container:
        stream = container.add_stream("mpeg4", rate=6)
        stream.width = 32
        stream.height = 24
        stream.pix_fmt = "yuv420p"
        for pts, color in enumerate(colors):
            pixels = np.empty((24, 32, 3), dtype=np.uint8)
            pixels[...] = color
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = pts
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)

    payload = encoded.getvalue()
    assert payload[4:8] == b"ftyp"
    pts, decoded = decode_rgb(io.BytesIO(payload))
    assert len(decoded) == len(colors)
    assert pts[0] == 0 and pts[0] < pts[1] < pts[2]
    for frame, color in zip(decoded, colors, strict=True):
        assert frame.shape == (24, 32, 3)
        assert np.allclose(frame.mean(axis=(0, 1)), color, atol=9)

    video_path = Path("/tmp/pyav-smoke.mp4")
    try:
        video_path.write_bytes(payload)
        file_pts, file_frames = decode_rgb(str(video_path))
        assert file_pts == pts
        assert all(np.array_equal(a, b) for a, b in zip(decoded, file_frames, strict=True))
    finally:
        video_path.unlink(missing_ok=True)

    print(f"PYAV_OK {av.__version__} FFmpeg={av.ffmpeg_version_info} frames={len(decoded)}")


if __name__ == "__main__":
    main()
