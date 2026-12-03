# Product Integration Contract

## الوضع الحالي المعروف
عقد Chat Engine في تطبيق سَديم يقبل `systemPrompt` اختياريًا و`messages` حتى 30 رسالة بأدوار `user` أو `assistant`، وآخر رسالة user، و`maxTokens` و`routeHint` ضمن حدود الخادم.

الحدود التي تمت مراجعتها وقت إعداد الوثيقة: 12,000 حرف لكل رسالة، 48,000 حرف إجمالي، 12,000 حرف لـsystem prompt، و4096 token كحد إخراج أقصى (1400 افتراضيًا). أعد التحقق عند التكامل لأن الكود قد يتغير.

## قيود
- لا تفترض أن `/api/chat` مفعّل في الإنتاج أو أن الواجهة تستخدمه.
- لا تفترض أن Chat Engine يسترجع local memory.
- لا ترسل مفاتيح المزود إلى المتصفح.
- لا تغيّر localStorage/IndexedDB schemas في مشروع النموذج.
- لا ترسل كل الذاكرة؛ استخدم Context Pack محدودًا ومصرحًا.

## عقد داخلي مقترح
```json
{
  "request_id": "uuid",
  "model": {"id": "exact-model-id", "revision": "immutable-revision"},
  "messages": [{"role": "user", "content": "طلب المستخدم"}],
  "context": {"memory_items": [], "retrieved_sources": []},
  "persona": {"id": "researcher", "version": "1"},
  "output": {"format": "json", "schema_version": "0.1"},
  "limits": {"max_output_tokens": 1200, "timeout_ms": 25000}
}
```
لا تمرر هذا العقد إلى API العام دون مراجعة أمنية ومواءمة مع العقد الفعلي.

## بوابة التفعيل
مراجعة diff، Preview منفصل، اختبارات API وbrowser E2E، اختبار الإلغاء والأخطاء والحدود، اختبار عدم تسرب الذاكرة، وموافقة صريحة قبل التفعيل أو Production deployment.