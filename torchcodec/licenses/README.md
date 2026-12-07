# Third-party license notices

[TorchCodec-LICENSE](TorchCodec-LICENSE) is the BSD 3-Clause license from
[TorchCodec 1.0.0](https://github.com/meta-pytorch/torchcodec/blob/6902b223f2f08b8af41a7f65b9f7a8b15d634234/LICENSE).
The [Python loading patch](../pyodide-loader.patch) changes how the copied
upstream package finds the native side modules inside Pyodide.

[PyTorch's license](../../torchvision/licenses/PyTorch-LICENSE) covers the
PyTorch headers used by the native extensions. The same Emscripten header
patch is shared with the [TorchAudio port](../../torchaudio/torch-headers.patch).

[FFmpeg-COPYING.LGPLv2.1](FFmpeg-COPYING.LGPLv2.1) is included verbatim from the
[FFmpeg 7.1.6 source archive](https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz).
[FFmpeg's licensing notes](https://ffmpeg.org/legal.html) describe the GNU
LGPL 2.1-or-later configuration. The separate Wasm library is built with
[these flags](../build-ffmpeg.sh) from the source archive included with the
wheel release.
