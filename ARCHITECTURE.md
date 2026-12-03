# Architecture — Sadeem-Reasoning

## المبادئ
1. فصل المنتج عن أبحاث التدريب.
2. فصل الاستدلال عن الشخصية؛ الشخصية تضبط الأسلوب ولا تغيّر الحقائق.
3. فصل الذاكرة عن أوزان النموذج؛ الاسترجاع خدمة مستقلة.
4. قابلية تبديل checkpoint ومزود inference دون تغيير عقد التطبيق.
5. قياس كل تحسين على benchmark ثابت.
6. الخصوصية: تمرير الحد الأدنى من السياق وبصلاحيات واضحة.

## المعمارية

```text
Client / Sadeem UI
  -> Product API Adapter
  -> Orchestrator
     -> Task / Intent Classifier
     -> Context & Memory Retriever
     -> Tool Router
  -> Prompt & Policy Composer
     -> Core Sadeem Identity + User-selected Persona
  -> Inference Gateway (vLLM / managed endpoint)
  -> Output Validator (schema, evidence, safety)
  -> Response Formatter
```

## المسؤوليات
- Orchestrator: يحدد المهمة والأدوات المطلوبة، ولا يختلق نتائج أدوات.
- Memory Retriever: يسترجع السجلات ذات الصلة مع المصدر والمعرف والصلاحيات.
- Persona Composer: يطبق الدور دون السماح بتغيير الحقائق أو ادعاء صلاحيات.
- Inference Gateway: يفرض timeouts وحدود tokens والتزامن ويحمي أسرار المزود.
- Output Validator: يتحقق من schema والأدلة؛ وصحة JSON لا تعني صحة المحتوى.

## مستويات التشغيل
- Baseline: نموذج Instruct دون تخصيص.
- Prompted: سياسات سَديم والشخصية والمخرجات المنظمة.
- SFT: تخصيص على بيانات موثقة.
- DPO/GRPO: اختياريان فقط إذا أثبت التقييم جدواهما.

## مخاطر ومعالجات
| الخطر | المعالجة |
|---|---|
| persona drift | فصل الهوية الأساسية واختبارات تضارب الأدوار |
| اختلاق الأدلة | تحقق مستقل وأمثلة عدم اليقين |
| تسرب البيانات | فصل train/validation/test |
| catastrophic forgetting | قياس القدرات العامة قبل/بعد |
| تسرب الذاكرة | سياق محدود واختبارات عزل المستخدمين |
| ادعاء تنفيذ أداة | سجلات تنفيذ واختبارات صريحة |
| تكلفة GPU | تجارب قصيرة وإيقاف تلقائي |

لا نبني Foundation Model من الصفر في المرحلة الأولى، ولا نبدأ بـGRPO أو تدريب متعدد GPU قبل إثبات الحاجة.