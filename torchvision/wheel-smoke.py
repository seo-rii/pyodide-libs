import io
from importlib.metadata import version
import os

import torch

previous_linker_path = os.environ.get("LD_LIBRARY_PATH")
import torchvision
assert os.environ.get("LD_LIBRARY_PATH") == previous_linker_path
assert torchvision.extension._has_ops()
assert version("torchvision") == torchvision.__version__
from torchvision import datasets, io as vision_io, ops, transforms
from PIL import Image

boxes = torch.tensor([[0., 0., 4., 4.], [1., 1., 4., 4.], [8., 8., 10., 10.]])
scores = torch.tensor([0.95, 0.90, 0.70])
assert ops.nms(boxes, scores, 0.5).tolist() == [0, 2]
x = torch.arange(25, dtype=torch.float32).view(1, 1, 5, 5)
roi_boxes = [torch.tensor([[0., 0., 4., 4.]])]
assert ops.roi_align(x, roi_boxes, (2, 2)).tolist() == [[[[6., 8.], [16., 18.]]]]
assert ops.roi_pool(x, roi_boxes, (2, 2)).tolist() == [[[[12., 14.], [22., 24.]]]]
z = torch.ones((1, 1, 4, 4))
offsets = torch.zeros((1, 2, 4, 4))
assert torch.all(ops.deform_conv2d(z, offsets, torch.ones(1, 1, 1, 1)) == z)
picture = Image.new("RGB", (4, 4), (220, 80, 40))
transformed = transforms.Compose([transforms.Resize((2, 2)), transforms.ToTensor()])(picture)
assert list(transformed.shape) == [3, 2, 2]
assert torch.allclose(transformed[:,0,0], torch.tensor([220,80,40])/255.0)
model = torchvision.models.resnet18(weights=None).eval()
with torch.no_grad():
    assert tuple(model(torch.zeros(1, 3, 32, 32)).shape) == (1, 1000)
print('TorchVision', torchvision.__version__, 'torch', torch.__version__, 'NMS, ROI align/pool, deform conv, Pillow transforms, ResNet18')
if not ops_only:
    assert vision_io.image._has_image_ops()
    exact = transforms.PILToTensor()(picture)
    for fmt in ("PNG","JPEG","GIF","WEBP"):
        output = io.BytesIO()
        picture.save(output, format=fmt)
        encoded = torch.tensor(list(output.getvalue()), dtype=torch.uint8)
        decoded = vision_io.decode_image(encoded, mode=vision_io.ImageReadMode.RGB)
        if fmt == "GIF":
            assert decoded.ndim in (3, 4)
            if decoded.ndim == 4:
                decoded = decoded[0]
        assert decoded.shape == exact.shape, (fmt, decoded.shape)
        difference = (decoded.to(torch.int16) - exact.to(torch.int16)).abs().max().item()
        assert difference <= (5 if fmt in ("JPEG","WEBP") else 0), (fmt,difference)
        print(fmt, "decoded", tuple(decoded.shape), difference)
    assert torch.equal(vision_io.decode_png(vision_io.encode_png(exact)), exact)
    assert (vision_io.decode_jpeg(vision_io.encode_jpeg(exact, quality=95)).to(torch.int16) - exact.to(torch.int16)).abs().max().item() <= 3
    for decode in (vision_io.decode_png, vision_io.decode_jpeg):
        try:
            decode(torch.tensor([1, 2, 3], dtype=torch.uint8))
        except RuntimeError:
            pass
        else:
            raise AssertionError(decode.__name__)
    print("PNG/JPEG encode/decode and invalid image errors passed")
"torchvision-ok"
