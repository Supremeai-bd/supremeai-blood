# Upstream bugs & inconsistencies (supremeai)

এই ফাইলে Blood-এ পোর্ট করার সময় `Supremeai-bd/supremeai`-এর যে আচরণে বাগ বা অসঙ্গতি পাওয়া গেছে তা লেখা হচ্ছে।
প্রতিটি এন্ট্রিতে কীভাবে যাচাই হয়েছে তাও লেখা আছে।

- Upstream commit: `9d5065c0e0074674c262be41ea960f3b5bb74ff8` (`main`)
- "যাচাই" কলামে **reproduced** মানে Python-এ চালিয়ে দেখা গেছে; **code-reading** মানে শুধু কোড পড়ে সন্দেহ, এখনো চালানো হয়নি।

## কাজের নিয়ম (নতুন)

1. **পোর্ট = হুবহু upstream।** `*.blood` পোর্টে কোনো বাগ ঠিক করা হবে না। তাহলে parity (Python ↔ Blood) ভাঙে।
2. **বাগ শুধু এই ফাইলে তালিকাভুক্ত হবে।** upstream repo-তে এখন কোনো PR/issue খোলা হবে না।
3. **ঠিক করা সংস্করণ আলাদাভাবে যোগ হবে** (`fixed/` ফোল্ডারে, যেমন `fixed/circuit_breaker.blood`)। সেটার বিরুদ্ধে একই corpus চালিয়ে দেখা হবে কোন আচরণ বদলেছে। বদল শুধু বাগ-সংক্রান্ত জায়গায় হওয়া উচিত।
4. **উন্নতি মাপা হবে:** প্রতিটি fixed-variant-এর জন্য "আগে/পরে" diff এবং একটি regression test থাকবে।
5. **upstream-এ ফেরত:** যাচাইকৃত fix repo-তে ভালো প্রমাণিত হলে তবেই upstream-এ patch হিসেবে যাবে।

## fixed-variant ফাইল

- `fixed_circuit_breaker.blood` (+ `fixed_harness.blood`, `fixed_circuit_breaker_tests.blood`) এবং Python রেফারেন্স `reference/python_fixed/circuit_breaker_fixed.py`।
- নোট: নিয়মে `fixed/` ফোল্ডার লেখা ছিল, কিন্তু Blood package-এর লেআউট যাচাই না করে root-এ `fixed_*` নামে রাখা হয়েছে।
- পরিবর্তনের diff: `fixed_circuit_breaker.diff`।

## Rate-limit fix-এর প্রভাব (Python, 7,217 ops)

- UB-008 + UB-011 fix মোট ১,৩৯৫টি অপারেশনের output বদলায়:
  - ৯৮৫টি `allow → deny`: upstream একটা live window মুছে দিত, fix সেটা করে না, নতুন key-কে deny করে।
  - ৪০২টি `allow → allow` কিন্তু remaining/reset আলাদা: মুছে যাওয়া key-র পরের হিসাব বদলায়।
  - ২টি `cfg → err`: `max_keys=0` এখন constructor-এই ধরা পড়ে।
- **Trade-off:** flood-এর সময় নতুন বৈধ user-ও deny হয়, যতক্ষণ না কোনো window expire করে। এটা integrity-র জন্য availability ছাড়ার সিদ্ধান্ত। Production-এ `max_keys=10000`, তাই প্রভাব অনেক কম হওয়ার কথা, কিন্তু সেটা এখনো মাপা হয়নি।

## বাগের তালিকা

