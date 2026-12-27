"""Measure the same Windows Delta outputs with pinned public tokenizers."""
import ast
import csv
import hashlib
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen

import sentencepiece
import tiktoken
from tiktoken.load import load_tiktoken_bpe
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "target/model-test"
DELTA = ROOT / "plugins/delta-read/delta-read.exe"
KIMI = "https://huggingface.co/moonshotai/Kimi-K2.5/resolve/94b44e57fb4797fde1c1872bed70aef3c93a07f6/"
GEMMA = "https://raw.githubusercontent.com/google/gemma_pytorch/014acb7ac4563a5f77c76d7ff98f31b568c16508/tokenizer/gemma3_cleaned_262144_v2.spiece.model"
REVISIONS = {
    "MiniMaxAI/MiniMax-M2.5": "36f171c15db66576b4b40a4011eb77fe9ac770c2",
    "MiniMaxAI/MiniMax-M3-MXFP8": "d2be410f483297907301ec94fdf0ca5385f9b169",
    "Qwen/Qwen3-32B": "9216db5781bf21249d130ec9da846c4624c16137",
    "Qwen/Qwen3-Coder-30B-A3B-Instruct": "b2cff646eb4bb1d68355c01b18ae02e7cf42d120",
    "Qwen/Qwen3-Coder-Next": "a7fbcb5c0e12d62a448eaa0e260346bf5dcc0feb",
    "Qwen/Qwen3.5-27B": "81a287ca484a5e71148f5beb7f367bb5286d70f9",
    "Qwen/Qwen3.6-35B-A3B": "345d467b117d1fd5eda9b879a5988de9ae5f47a7",
    "deepseek-ai/DeepSeek-R1": "56d4cbbb4d29f4355bab4b9a39ccb717a14ad5ad",
    "deepseek-ai/DeepSeek-V3": "e815299b0bcbac849fa540c768ef21845365c9eb",
    "deepseek-ai/DeepSeek-V3.2": "a7e62ac04ecb2c0a54d736dc46601c5606cf10a6",
    "deepseek-ai/DeepSeek-V4-Pro": "b5968e9190ef611bbf34a7229255be88a0e937c1",
    "deepseek-ai/DeepSeek-V4.1-Flash": "314113f8a7dadb388215396ba5fbee2c610a04d6",
    "google/gemma-4-E4B-it": "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c",
    "mistralai/Devstral-Small-2-24B-Instruct-2512": "d9ff3a2e073c5593f4d4fef4513eb067e862839f",
    "openai/gpt-oss-120b": "b5c939de8f754692c1647ca79fbf85e8c1e70f8a",
    "zai-org/GLM-4.7": "602d01efcdd332c5238ca4bcede555defbe83eb7",
    "zai-org/GLM-5": "c183ef8c61faee82855eca1ed9bb3a9a7ce3b0b2",
    "zai-org/GLM-5.1": "26e1bd6e011feb778d25ae34b09b07074139d92d",
    "zai-org/GLM-5.2": "cf457fa734ab149ffef225f80893eb38c6ff5cdc",
}


def local(name, url):
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(exist_ok=True, parents=True)
        with urlopen(url, timeout=90) as response:
            data = response.read()
        path.write_bytes(data)
    return path


def encoders():
    yield "o200k_base", tiktoken.get_encoding("o200k_base").encode_ordinary
    model = local("gemma3.model", GEMMA)
    if hashlib.sha256(model.read_bytes()).hexdigest() != "1299c11d7cf632ef3b4e11937501358ada021bbdf7c47638d13c0ee982f2e79c":
        raise ValueError("Unexpected Gemma 3 vocabulary")
    yield "Gemini 2.5 Pro / Flash", sentencepiece.SentencePieceProcessor(model_file=str(model)).encode

    # Parse the official Kimi regex as data without importing remote Python code.
    rules = local("tokenization_kimi.py", KIMI + "tokenization_kimi.py")
    tree = ast.parse(rules.read_text(encoding="utf8"))
    pattern = next(node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   and getattr(node.targets[0], "id", "") == "pat_str")
    vocab = local("tiktoken.model", KIMI + "tiktoken.model")
    kimi = tiktoken.Encoding(name="kimi", pat_str="|".join(ast.literal_eval(pattern.args[0])),
                             mergeable_ranks=load_tiktoken_bpe(str(vocab)), special_tokens={})
    yield "Kimi K2.5", kimi.encode_ordinary
    for repo, revision in REVISIONS.items():
        name = repo.split("/")[1]
        path = local(name + ".json", f"https://huggingface.co/{repo}/resolve/{revision}/tokenizer.json")
        tokenizer = Tokenizer.from_file(str(path))
        if name == "gemma-4-E4B-it":
            name = "Gemini 3.5 Flash / 3.1 Pro Preview"
        yield name, lambda text, tok=tokenizer: tok.encode(text, add_special_tokens=False).ids


def fixtures():
    base = (ROOT / "src/main.rs").read_text(encoding="utf8")
    changed = base.replace("8192", "4096", 1)
    yield "first.rs", [base]
    yield "edits.rs", [base, base, changed, changed, base]
    yield "every.rs", [base.replace("8192", str(8192 + i), 1) for i in range(5)]
    yield "spread.rs", [base, base.replace("mod cache;", "mod cache; // updated").replace("Ok(())", "Ok(()) // done")]
    chinese = "".join(f'阈值[{i}] = {i}  # 第{i}组数据的筛选标准\n' for i in range(60))
    yield "chinese.py", [chinese.replace("[30] = 30", f"[30] = {i}") for i in range(30, 35)]
    yield "retry.log", ["WARNING: retrying worker 3\n" * 100 + "ERROR: worker 4 failed\n"]
    yield "mixed.log", ["".join("WARN 连接超时，正在重试\n" * 5 + f"INFO 第{i}批完成\n" for i in range(20))]
    yield "unique.log", ["".join(f"INFO task {i} complete\n" for i in range(100))]


def capture():
    with tempfile.TemporaryDirectory() as folder:
        for index, (name, versions) in enumerate(fixtures()):
            results = []
            for version in versions:
                (Path(folder) / name).write_bytes(version.encode())
                raw = subprocess.check_output([DELTA, "read", f"{index:032x}", name], cwd=folder)
                results.append(raw.decode("utf8"))
            yield name, versions, results


def main():
    samples = list(capture())
    rows = []
    for model, encode in encoders():
        for case, original, compact in samples:
            before = sum(len(encode(text)) for text in original)
            after = sum(len(encode(text)) for text in compact)
            rows.append([model, case, before, after, f"{100 * (before-after) / before:.1f}"])
    with (ROOT / "model-results.csv").open("w", newline="", encoding="utf8") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["tokenizer", "case", "original", "delta", "saved_percent"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
