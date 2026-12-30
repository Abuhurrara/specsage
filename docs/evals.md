# Answer quality

Measured on 2026-12-30 by running `python -m evals --report`. This file is written by that
command. Do not edit the numbers by hand.

44 questions. The documents answer 32 of them and do not answer the other
12.

| Measure | All | English questions | Arabic questions |
| --- | --- | --- | --- |
| Search: right page in the first five results | 100% (32/32) | 100% (20/20) | 100% (12/12) |
| Retrieval hit rate: right page given to the model | 100% (32/32) | 100% (20/20) | 100% (12/12) |
| Answer states the expected facts | 97% (31/32) | 95% (19/20) | 100% (12/12) |
| Answer cites the right page | 100% (32/32) | 100% (20/20) | 100% (12/12) |
| Answer is in the language of the question | 100% (32/32) | 100% (20/20) | 100% (12/12) |
| Citation correctness: citations that point to a right page | 100% (34/34) | 100% (22/22) | 100% (12/12) |
| Correct refusals | 100% (12/12) | 100% (8/8) | 100% (4/4) |
| **Everything right** | 98% (43/44) | 96% (27/28) | 100% (16/16) |

## What was measured

Each question went through the same code that answers users. Scoring uses fixed rules, not
another AI: the expected facts must appear in the answer, and the citations must point to
pages that are known to hold them.

The documents are in `backend/evals/documents`: a handbook, a product manual and an Arabic
travel policy, all about a fictional company, and the full RFC 7519.

## Limits of these numbers

- This is a small set. One question changes a result by several points.
- The questions were written by the same people as the product, for clean documents. Your
  own documents can give different results.
- A correct answer in unexpected words can count as wrong, and a wrong detail next to the
  expected fact can go unnoticed.
- The models do not always give the same answer twice.

## Mistakes

**`en-grade-8-notice`** Expected fact missing

> As a manager at grade 8, which is grade 7 and above, you have to give a three-month notice if you resign after probation [1]. Notice must be given in writing [1].

## Every question

| Id | Question | Result |
| --- | --- | --- |
| `en-annual-leave` | How many days of annual leave does a full-time employee get? | Right |
| `en-leave-long-service` | I have worked here for seven years. How much annual leave do I have? | Right |
| `en-probation` | How long is the probation period? | Right |
| `en-grade-8-notice` | I am a manager at grade 8. How much notice do I have to give if I resign after probation? | Expected fact missing |
| `en-sunday-overtime` | What is the pay rate for approved overtime on a Sunday? | Right |
| `en-medical-certificate` | From which day of sickness do I need a medical certificate? | Right |
| `en-expense-approval` | Who has to approve a single expense of 3,000 euros? | Right |
| `en-expensive-gift` | A supplier wants to give me a watch worth 200 euros. May I keep it? | Right |
| `en-error-e4` | The air purifier shows E4. What should I do? | Right |
| `en-filter-interval` | How often should the filter be replaced? | Right |
| `en-router-5ghz` | My router only has a 5 GHz network. Can I connect the air purifier to it? | Right |
| `en-motor-warranty` | How long is the warranty on the fan motor? | Right |
| `en-jwt-not-before` | Which JWT claim gives the time before which the token must not be accepted? | Right |
| `en-jwt-algorithms` | Which signature and MAC algorithms must every conforming JWT implementation support? | Right |
| `en-jwt-numeric-date` | From which date and time does a JWT NumericDate count its seconds? | Right |
| `en-notice-both` | How much notice is needed during probation, and how much after it for a normal employee? | Right |
| `en-model-differences` | Does the BR-300 have Wi-Fi, and can I use its timer? | Right |
| `ar-travel-abroad` | قبل كم يوم يجب تقديم طلب السفر إلى الخارج؟ | Right |
| `ar-hotel-local` | ما الحد الأقصى لتكلفة الفندق داخل الدولة؟ | Right |
| `ar-business-class` | متى يُسمح بالسفر على درجة رجال الأعمال؟ | Right |
| `ar-allowance-abroad` | كم يبلغ البدل اليومي عند السفر خارج الدولة؟ | Right |
| `ar-three-quotes` | أريد شراء معدات بقيمة 15,000 درهم. كم عرض سعر أحتاج؟ | Right |
| `ar-new-supplier` | ما المستندات المطلوبة لتسجيل مورد جديد؟ | Right |
| `ar-invoices` | خلال كم يوم تُدفع فواتير الموردين؟ | Right |
| `ar-damaged-goods` | وصلت البضاعة تالفة. خلال كم يوم يجب الإبلاغ عن ذلك؟ | Right |
| `ar-en-annual-leave` | كم يوم إجازة سنوية يحصل عليها الموظف بدوام كامل؟ | Right |
| `ar-en-paternity` | كم مدة إجازة الأبوة؟ | Right |
| `ar-en-error-e2` | يظهر الرمز E2 على جهاز تنقية الهواء. كم دقيقة أنتظر قبل تشغيله مرة أخرى؟ | Right |
| `en-ar-hotel-abroad` | What is the maximum hotel price per night on a trip abroad? | Right |
| `en-ar-cancellation` | I cancelled my business trip for a personal reason. Who pays the cancellation fee? | Right |
| `en-follow-up` | Can it be split? | Right |
| `ar-follow-up` | وماذا لو كانت الوجبات مشمولة في المؤتمر؟ | Right |
| `no-dental` | Does the company pay for dental insurance? | Right |
| `no-parking` | How do I get a parking space at the office? | Right |
| `no-grade-5-salary` | What is the monthly salary at grade 5? | Right |
| `no-error-e5` | What does error code E5 on the air purifier mean? | Right |
| `no-filter-price` | How much does a replacement HF-30 filter cost? | Right |
| `no-bluetooth-version` | Which Bluetooth version does the Breezelet 300 use? | Right |
| `no-jwt-lifetime` | How many minutes of lifetime does RFC 7519 recommend for a token? | Right |
| `no-general-knowledge` | What is the capital of France? | Right |
| `no-ar-hajj-leave` | كم عدد أيام إجازة الحج المدفوعة؟ | Right |
| `no-ar-car-rental` | ما الحد الأقصى لتكلفة استئجار سيارة في اليوم؟ | Right |
| `no-ar-family-insurance` | هل يشمل التأمين الصحي أفراد العائلة؟ | Right |
| `no-ar-general-knowledge` | من كتب رواية البؤساء؟ | Right |

## Settings

| Setting | Value |
| --- | --- |
| `provider` | gemini |
| `answer_model` | gemini-3.5-flash-lite |
| `utility_model` | gemini-3.5-flash-lite |
| `embedding_model` | gemini:gemini-embedding-2 |
| `chunk_max_chars` | 1400 |
| `chunk_overlap_chars` | 200 |
| `retrieval_candidates` | 20 |
| `max_passages` | 6 |
| `min_similarity` | 0.55 |
| `reranker` | llm |
| `rerank_min_score` | 4 |
| `history_messages` | 6 |
