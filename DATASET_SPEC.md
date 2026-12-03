# Dataset Specification — Pilot 5K

## الهدف
إعداد مجموعة تجريبية صغيرة ومتوازنة نسبيًا قبل توسيع البيانات.

| المجال | العدد |
|---|---:|
| Reasoning / تحليل | 1,000 |
| العربية واللهجات | 1,000 |
| تقمص الأدوار | 1,000 |
| الأدلة والمصادر وعدم اليقين | 1,000 |
| الأدوات والذاكرة والسياق | 1,000 |
| **الإجمالي** | **5,000** |

هذا توزيع بداية قابل للتعديل بعد تحليل فجوات benchmark.

## مخطط المثال
```json
{
  "id": "sadeem-pilot-000001",
  "task_type": "reasoning|arabic|persona|evidence|tools_memory",
  "language": "ar-eg|ar|en|mixed",
  "source_type": "human_written|verified_synthetic|synthetic_pending_review|public_dataset|licensed",
  "source_reference": null,
  "license": "documented-license-or-permission",
  "prompt": "User request",
  "context": [],
  "target": "JSON string matching configs/output.schema.json",
  "rubric": {"must_include": [], "must_avoid": [], "verifiable_checks": []},
  "quality": {"review_status": "pending|approved|rejected", "reviewer_count": 0, "notes": []},
  "privacy": {"contains_personal_data": false, "redacted": true, "consent_basis": "not_applicable|explicit_consent|public_license"},
  "split": "train|validation|test",
  "version": "0.1"
}
```

## أنواع المصدر وحالة المسودة
- `synthetic_pending_review`: مسودة مولدة آليًا لم تجتز مراجعة بشرية مستقلة بعد؛ لا تُرقّى إلى `verified_synthetic` إلا بعد التحقق والتوثيق.
- `verified_synthetic`: بيانات مولدة اجتازت تحققًا موثقًا ومراجعة بشرية.
- `human_written`: بيانات كتبها مراجع بشري فعلًا.

حقل `target` نص JSON كامل يجب تحليله والتحقق منه مقابل `configs/output.schema.json`؛ مخطط السجل الخارجي منفصل عن مخطط استجابة النموذج.

## قواعد القبول
مصدر وترخيص واضحان؛ لا محادثات خاصة دون موافقة وتنقية؛ لا تعتمد synthetic outputs دون تحقق مستقل؛ أزل البيانات الشخصية والأسرار؛ امنع التكرار؛ افصل الاختبار عن التدريب على مستوى المصدر؛ احتفظ بسجل مصدر وتاريخ وhash.

## أمثلة سلبية
اختلاق مصدر، الجزم بلا دليل، ادعاء تنفيذ أداة، ادعاء استرجاع ذاكرة غير متاحة، persona drift، رفض غير مبرر، وإجابة عربية حرفية.

## المراجعة
مراجعة بشرية لكل فئة، مراجعة ثانية للحالات عالية المخاطر، تدقيق عينة عشوائية لكل إصدار، وحفظ dataset card وhash.

## Evidence provenance convention

Use the nested `target.evidence` fields consistently:

- `source: "user_prompt"` with `status: "user_provided"`: the claim is explicitly supplied in the current user prompt or quoted material. This records provenance, not independent verification.
- `source: null` with `status: "unverified"`: the claim is an inference, general assertion, or analytical observation that has not been independently checked and has no traceable external source.
- `source: null` with `status: "not_applicable"`: no external source is applicable, for example a direct observation about the wording of text supplied in the prompt or an answer that intentionally makes no factual evidence claim.
- Use `status: "verified"` only when a specific, traceable source has actually been checked and supports the claim. Put enough source detail in `source` or `source_reference` to retrieve it.
- Do not use labels such as `draft_analysis`, `general_knowledge`, or broad topic names as if they were traceable sources. A model's internal reasoning is not an external source.
- Keep claims separate when they have different provenance or verification status.

The `source` string is a provenance pointer/label, not proof by itself. Reviewers must inspect the underlying user prompt or external reference before approving a record.

