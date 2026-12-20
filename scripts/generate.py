"""Generate answers for a benchmark with a local MLX model (greedy decoding).

usage: python scripts/generate.py MODEL SUITE OUT.json [--adapter PATH] [--no-thinking] [--limit N]

  MODEL   a Hugging Face repo id (e.g. viperdevAI/Viperfish-Sunlight-1.5B) or a local MLX model folder
  SUITE   swift      (60 SwiftUI + 33 plain-Swift tasks)
          humaneval  (164 Python tasks)
  OUT     answers are saved after every task; rerunning resumes where it stopped

--no-thinking  pass enable_thinking=False to the chat template (Qwen3 / Qwen3.5 style reasoning models)
"""
import argparse, json, os
import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = os.path.join(HERE, "..", "tasks")
HE_PREFIX = ("Complete the following Python function. Reply with the complete function "
             "in a single ```python code block and nothing else.\n\n")
STOPS = ("<|im_end|>", "<|endoftext|>")


def load_items(suite):
    if suite == "swift":
        tasks = json.load(open(os.path.join(TASKS, "swiftui.json"))) + json.load(open(os.path.join(TASKS, "swift.json")))
        return [(t["id"], t["prompt"]) for t in tasks], 900
    if suite == "humaneval":
        he = json.load(open(os.path.join(TASKS, "humaneval.json")))
        return [(h["task_id"], HE_PREFIX + h["prompt"]) for h in he], 450
    raise SystemExit("SUITE must be swift or humaneval")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"); ap.add_argument("suite"); ap.add_argument("out")
    ap.add_argument("--adapter"); ap.add_argument("--no-thinking", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()

    mx.set_cache_limit(256 * 1024 * 1024)  # keeps memory steady on 8 GB Macs
    items, max_tokens = load_items(a.suite)
    if a.limit:
        items = items[:a.limit]
    res = json.load(open(a.out)) if os.path.exists(a.out) else {}
    model, tok = load(a.model, adapter_path=a.adapter)
    kw = {"enable_thinking": False} if a.no_thinking else {}
    sampler = make_sampler(temp=0.0)
    for i, (tid, prompt) in enumerate(items):
        if tid in res:
            continue
        text = tok.apply_chat_template([{"role": "user", "content": prompt}],
                                       add_generation_prompt=True, tokenize=False, **kw)
        buf = ""
        for r in stream_generate(model, tok, prompt=text, max_tokens=max_tokens, sampler=sampler):
            buf += r.text
            if any(s in buf for s in STOPS):
                break
        for s in STOPS:
            buf = buf.split(s)[0]
        res[tid] = buf
        json.dump(res, open(a.out, "w"), indent=1)
        print(f"{a.suite} {i + 1}/{len(items)} {tid}", flush=True)


if __name__ == "__main__":
    main()
