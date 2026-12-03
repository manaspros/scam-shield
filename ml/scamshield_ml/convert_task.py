"""Merge LoRA -> HF checkpoint -> int4 LiteRT .tflite -> MediaPipe .task (the pipeline that built ScamShield LLM v2).

The three steps need three Python environments, because their pins conflict:

    ml/.venv          training env: torch + transformers + peft                (step 1, merge)
    ml/.venv-convert  litert-torch==0.10.0, tensorflow-cpu, torch CPU          (step 2, convert)
    ml/.venv-bundle   mediapipe==0.10.21 (the last wheel that ships the genai bundler; 1.x dropped it)  (step 3)

    python -m scamshield_ml.convert_task --adapter-dir out/lora/gemma3-1b-e2 --work-dir out/convert-e2 \
        --output out/scamshield-gemma3-1b-ft-v2.task            # add --dry-run to print the commands

Runtime: the .task only decodes correctly on com.google.mediapipe:tasks-genai >= 0.10.35 (0.10.24 emits one
repeated token). Keep "-ft" in the file name: the app keys the short prompt (GemmaPrompt.SHORT_HEADER) on it.
After building, put the file's sha256 in ModelCatalog (Kotlin) and kFallbackCatalog (Dart).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import yaml

ML = Path(__file__).resolve().parents[1]
CFG = ML / "configs" / "lora.yaml"
PY_TRAIN = ML / ".venv" / "bin" / "python"
PY_CONVERT = ML / ".venv-convert" / "bin" / "python"
PY_BUNDLE = ML / ".venv-bundle" / "bin" / "python"
CONVERTER_MODULE = "litert_torch.generative.examples.gemma3.convert_gemma3_to_tflite"
QUANTIZE = "dynamic_int4_block32"
KV_LEN = 2048  # few-shot prompt (~960 tokens) + answer must fit; the short prompt is ~70
PREFIX = "scamshield_gemma3_1b_ft"

MERGE_PY = """
import sys, torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
base_id, adapter, out = sys.argv[1:4]
base = AutoModelForCausalLM.from_pretrained(base_id, dtype=torch.float32)
PeftModel.from_pretrained(base, adapter).merge_and_unload().save_pretrained(out, safe_serialization=True)
AutoTokenizer.from_pretrained(base_id).save_pretrained(out)  # tokenizer.model is what the bundler needs
"""

BUNDLE_PY = """
import sys
from mediapipe.tasks.python.genai import bundler
tflite, tok, out = sys.argv[1:4]
# No prompt prefix/suffix: the app sends the full Gemma chat turn itself (GemmaPrompt), same as training.
bundler.create_bundle(bundler.BundleConfig(tflite_model=tflite, tokenizer_model=tok, start_token="<bos>",
                                           stop_tokens=["<eos>", "<end_of_turn>"], output_filename=out))
"""


def plan(adapter_dir: Path, work_dir: Path, output: Path) -> list[list[str]]:
    base = yaml.safe_load(CFG.read_text())["base_model"]
    merged = work_dir / "merged"
    tflite = work_dir / f"{PREFIX}_q4_block32_ekv{KV_LEN}.tflite"
    return [
        [str(PY_TRAIN), "-c", MERGE_PY, base, str(adapter_dir), str(merged)],
        [str(PY_CONVERT), "-m", CONVERTER_MODULE, f"--checkpoint_path={merged}", f"--output_path={work_dir}",
         f"--output_name_prefix={PREFIX}", f"--quantize={QUANTIZE}", f"--kv_cache_max_len={KV_LEN}",
         "--mask_as_input=True", "--transpose_kv_cache=False"],
        [str(PY_BUNDLE), "-c", BUNDLE_PY, str(tflite), str(merged / "tokenizer.model"), str(output)],
    ]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adapter-dir", type=Path, default=Path("out/lora/gemma3-1b-e2"))
    ap.add_argument("--work-dir", type=Path, default=Path("out/convert"))
    ap.add_argument("--output", type=Path, default=Path("out/scamshield-gemma3-1b-ft-v2.task"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if "ft" not in args.output.stem.replace("_", "-").split("-"):
        ap.error("keep '-ft' in the output name: the app picks the fine-tuned prompt by it")

    steps = plan(args.adapter_dir, args.work_dir, args.output)
    if args.dry_run:
        print(json.dumps(steps, indent=2))
        return
    args.work_dir.mkdir(parents=True, exist_ok=True)
    for cmd in steps:
        subprocess.run(cmd, check=True)
    print(f"{args.output}  {args.output.stat().st_size} bytes  sha256 {sha256(args.output)}")


if __name__ == "__main__":
    main()
