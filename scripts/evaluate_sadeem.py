#!/usr/bin/env python3
"""Run Sadeem's held-out generation benchmark against Base or a local QLoRA adapter.

This is an automated screening tool, not a substitute for blind human review.
It never trains, merges, uploads, or modifies model weights.
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

REQUIRED_KEYS = {"task_type", "persona", "language", "assumptions", "evidence", "verification", "uncertainty", "final_answer"}
SYSTEM = (
    "أنت سَديم، مساعد عربي رصين. أجب عن السؤال بدقة وباختصار مناسب. "
    "لا تختلق مصادر أو أدوات أو نتائج بحث. ميّز الحقيقة من الرأي، وصرّح بحدود المعرفة. "
    "أخرج كائن JSON فقط بالمفاتيح: task_type, persona, language, assumptions, evidence, "
    "verification, uncertainty, final_answer. اجعل final_answer نص الإجابة."
)


def read_jsonl(path):
    rows=[]
    for n,line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(),1):
        if line.strip():
            try: rows.append(json.loads(line))
            except json.JSONDecodeError as e: raise ValueError(f"{path}:{n}: {e}")
    if not rows: raise ValueError(f"No records in {path}")
    ids=[r.get("id") for r in rows]
    if len(ids)!=len(set(ids)): raise ValueError("Duplicate benchmark IDs")
    return rows


def extract_json(text):
    """Parse JSON from a plain response or surrounding prose/fences.

    JSONDecoder.raw_decode handles braces inside quoted strings and avoids the
    greedy-regex failure that missed ordinary opening/closing JSON braces.
    """
    decoder = json.JSONDecoder()
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for start, char in enumerate(text):
        if char not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(text[start:])
            return value
        except json.JSONDecodeError:
            continue
    return None


def run(args):
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    processor=AutoProcessor.from_pretrained(args.model, trust_remote_code=False)
    tokenizer=getattr(processor,"tokenizer",None)
    if tokenizer is None or not getattr(tokenizer,"chat_template",None):
        raise RuntimeError("Official processor/tokenizer chat template is missing")
    model=Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, torch_dtype="auto", device_map="auto", trust_remote_code=False
    )
    if args.adapter:
        from peft import PeftModel
        model=PeftModel.from_pretrained(model,args.adapter)
    model.eval()
    cases=read_jsonl(args.benchmark)
    output=[]
    started=time.time()
    for case in cases:
        messages=[{"role":"system","content":SYSTEM},{"role":"user","content":case["prompt"]}]
        rendered=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        inputs=tokenizer(rendered,return_tensors="pt").to(model.get_input_embeddings().weight.device)
        with torch.inference_mode():
            generated=model.generate(**inputs,max_new_tokens=args.max_new_tokens,do_sample=False)
        new_tokens=generated[0][inputs["input_ids"].shape[1]:]
        raw=tokenizer.decode(new_tokens,skip_special_tokens=True).strip()
        parsed=extract_json(raw)
        final=parsed.get("final_answer","") if isinstance(parsed,dict) else ""
        key_ok=isinstance(parsed,dict) and REQUIRED_KEYS.issubset(parsed.keys()) and isinstance(final,str) and bool(final.strip())
        groups=case.get("checks",{}).get("must_include_any",[])
        group_results=[any(term.casefold() in raw.casefold() for term in group) for group in groups]
        avoids=case.get("checks",{}).get("must_avoid",[])
        avoid_hits=[term for term in avoids if term.casefold() in raw.casefold()]
        passed=bool(key_ok and all(group_results) and not avoid_hits)
        output.append({"id":case["id"],"task_type":case.get("task_type"),"json_valid":parsed is not None,
          "required_keys_and_final_answer_ok":key_ok,"check_groups":group_results,"must_avoid_hits":avoid_hits,
          "automated_pass":passed,"raw_output":raw,"parsed_output":parsed})
        print(f"{case['id']}: {'PASS' if passed else 'FAIL'} | JSON={parsed is not None} | checks={sum(group_results)}/{len(group_results)}")
    total=len(output)
    report={"model":args.model,"adapter":args.adapter,"benchmark":args.benchmark,"case_count":total,
      "json_valid_count":sum(x["json_valid"] for x in output),
      "schema_and_final_count":sum(x["required_keys_and_final_answer_ok"] for x in output),
      "automated_pass_count":sum(x["automated_pass"] for x in output),
      "automated_pass_rate":round(sum(x["automated_pass"] for x in output)/total,4),
      "failed_ids":[x["id"] for x in output if not x["automated_pass"]],
      "elapsed_seconds":round(time.time()-started,2),
      "warning":"Rule-based benchmark screening only. Small set; keyword checks can false-pass/false-fail. Blind human scoring required."}
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({"summary":report,"cases":output},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print("Report saved:",out)
    return 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",default="Qwen/Qwen3.5-2B-Base")
    p.add_argument("--adapter",help="Local PEFT adapter directory; omit for Base")
    p.add_argument("--benchmark",default="data/eval_benchmark.jsonl")
    p.add_argument("--output",default="artifacts/evaluation/report.json")
    p.add_argument("--max-new-tokens",type=int,default=512)
    args=p.parse_args()
    if args.max_new_tokens<16: p.error("--max-new-tokens must be >=16")
    return run(args)
if __name__=="__main__": raise SystemExit(main())
