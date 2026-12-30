# Upstream bugs & inconsistencies (supremeai)

এই ফাইলে Blood-এ পোর্ট করার সময় `Supremeai-bd/supremeai`-এর যে আচরণে বাগ বা অসঙ্গতি পাওয়া গেছে তা লেখা হচ্ছে।
প্রতিটি এন্ট্রিতে কীভাবে যাচাই হয়েছে তাও লেখা আছে।

- Upstream commit: `9d5065c0e0074674c262be41ea960f3b5bb74ff8` (`main`)
- "যাচাই" কলামে **reproduced** মানে Python-এ চালিয়ে দেখা গেছে; **code-reading** মানে শুধু কোড পড়ে সন্দেহ, এখনো চালানো হয়নি।

| ID | ফাইল:লাইন | সমস্যা (বাংলা) | গুরুত্ব | যাচাই |
|---|---|---|---|---|
| UB-001 | `apps/gateway/circuit_breaker.py:69-71` | HALF_OPEN-এ probe ছাড়ার পর সেটার ফলাফল না এলে `_half_open_in_flight` কখনো কমে না। ফলে provider চিরকাল HALF_OPEN-এ আটকে থাকে এবং কোনো request যায় না। কোনো timeout বা probe-expiry নেই। | **উচ্চ** | reproduced: cooldown শেষে একটা probe ছাড়া হলো, ১০,০০০ সেকেন্ড পরেও `allow()` = `False`, state = `half_open` |
| UB-002 | `apps/gateway/circuit_breaker.py:88-94` | OPEN অবস্থায় থাকা provider-এ পুরোনো in-flight request-এর দেরিতে আসা failure পেলে `opened_at` নতুন করে সেট হয়, ফলে cooldown বাড়ে। | মাঝারি | reproduced: t=0-এ খুলল, t=9-এ দেরিতে failure, t=10-এ `allow()` = `False` (cooldown 10 হওয়ার কথা ছিল) |
| UB-003 | `apps/gateway/sanitization.py:95-110` | `mask_secret_value` key-র মধ্যে substring খোঁজে। ফলে `max_tokens=4096`, `monkey=hello`, `keyboard` ইত্যাদি মাস্ক হয়ে যায়। | নিম্ন-মাঝারি (over-masking, debug তথ্য হারায়) | reproduced: `mask_secret_value("max_tokens","4096")` → `***MASKED***` |
| UB-004 | `apps/gateway/sanitization.py:63` | শুধু hex দিয়ে ৩২+ অক্ষরের যেকোনো স্ট্রিং (MD5/SHA-256 hash, request ID) secret ধরা হয়। | নিম্ন (over-masking) | reproduced: SHA-256 hex `9f86d0…` → `looks_like_secret_value` = `True` |
| UB-005 | `apps/gateway/sanitization.py:144-145` | `sanitize()` tuple-কে list বানিয়ে ফেরত দেয়। Type বদলে যায়, কোথাও documented নেই। | নিম্ন | reproduced: `type(sanitize(("a","b")))` → `list` |
| UB-006 | `apps/gateway/sanitization.py:137-143` | `sanitize()` dict-এর key redact করে না, শুধু value করে। Secret কোনো key হিসেবে থাকলে সেটা client-এ ফেরত যায়। | মাঝারি (leak-এর ঝুঁকি) | reproduced: `sanitize({"sk-abcdefghijklmnopqrstu": "x"})` key অপরিবর্তিত |
| UB-007 | `apps/gateway/sanitization.py:17-20` | `_sub()`-এর দুটি branch একই কাজ করে; `callable` check অর্থহীন। Dead code। | নিম্ন (code smell) | code-reading |
| UB-008 | `apps/gateway/rate_limit.py:62-63` | `max_keys` পূর্ণ হলে নতুন key এলেই সবচেয়ে পুরোনো key-র window মুছে ফেলা হয়। একাধিক আলাদা key দিয়ে flood করলে অন্য client-এর limit reset হয়ে যায় (rate-limit বাইপাস)। | **উচ্চ** (security) | code-reading; port-এর সময় test দিয়ে যাচাই করা হবে |
| UB-009 | `apps/gateway/config.py:532-534` + `rate_limit.py:46` | Rate limiter wall-clock (`time.time()`) ব্যবহার করে, monotonic নয়। NTP বা clock পিছিয়ে গেলে window ভুলভাবে খালি বা জমে থাকে। | মাঝারি | code-reading |
| UB-010 | `apps/gateway/circuit_breaker.py:83-94` | `record_failure` একই provider-এর জন্য `last_failure` সেট করে কিন্তু কোথাও ব্যবহার হয় না। Dead state। | নিম্ন | code-reading |

## Blood পোর্টে কী করা হয়েছে

- **UB-001, UB-002**: Blood পোর্ট upstream আচরণ হুবহু রেখেছে (parity-র জন্য)। ঠিক করা সংস্করণ আলাদা ভাবে যোগ করা হবে, তখন দুই সংস্করণের তুলনা করা যাবে।
- **UB-003, UB-004, UB-005, UB-006**: Blood-এও একই আচরণ রাখা হয়েছে, যাতে parity থাকে।
- **UB-007, UB-010**: Blood-এ আনা হয়নি।
- **UB-008, UB-009**: rate-limit পোর্টের সময় পরীক্ষা করা হবে।
