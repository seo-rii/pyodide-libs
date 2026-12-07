"""Exercise the native Tokenizers extension in a fresh offline worker."""

from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import tokenizers
from tokenizers import Regex, Tokenizer, decoders, models, normalizers, pre_tokenizers, trainers


assert sys.platform == "emscripten"
assert sys.version_info[:3] == (3, 14, 2)
assert tokenizers.__version__ == "0.22.2+pyodide314.0.7.r1"
assert tokenizers.tokenizers.__file__.endswith(".so")
assert find_spec("huggingface_hub") is None
assert find_spec("numpy") is None

wordpiece = Tokenizer(models.WordPiece({"[UNK]": 0, "hello": 1, "world": 2, "한글": 3}))
wordpiece.normalizer = normalizers.Lowercase()
wordpiece.pre_tokenizer = pre_tokenizers.Whitespace()
encoded = wordpiece.encode("HELLO 한글")
assert encoded.ids == [1, 3]
assert encoded.offsets == [(0, 5), (6, 8)]
sequences = ["world hello", "한글 world"]
assert [result.ids for result in wordpiece.encode_batch(sequences)] == [[2, 1], [3, 2]]
assert [result.ids for result in wordpiece.encode_batch_fast(sequences)] == [[2, 1], [3, 2]]
assert wordpiece.decode_batch([[1, 3], [3, 2]]) == ["hello 한글", "한글 world"]

regex = pre_tokenizers.Split(Regex(r"(?<=a)b"), behavior="isolated")
assert regex.pre_tokenize_str("abc") == [("a", (0, 1)), ("b", (1, 2)), ("c", (2, 3))]

bpe = Tokenizer(models.BPE(unk_token="[UNK]"))
bpe.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
bpe.decoder = decoders.ByteLevel()
sentences = ["hello world", "hello 한글", "café world", "hello café"] * 4
bpe.train_from_iterator(
    sentences, trainers.BpeTrainer(vocab_size=55, show_progress=False, special_tokens=["[UNK]"])
)
ids = bpe.encode("hello 한글").ids
assert ids and 0 not in ids
assert bpe.decode(ids) == "hello 한글"
with TemporaryDirectory() as directory:
    path = Path(directory) / "tokenizer.json"
    bpe.save(str(path))
    restored = Tokenizer.from_file(str(path))
    assert restored.encode("hello 한글").ids == ids
    assert restored.decode(ids) == "hello 한글"

print(f"TOKENIZERS_OK version={tokenizers.__version__} wordpiece=ok batch=ok regex=ok bpe=ok json=ok")
