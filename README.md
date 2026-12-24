# Viperfish benchmarks

The tests we use to measure the [Viperfish](https://viperfish.dev) models, with the scripts that run and score them, so anyone can see exactly what the numbers mean and check them on their own Mac.

## What is tested

| Suite | Tasks | A task passes when… |
|---|---|---|
| **SwiftUI** (`tasks/swiftui.json`) | 60 (24 easy, 24 medium, 12 hard) | the answer **type-checks** against the iOS Simulator SDK, target iOS 17. This checks that the code is valid SwiftUI, not that the view looks or behaves as asked. |
| **Plain Swift** (`tasks/swift.json`) | 33 (12 easy, 14 medium, 7 hard) | the answer compiles and every `precondition(...)` test in the task holds at run time. |
| **HumanEval** (`tasks/humaneval.json`) | 164 | OpenAI's official `check()` tests pass. This is a Python benchmark; we use it to see whether Swift training cost the model general coding skill. |

The Swift and SwiftUI tasks were written for this project. Each plain-Swift task ships with a reference solution, and only tasks whose reference passes its own tests were kept (33 of 40). The tasks were not taken from the training data, though classic problems like these also appear in public code.

How answers are produced (same for every model):
- one user message with the task prompt, through the model's own chat template
- greedy decoding (temperature 0), so a run is repeatable
- at most 900 new tokens for Swift and 450 for HumanEval
- reasoning models run with thinking turned off (`--no-thinking`)

The scorer takes the first ```` ```swift ```` / ```` ```python ```` block of each answer, or the whole answer if there is no block. Model-written code runs inside macOS `sandbox-exec`, with network access and writes outside a temporary folder denied.

## Results

| Model | SwiftUI | Plain Swift | HumanEval |
|---|---|---|---|
| Qwen2.5-Coder-1.5B-Instruct (base, MLX 4-bit) | 16/60 | 13/33 | 111/164 (67.7%) |
| **Viperfish Sunlight 1.5B** | **31/60** | 14/33 | 92/164 (56.1%) |
| Qwen3.5-4B (base, MLX 4-bit) | *running* | *running* | *running* |
| **Viperfish Twilight** | *running* | *running* | *running* |

More of Sunlight's SwiftUI answers compile than its base model's. It's about the same on plain Swift and clearly worse on Python. Every answer and per-task result is in `results/`.

## Take the quiz yourself

Every task can be tried by a person too, in your browser, checked by the same scorer the models get:

```sh
git clone https://github.com/viperdevAI/viperfish-bench && cd viperfish-bench
python3 quiz.py          # opens http://localhost:8765
```

Nothing to install but Python 3 (built into macOS with the Command Line Tools). Swift tasks need Xcode, and SwiftUI tasks also need its iOS platform; the Python tasks work anywhere. After each task you can see the hidden tests, a correct solution, and each model's answer. Your progress stays in your browser.

## Run the models yourself

You need a Mac with Apple Silicon, Python 3.10 or newer, and Xcode with the iOS platform installed (only for scoring the Swift suite). Expect roughly 30–90 minutes per suite on an 8 GB Mac.

```sh
git clone https://github.com/viperdevAI/viperfish-bench && cd viperfish-bench
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# generate answers (resumes if interrupted)
python scripts/generate.py viperdevAI/Viperfish-Sunlight-1.5B swift     answers/sunlight-swift.json
python scripts/generate.py viperdevAI/Viperfish-Sunlight-1.5B humaneval answers/sunlight-humaneval.json

# score them (after generation has finished: both at once can run an 8 GB Mac out of memory)
python scripts/score.py swift     answers/sunlight-swift.json
python scripts/score.py humaneval answers/sunlight-humaneval.json
```

`MODEL` can be any MLX model on Hugging Face or a local MLX folder. Add `--adapter PATH` for a LoRA adapter, `--no-thinking` for Qwen3/Qwen3.5-style reasoning models, and `--limit 5` for a quick try. Per-task results are saved as `answers/NAME.score.json`.

Greedy decoding is deterministic on one machine. Different MLX versions or chips can still change a few answers, so expect scores within a task or two of ours.

## License

Scripts and Swift tasks: Apache-2.0 (`LICENSE`). HumanEval: MIT, © OpenAI (`HUMANEVAL_LICENSE`).
