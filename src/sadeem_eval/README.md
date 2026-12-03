# Sadeem baseline evaluation

## What this measures

- Whether a response is valid JSON matching `configs/output.schema.json`.
- Whether the final answer is present.
- Whether private chain-of-thought tags appear.
- A small set of lexical checks for benchmark-specific concepts and prohibited phrases.

It does **not** establish factual correctness, deep reasoning quality, or persona quality. Lexical checks are triage signals only; human review remains necessary.

## Benchmark

The 15 cases in `data/eval_benchmark.jsonl` cover arithmetic, planning, evidence discipline, Arabic/Egyptian Arabic, persona consistency, memory honesty, tool-use honesty, and Zero Budget constraints.

Keep this benchmark fixed and held out from training. Do not copy its reference answers into training data. If a case is revised, increment the benchmark version in the experiment report and record why.

## Prediction format

Create a JSONL file with one object per case. The `response` value contains the model's structured JSON response:

```json
{"id":"eval-001","response":"{\\"task_type\\":\\"reasoning\\",\\"persona\\":\\"neutral\\",\\"language\\":\\"ar-eg\\",\\"assumptions\\":[],\\"evidence\\":[],\\"verification\\":[],\\"uncertainty\\":[],\\"final_answer\\":\\"...\\"}"}
```

The evaluator also accepts `response` as a JSON object rather than a string.

## Run

```bash
python -m pip install -r requirements.txt
python src/sadeem_eval/evaluator.py --predictions data/predictions.example.jsonl --output reports/baseline.json
```

Exit code 0 means every case passed the deterministic checks; exit code 1 means at least one case failed; exit code 2 means an input/configuration error.

## Review protocol

After automated checks, two reviewers should independently score each response from 1–5 on:
1. factual discipline and uncertainty,
2. task completion and correctness,
3. persona fit without abuse or distortion,
4. Arabic fluency and dialect fit where applicable,
5. transparency about tools and memory.

Resolve disagreements and preserve reviewer notes. Do not use the automated pass rate as a substitute for this review.
