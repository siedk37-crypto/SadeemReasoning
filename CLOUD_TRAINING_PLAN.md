# Cloud Training Plan — staged & budget-gated

## السياسة
لا حجز GPU أو تشغيل instance مدفوع أو تدريب قبل موافقة صريحة على المزود والمنطقة ونوع GPU وسقف الإنفاق والمدة والإيقاف التلقائي والتخزين والحذف.

## المراحل
- C0: إعداد schema والتحقق من البيانات وbenchmark ومراجعة التراخيص وإزالة البيانات الحساسة.
- C1: GPU واحدة بعد الموافقة لقياس تحميل النموذج وVRAM وlatency وthroughput.
- C2: LoRA/QLoRA pilot صغير ومراجع، مع تسجيل الذاكرة والوقت والتكلفة ومقارنة baseline.
- C3: توسيع SFT فقط إذا اجتاز pilot، مع checkpointing وresume وتسجيل metadata.
- C4: DPO/GRPO اختياري ويتطلب preference data أو evaluator موثوقًا.

## GPU والذاكرة
لا تبدأ بـ4–8 H100. اختر GPU واحدة بعد حساب weights وoptimizer states وgradients وactivations وKV cache وtemporary buffers وfragmentation. LoRA لا يلغي تكلفة تحميل النموذج والـactivations.

## الإيقاف
إيقاف تلقائي عند تجاوز الميزانية أو الوقت أو التخزين، أو فشل تحميل النموذج/البيانات، أو instability متكرر، أو غياب التقدم.

## سجل تكلفة
```json
{
  "experiment_id": "sadeem-exp-0001",
  "provider": null,
  "region": null,
  "gpu": null,
  "gpu_count": 1,
  "hourly_rate": null,
  "max_budget": null,
  "max_runtime_hours": null,
  "actual_cost": null,
  "auto_shutdown": true,
  "approval_reference": null
}
```
لا تضع بيانات اعتماد أو مفاتيح API في المستودع.