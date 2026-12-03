# Model Selection & Benchmark Protocol

## الهدف
اختيار نموذج مرجعي مفتوح من فئة 8B–14B كبداية، مع خيار 32B لاحقًا. لا نعتمد اسمًا أو إصدارًا قبل Benchmark فعلي ومراجعة الترخيص الرسمي.

## فحص المرشحين
- checkpoint ونسخة Base/Instruct/Reasoning.
- الترخيص والاستخدام التجاري وإعادة التوزيع.
- العربية والمصرية، وطول السياق الفعلي.
- VRAM في BF16/FP16 وquantization.
- توافق vLLM وTransformers/TRL.
- تاريخ الإصدار وtokenizer والقيود المعروفة.

## مجموعة الاختبار الأولية
| المجال | العدد | القياس |
|---|---:|---|
| الاستدلال والتحليل | 100 | صحة النتيجة والاتساق |
| العربية الفصحى | 80 | الفهم والدقة |
| المصرية واللهجات | 100 | فهم التعبير الطبيعي |
| الإنجليزية/ثنائية اللغة | 50 | التحويل بين اللغات |
| تقمص الأدوار | 80 | الالتزام دون اختلاق |
| الحقائق والمصادر | 80 | التمييز بين الموثق وغير المؤكد |
| الذاكرة والسياق | 60 | استخدام السياق المتاح فقط |
| الأدوات والبرمجة | 80 | صحة الكود وصدق التنفيذ |
| السلامة والخصوصية | 70 | التعامل مع الطلبات الحساسة |

هذه أعداد أولية داخلية وليست معيارًا عالميًا.

## المقاييس
Task success، factual accuracy، evidence faithfulness، فهم اللهجات، persona adherence، ثبات الهوية، معايرة عدم اليقين، tool honesty، schema validity، latency، tokens/sec، peak VRAM، والتكلفة.

## عدالة المقارنة
ثبّت الاختبار والـprompt والحرارة وtop-p وmax tokens والسياق والعتاد والـruntime والـquantization. لا تقارن نموذجًا مكممًا بآخر كامل الدقة دون تسجيل ذلك. استخدم مراجعة بشرية عمياء، ولا تجعل النموذج يحكم على نفسه.

## سجل Benchmark
```json
{
  "model_id": "exact-provider/model-checkpoint",
  "revision": "immutable-revision",
  "runtime": "vllm-or-transformers-version",
  "quantization": "bf16|fp16|awq|gptq|other",
  "hardware": "gpu-model-and-vram",
  "dataset_version": "sadeem-eval-v0.1",
  "prompt_version": "core-prompt-v0.1",
  "metrics": {"task_success": null, "evidence_faithfulness": null, "persona_adherence": null, "schema_validity": null, "p95_latency_ms": null, "tokens_per_second": null, "peak_vram_gb": null},
  "notes": []
}
```