| ID | ফাইল:লাইন | সমস্যা (বাংলা) | গুরুত্ব | যাচাই | fixed-variant |
|---|---|---|---|---|---|
| UB-001 | `apps/gateway/circuit_breaker.py:69-71` | HALF_OPEN-এ probe ছাড়ার পর সেটার ফলাফল না এলে `_half_open_in_flight` কখনো কমে না। ফলে provider চিরকাল HALF_OPEN-এ আটকে থাকে এবং কোনো request যায় না। কোনো timeout বা probe-expiry নেই। | **উচ্চ** | reproduced: cooldown শেষে একটা probe ছাড়া হলো, ১০,০০০ সেকেন্ড পরেও `allow()` = `False`, state = `half_open` | done: `fixed_circuit_breaker.blood`, CI green; 87/7,505 ops change (allow/state/snap only) |
| UB-002 | `apps/gateway/circuit_breaker.py:88-94` | OPEN অবস্থায় থাকা provider-এ পুরোনো in-flight request-এর দেরিতে আসা failure পেলে `opened_at` নতুন করে সেট হয়, ফলে cooldown বাড়ে। | মাঝারি | reproduced: t=0-এ খুলল, t=9-এ দেরিতে failure, t=10-এ `allow()` = `False` (cooldown 10 হওয়ার কথা ছিল) | done: `fixed_circuit_breaker.blood`, CI green; 87/7,505 ops change (allow/state/snap only) |
| UB-003 | `apps/gateway/sanitization.py:95-110` | `mask_secret_value` key-র মধ্যে substring খোঁজে। ফলে `max_tokens=4096`, `monkey=hello`, `keyboard` ইত্যাদি মাস্ক হয়ে যায়। | নিম্ন-মাঝারি (over-masking, debug তথ্য হারায়) | reproduced: `mask_secret_value("max_tokens","4096")` → `***MASKED***` | pending |
| UB-004 | `apps/gateway/sanitization.py:63` | শুধু hex দিয়ে ৩২+ অক্ষরের যেকোনো স্ট্রিং (MD5/SHA-256 hash, request ID) secret ধরা হয়। | নিম্ন (over-masking) | reproduced: SHA-256 hex `9f86d0…` → `looks_like_secret_value` = `True` | pending |
| UB-005 | `apps/gateway/sanitization.py:144-145` | `sanitize()` tuple-কে list বানিয়ে ফেরত দেয়। Type বদলে যায়, কোথাও documented নেই। | নিম্ন | reproduced: `type(sanitize(("a","b")))` → `list` | pending |
| UB-006 | `apps/gateway/sanitization.py:137-143` | `sanitize()` dict-এর key redact করে না, শুধু value করে। Secret কোনো key হিসেবে থাকলে সেটা client-এ ফেরত যায়। | মাঝারি (leak-এর ঝুঁকি) | reproduced: `sanitize({"sk-abcdefghijklmnopqrstu": "x"})` key অপরিবর্তিত | pending |
| UB-007 | `apps/gateway/sanitization.py:17-20` | `_sub()`-এর দুটি branch একই কাজ করে; `callable` check অর্থহীন। Dead code। | নিম্ন (code smell) | code-reading | pending |
| UB-008 | `apps/gateway/rate_limit.py:62-63` | `max_keys` পূর্ণ হলে নতুন key এলেই সবচেয়ে পুরোনো key-র window মুছে ফেলা হয়। একাধিক আলাদা key দিয়ে flood করলে অন্য client-এর limit reset হয়ে যায় (rate-limit বাইপাস)। | **উচ্চ** (security) | reproduced: 2টি attacker key-র পরে victim-এর 1/60s limit আবার খুলে যায় | done: `fixed_rate_limit.blood`, CI pending; see fix impact below |
| UB-009 | `apps/gateway/config.py:532-534` + `rate_limit.py:46` | Rate limiter wall-clock (`time.time()`) ব্যবহার করে, monotonic নয়। NTP বা clock পিছিয়ে গেলে window ভুলভাবে খালি বা জমে থাকে। | মাঝারি | code-reading | pending |
| UB-010 | `apps/gateway/circuit_breaker.py:83-94` | `record_failure` একই provider-এর জন্য `last_failure` সেট করে কিন্তু কোথাও ব্যবহার হয় না। Dead state। | নিম্ন | code-reading | pending |
| UB-011 | `apps/gateway/rate_limit.py:57-63` | `max_keys=0` দিলে constructor কোনো আপত্তি করে না, কিন্তু প্রতিটি `check()` `RuntimeError: coroutine raised StopIteration` দিয়ে ভাঙে (`next(iter({}))`)। Config validation নেই। | মাঝারি (চালু হলেই সব request fail) | reproduced | done: `fixed_rate_limit.blood` (`new` refuses `max_keys<=0`) |
| UB-012 | `apps/core/mcp_runtime/mcp_policy.py:87` + `:119` | R0 keyword check (`query`, `open` ইত্যাদি) provider-নির্দিষ্ট নিয়মের আগে চলে। ফলে `mcp_tools.live_query` (schema-তে R2) Python-এ R0 (auto-allow) হয়। Schema ও হাতে লেখা কোড একমত নয়। | মাঝারি (approval বাইপাস সম্ভব) | reproduced: `evaluate("mcp_tools","live_query")` = `R0`, schema `R2`; intent (R0 vs R2) এখনো নিশ্চিত নয় | pending (ডিসিশন দরকার: কোন দিকটা সঠিক) |
| UB-013 | `apps/core/mcp_runtime/mcp_policy.py:87` + `:147-153` | একই কারণ: `browser_open` (`open` keyword) schema-তে R3 হলেও Python-এ R0। | মাঝারি | reproduced: `evaluate("browser","open")` = `R0`, schema `R3` | pending (ডিসিশন দরকার) |
| UB-014 | `apps/core/mcp_runtime/mcp_audit.py:flush` (≈ line 137-149) | Supabase flush: `upsert` が失敗すると `except` は debug ログだけ出し、その後も `self._buffer.clear()` が実行される。つまり失敗した行は一度も再送されず、warning にも残らない。 | 中 (監査ログの静かな欠落) | code-reading (Supabase sink は corpus で未接続のため未再現) | pending |
| UB-015 | `apps/core/adaptive_engine/governance.py:classify` (≈ line 143-155) | `context["risk_level"]` が呼び出し側の引数から来る (`mcp_skeleton.call` は `context=args` を渡す)。名前が SAFE/HIGH のリストにない ACT 操作は、引数に `risk_level: "SAFE"` を入れるだけで自動許可される。Python で再現: `authorize("custom_write", context={"risk_level":"SAFE"})` → `allowed=True, reason=auto-allowed`。 | 高 (ガバナンス回避) | probe (Python driver corpus) | pending |
| UB-016 | `apps/core/adaptive_engine/mcp_skeleton.py:105-115` | `self._gov.authorize(operation, scope=..., scope_value=..., context=args, correlation=...)` は `GovernanceEngine.authorize` に存在しない引数 (`scope`, `scope_value`, `correlation`) を渡し、拒否時に `decision.risk` を読むが、`RiskDecision` のフィールドは `risk_level`。ACT 操作は TypeError になる。 | 中 (ACT 経路が常に例外) | probe (Python driver corpus, ACT ops raise TypeError) | pending |
| UB-017 | `apps/core/adaptive_engine/intent_parser.py:parse_meta_cognition` (≈ line 175-215) | キーワード判定が部分文字列一致 (`w in task_lower`)。`prove` が `improve` に、`dom` が `random` に、`train` が `constrain` に、`lora` が `flora` に当たる。結果、普通のタスクが reasoning_model・browser・Kaggle GPU に回される。probe: `improve the login page` → complex_reasoning/reasoning_model、`random thing` → browser_interaction、`constrain the output` と `flora` → heavy_compute_training/kaggle_gpu。 | 高 (不要な外部委譲・誤ルーティング) | probe (Python driver corpus) | pending |
| UB-018 | `apps/core/mcp_runtime/mcp_client.py:ControlTowerClient.connect` (≈ line 215-235) | 「Streamable HTTP が使えなければ SSE へ fallback」の `try/except` は `streamable_http_client(...)` の生成だけを囲む。接続失敗は `enter_async_context(self._client_ctx)` で起きるが、それは `try` の外なので fallback は一度も走らない。ログの "falling back to SSE" も誤解を招く。 | 中 (Tower 接続が fallback せず失敗) | code-reading (SDK I/O のため未再現) | pending |
| UB-019 | `apps/core/adaptive_engine/intent_parser.py:_CLARIFY_MARKERS` と `parse_meta_cognition` (≈ line 60-70, 150-160) | clarify マーカーは小文字で、判定は大文字小文字を区別する `in`。アシスタントが先頭大文字で書いた clarify 文 (`Could you specify which file?`) はマーカーに当たらず、「一度 clarify 済み」の記憶が働かない (echo-loop の再発経路)。`Could you provide more context ...` だけは `more context` の部分一致で偶然救われる。probe: `Could you specify which file?` を履歴に入れると次の `ok` は ambiguous=true のまま。 | 中 (clarify 繰り返しの再発) | probe (Python driver corpus) | pending |
| UB-020 | `apps/core/adaptive_engine/capability_registry.py:CapabilityRegistry.transition` (ARCHIVED → IDEA) | ARCHIVED から IDEA への再活性化 (`_ALLOWED_TRANSITIONS`) の時、`archived_at` が消えず古い値のまま残る。`promoted_at` も同様に、MEASURED を外れても消えない。probe: `archive` 後に `trans … IDEA` を実行すると `state=IDEA` だが `archived_at` は元の時刻のまま。 | 低 (監査表示が「アーカイブ中」に見える) | probe (Python driver corpus, `ch1` chain) | pending |
| UB-021 | `apps/core/adaptive_engine/capability_registry.py:CapabilityRegistry.register`, `transition`, `promote`, `delete` | 各操作は「読んで検査する」→「書く」を別々の接続で行い、トランザクションで囲まれていない。同じ capability に対する並行な `transition` / `delete` で、検査後に状態が変わると、検査済みでない遷移が書かれる。`register` の重複 signature 検査も同じ。SQLite の `UNIQUE` / `PRIMARY KEY` が id と signature の重複を最終的に止めるが、遷移の検査は止めない。 | 中 (並行時の不正遷移) | code-reading | pending |
| UB-022 | `apps/core/adaptive_engine/health_model.py:HealthAggregator.detect_memory_regression` | `baseline_mb = 0` で current memory が 0 より大きい resource があると `ZeroDivisionError`。条件 `current > baseline * tolerance` は `0` と比べて真になり、その後 `round(current / baseline_mb, 2)` が 0 で割る。呼び出し元は例外を想定していない。 | probe (Python driver, `compare/corpus/health_model.txt`: 36 ops raise) | pending (Blood はこの例外を `exception=ZeroDivisionError` で再現) |
| UB-023 | `apps/core/adaptive_engine/health_model.py:HealthAggregator.record` (deployment correlation, `except` 節) | `logger` は `try` の中、`from adaptive_engine.deployment_tracker import ...` の後で代入される。その import が失敗すると `except` 節の `logger.error(...)` が `UnboundLocalError` を投げ、例外が `record()` の外へ出る。`record()` は DB 挿入だけで済むはずの処理が失敗する。 | code-reading (`record()` は本スライス外のため未 probe) | pending |
| UB-024 | `apps/core/adaptive_engine/resource_registry.py:ResourceRegistry.register` (and `ResourceExistsError`) | 既存の `resource_id` を再登録すると SQLite の `PRIMARY KEY` が `sqlite3.IntegrityError` を投げる。モジュールは `ResourceExistsError` を定義し `__all__` で公開しているが、どこからも raise されない（`ecosystem/__init__.py` で再 export のみ）。呼び出し側が `ResourceExistsError` を捕まえると、重複は捕まらずに漏れる。 | probe (Python driver, `compare/corpus/resource_registry.txt`: `integrity_error` 行) | pending (Blood は `integrity_error` で再現) |
| UB-025 | `apps/core/adaptive_engine/resource_registry.py:ResourceRegistry.list` (`limit`) | `limit` を検証しない。負の値は SQLite の `LIMIT -1`（上限なし）になり、全行を返す。`limit=0` は空。呼び出し元が `limit` を計算値で渡すと、意図せず全件を返す可能性がある。 | probe (`list\tlimit=-1` で全件, `list\tlimit=0` で空を確認) | pending (Blood は同じ規則で再現) |
| UB-030 | `apps/gateway/memory_gate.py:45-49, 94` | `threshold=1.0` হলে হুবহু একই query ও content-ও (যেমন `"w0 w1"`) IEEE-754 rounding-এর কারণে `sim = 0.9999999999999998 < 1.0` হয়ে reject হয়। ১–১০ শব্দের exact match-এ ৫/১০টি reject হয়; এমনকি Python 3.11 বনাম 3.12 (`sum()`-এর Neumaier summation)-এর মধ্যেও exact-match retain/reject ফলাফল বদলে যায়। | মাঝারি | reproduced: `MemoryGate(1.0).is_cross_domain_leak("w0 w1", MemoryEntry("e1","d","w0 w1"))` → `True` (`sim=0.9999999999999998`); 1,295-op corpus-এ 3.11 vs 3.12 ৬টি exact-match এন্ট্রিতে ভিন্ন উত্তর দেয় | pending |
| UB-031 | `apps/gateway/memory_gate.py:87-98, 100-102` | `_idf` পুরো batch (`[q_tokens] + entries`) ধরে হিসাব হয়, তাই একটি entry retain হবে কিনা তা batch-এর বাকি অপ্রাসঙ্গিক entry-র ওপর নির্ভর করে। ফলে `is_cross_domain_leak(q, e)` আর `gate(q, entries)` পরস্পরবিরোধী উত্তর দেয় — অপ্রাসঙ্গিক distractor যোগ করে rejected entry-কে `0.72` গেট পার করানো যায় এবং উল্টোভাবে retained entry-কে বাদ দেওয়া যায়। | **উচ্চ** (gate bypass / non-monotonic) | reproduced: `is_cross_domain_leak("alpha beta gamma", "alpha beta delta")` = `True`, কিন্তু ৫০টি `"delta"` distractor সহ `gate()`-এ ওই entry retain হয়; বিপরীত দিকে ৩০টি `"alpha beta"` distractor যোগ করলে retained entry reject হয় | pending |
| UB-032 | `apps/gateway/memory_gate.py:53-57, 79-102` | `MemoryEntry.domain` (এবং `metadata`) `gate()` বা `is_cross_domain_leak()`-এর কোথাও পরীক্ষা করা হয় না, যদিও docstring ও method-এর নাম cross-domain leak আটকানোর দাবি করে। ভিন্ন domain-এর entry-ও token মিললেই pass করে। | মাঝারি | reproduced: `domain="finance"` ও `domain="ops"` একই content হলে উভয়েই retain হয় | pending |
| UB-033 | `apps/gateway/memory_gate.py:20-24, 84-86, 94` | `_TOKEN_RE = r"[a-z0-9_]+"` শুধু ASCII token ধরে, তাই অ-ASCII (যেমন বাংলা/CJK) query-তে হুবহু মিলে যাওয়া entry-ও `q_tokens=[]` হয়ে reject হয়। এছাড়া `threshold=0.0`-এ query-তে token থাকলে খালি content-এর entry (`sim=0.0 >= 0.0`) retain হয়, কিন্তু খালি query সব reject করে। | নিম্ন-মাঝারি | reproduced: `gate("বাংলা প্রশ্ন", [content="বাংলা প্রশ্ন"])` → rejected (`lc=1`); `MemoryGate(0.0).is_cross_domain_leak("hello", content="")` → `False` (retained) | pending |

## Blood পোর্টে কী করা হয়েছে

- **UB-001 থেকে UB-006**: Blood পোর্টে upstream আচরণ হুবহু আছে (parity-র জন্য)।
- **UB-007, UB-010**: Blood-এ আনা হয়নি (dead code / অব্যবহৃত state)।
- **UB-012, UB-013**: mcp_policy Blood পোর্টে upstream আচরণ (R0 keyword আগে) হুবহু রাখা হয়েছে; fix নয়।
- **UB-008, UB-009**: rate-limit পোর্টের সময় যাচাই করা হবে, তারপর fixed-variant যোগ হবে।
- **UB-030 থেকে UB-033**: memory_gate Blood পোর্টে upstream আচরণ হুবহু রাখা হয়েছে (parity-র জন্য)।
