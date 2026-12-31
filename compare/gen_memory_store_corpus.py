"""Generate deterministic parity corpus for memory_store (apps/gateway/service/memory_store.py)."""

from __future__ import annotations

import json
import pathlib
import random

OUT = pathlib.Path(__file__).resolve().parent / "corpus" / "memory_store.txt"


def j(obj: object) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def main() -> None:
    rng = random.Random(20260408)
    lines: list[str] = []

    # 1. Curated conversations + UB-058 + UB-059
    lines.append("reset")
    lines.append(f"save_conv\t{j('c1')}\t{j('')}\t{j('Bad')}\t{j(None)}\t{j(None)}\t{j(None)}\t{j(None)}\t100.0")
    lines.append(f"save_conv\t{j('c1')}\t{j('alice')}\t{j('')}\t{j(None)}\t{j(None)}\t{j(None)}\t{j(None)}\t100.0")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # UB-058: update with title="" overwrites title to ""
    lines.append(f"save_conv\t{j('c1')}\t{j('alice')}\t{j('')}\t{j('s1')}\t{j('en')}\t{j('concise')}\t{j({'k': 1})}\t101.5")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # Partial update preserves existing fields via COALESCE
    lines.append(f"save_conv\t{j('c1')}\t{j('alice')}\t{j('ক' * 130)}\t{j(None)}\t{j(None)}\t{j(None)}\t{j(None)}\t102.0")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # Wrong owner rejected on save & hidden on get
    lines.append(f"save_conv\t{j('c1')}\t{j('bob')}\t{j('hijack')}\t{j(None)}\t{j(None)}\t{j(None)}\t{j(None)}\t103.0")
    lines.append(f"get_conv\t{j('c1')}\t{j('bob')}")
    # UB-059: user_id="" bypasses owner filter on get & update_summary
    lines.append(f"get_conv\t{j('c1')}\t{j('')}")
    lines.append(f"update_summary\t{j('c1')}\t{j('bypassed summary')}\t{j('')}\t104.25")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # Wrong non-empty user_id on update_summary does NOT update
    lines.append(f"update_summary\t{j('c1')}\t{j('ignored')}\t{j('bob')}\t105.0")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # Nonexistent conversation
    lines.append(f"get_conv\t{j('missing')}\t{j(None)}")

    # 2. Curated messages + UB-060
    lines.append("reset")
    lines.append(f"append_msg\t{j('c1')}\t{j('tool')}\t{j('bad role')}\t{j('alice')}\t{j('p')}\t{j('m')}\tnull\t{j(None)}\t{j(None)}\tmsg-000000000001\t10.0\t10.5")
    lines.append(f"append_msg\t{j('c1')}\t{j('system')}\t{j('sys prompt')}\t{j('alice')}\t{j('core')}\t{j('auto')}\tnull\t{j({'a': 1})}\t{j('Session 1')}\tmsg-000000000002\t11.0\t11.5")
    lines.append(f"append_msg\t{j('c1')}\t{j('user')}\t{j('হ্যালো সুপ্রিমএআই')}\t{j('alice')}\t{j('core')}\t{j('auto')}\tnull\t{j(None)}\t{j(None)}\tmsg-000000000003\t12.0\t12.5")
    lines.append(f"append_msg\t{j('c1')}\t{j('assistant')}\t{j('স্বাগতম!')}\t{j('alice')}\t{j('groq')}\t{j('llama')}\tnull\t{j(None)}\t{j(None)}\tmsg-000000000004\t13.0\t13.5")
    # Duplicate sequence_no -> err:integrity, but conv updated_at was bumped to 14.0 (UB-060)
    lines.append(f"append_msg\t{j('c1')}\t{j('user')}\t{j('dup')}\t{j('alice')}\t{j('core')}\t{j('auto')}\t2\t{j(None)}\t{j(None)}\tmsg-000000000005\t14.0\t14.5")
    # Wrong owner on append_msg
    lines.append(f"append_msg\t{j('c1')}\t{j('user')}\t{j('intruder')}\t{j('bob')}\t{j('core')}\t{j('auto')}\tnull\t{j(None)}\t{j(None)}\tmsg-000000000006\t15.0\t15.5")
    # Explicit out-of-order sequence_no (seq=10, then seq=5) -> sorted ASC
    lines.append(f"append_msg\t{j('c1')}\t{j('user')}\t{j('late seq 10')}\t{j('alice')}\t{j('core')}\t{j('auto')}\t10\t{j(None)}\t{j(None)}\tmsg-000000000007\t16.0\t16.5")
    lines.append(f"append_msg\t{j('c1')}\t{j('assistant')}\t{j('mid seq 5')}\t{j('alice')}\t{j('core')}\t{j('auto')}\t5\t{j(None)}\t{j(None)}\tmsg-000000000008\t17.0\t17.5")
    lines.append(f"get_conv\t{j('c1')}\t{j('alice')}")
    # Recent history limits including UB-060 (0 and negative return ALL)
    for lim in (1, 2, 5, 10, 0, -1, -5):
        lines.append(f"recent\t{j('c1')}\t{lim}\t{j('alice')}")
    lines.append(f"recent\t{j('c1')}\t2\t{j('bob')}")
    lines.append(f"recent\t{j('c1')}\t2\t{j('')}")  # UB-059

    # 3. Curated personal memory consent & v1
    lines.append("reset")
    lines.append(f"set_consent\t{j('')}\t1\t10.0")
    lines.append(f"get_pstate\t{j('')}\t0")
    lines.append(f"clear_personal\t{j('')}\t{j(None)}")
    lines.append(f"get_pstate\t{j('alice')}\t0")
    # Before consent: upsert ignored, forget still applied
    lines.append(f"ingest_personal\t{j('alice')}\t11.0\t{j([{'role': 'user', 'content': 'My name is Alice!'}])}")
    lines.append(f"ingest_personal\t{j('alice')}\t12.0\t{j([{'role': 'user', 'content': 'forget my name'}])}")
    lines.append(f"set_consent\t{j('alice')}\t1\t13.0")
    # Only latest message matters; assistant latest -> []
    lines.append(f"ingest_personal\t{j('alice')}\t14.0\t{j([{'role': 'user', 'content': 'My name is Ignored'}, {'role': 'assistant', 'content': 'ok'}])}")
    # Multi-fact turn: user_name, preferred_language, tech_stack allowed; user_location & explicit_note filtered out
    lines.append(f"ingest_personal\t{j('alice')}\t15.0\t{j([{'role': 'user', 'content': 'My name is Alice! Always reply in Bangla. I live in Dhaka. Our stack is Python and Blood. Remember that CI runs daily.'}])}")
    lines.append(f"get_pstate\t{j('alice')}\t0")
    # Opt out -> get_pstate hides memories unless include_disabled=1
    lines.append(f"set_consent\t{j('alice')}\t0\t16.0")
    lines.append(f"get_pstate\t{j('alice')}\t0")
    lines.append(f"get_pstate\t{j('alice')}\t1")
    # Forget still works after opt-out!
    lines.append(f"ingest_personal\t{j('alice')}\t17.0\t{j([{'role': 'user', 'content': 'forget my name'}])}")
    lines.append(f"get_pstate\t{j('alice')}\t1")
    # Clear unknown key -> err:val; valid key -> ok|1; all -> ok|remaining
    lines.append(f"clear_personal\t{j('alice')}\t{j('user_location')}")
    lines.append(f"clear_personal\t{j('alice')}\t{j('tech_stack')}")
    lines.append(f"clear_personal\t{j('alice')}\t{j(None)}")
    lines.append(f"get_pstate\t{j('alice')}\t1")

    # 4. Curated durable memories + UB-061 + cloud merge + ingest_turn
    lines.append("reset")
    lines.append(f"upsert_durable\t{j('alice')}\t{j('secret')}\t{j('sk-1234567890abcdef1234')}\t0.95\t{j('c1')}\tmem-000000000001\t20.0")
    lines.append(f"upsert_durable\t{j('alice')}\t{j('tech_stack')}\t{j('Python')}\t0.95\t{j('c1')}\tmem-000000000002\t21.0")
    # UB-061: conflict returns new id while DB retains mem-000000000002 and keeps source_conv_id='c1' via COALESCE
    lines.append(f"upsert_durable\t{j('alice')}\t{j('tech_stack')}\t{j('Blood and Python')}\t0.99\t{j(None)}\tmem-000000000003\t25.0")
    lines.append(f"upsert_durable\t{j('alice')}\t{j('user_name')}\t{j('Arif')}\t0.97\t{j('c2')}\tmem-000000000004\t22.0")
    lines.append(f"get_durable\t{j('alice')}\t{j([])}")
    # Merge with cloud: cloud newer wins on user_name, local newer wins on tech_stack, tie (22.0 == 22.0) local wins, cloud-only added
    cloud_sample = [
        {"id": "cl-1", "user_id": "alice", "memory_key": "user_name", "memory_value": "Arif Cloud", "confidence": 0.98, "source_conv_id": "c9", "updated_at": 30.0},
        {"id": "cl-2", "user_id": "alice", "memory_key": "tech_stack", "memory_value": "Old Stack", "confidence": 0.9, "source_conv_id": None, "updated_at": 15.0},
        {"id": "cl-3", "user_id": "alice", "memory_key": "user_location", "memory_value": "Dhaka", "confidence": 0.92, "source_conv_id": None, "updated_at": 24.0},
    ]
    lines.append(f"get_durable\t{j('alice')}\t{j(cloud_sample)}")
    lines.append(f"get_durable\t{j('')}\t{j(cloud_sample)}")
    lines.append(f"del_durable\t{j('alice')}\t{j('missing_key')}\t0")
    lines.append(f"del_durable\t{j('alice')}\t{j('missing_key')}\t1")
    lines.append(f"del_durable\t{j('alice')}\t{j('user_name')}\t0")
    # Multilingual ingest_turn (upsert + forget)
    lines.append(f"ingest_turn\t{j('alice')}\t{j('c3')}\tmem-t01\t40.0\t{j([{'role': 'user', 'content': 'আমার নাম নাবিল। আমি ঢাকা তে থাকি।'}])}")
    lines.append(f"ingest_turn\t{j('alice')}\t{j('c3')}\tmem-t02\t41.0\t{j([{'role': 'user', 'content': 'forget my tech stack'}])}")
    lines.append(f"ingest_turn\t{j('alice')}\t{j('c3')}\tmem-t03\t42.0\t{j([{'role': 'user', 'content': 'forget my non_existent_thing'}])}")
    lines.append(f"get_durable\t{j('alice')}\t{j([])}")

    # 5. Provider attempts
    lines.append(f"log_attempt\tpa-000000000001\treq-1\t{j('c1')}\t{j('groq')}\t200\t120\t{j('llama-3.3-70b')}\t{j(None)}\t50.0")
    lines.append(f"log_attempt\tpa-000000000002\treq-2\t{j('c1')}\t{j('openai')}\t429\t850\t{j('gpt-4o')}\t{j('rate limited')}\t51.0")

    # 6. Randomized multi-session stateful fuzzing (~260 ops across 4 sessions)
    users = ["alice", "bob", "charlie", ""]
    cids = ["conv-1", "conv-2", "conv-3"]
    roles = ["system", "user", "assistant", "invalid"]
    pkeys = ["user_name", "preferred_language", "tech_stack", "user_role", "response_style_pref", "user_location", None]
    dkeys = ["user_name", "tech_stack", "user_location", "preferred_language", "note_x"]
    turns = [
        "My name is Tariq!",
        "আমার নাম রাহাত",
        "Always reply in Bangla",
        "Our stack is Python and Blood",
        "I live in Comilla",
        "I work as a backend engineer",
        "Always keep responses concise",
        "forget my name",
        "forget my tech stack",
        "ভুলে যাও ভাষা",
        "plain hello",
        "sk-1234567890abcdef1234 secret",
    ]
    seq_id = 100
    t_now = 1000.0
    for _sess in range(4):
        lines.append("reset")
        for _step in range(65):
            seq_id += 1
            t_now = round(t_now + 1.25, 2)
            r = rng.random()
            uid = rng.choice(users)
            cid = rng.choice(cids)
            if r < 0.14:
                title = rng.choice([None, "", f"Title {seq_id}", "বাংলা শিরোনাম"])
                summ = rng.choice([None, "", f"sum {seq_id}"])
                lang = rng.choice([None, "bn", "en"])
                style = rng.choice([None, "concise", "technical-architect"])
                meta = rng.choice([None, {"n": seq_id}])
                lines.append(f"save_conv\t{j(cid)}\t{j(uid)}\t{j(title)}\t{j(summ)}\t{j(lang)}\t{j(style)}\t{j(meta)}\t{t_now}")
            elif r < 0.24:
                lines.append(f"get_conv\t{j(cid)}\t{j(rng.choice(users + [None]))}")
            elif r < 0.36:
                role = rng.choice(roles)
                content = rng.choice(turns)
                seq_arg = rng.choice(["null", "null", "null", "1", "2", "5"])
                title = rng.choice([None, f"Auto {seq_id}"])
                lines.append(
                    f"append_msg\t{j(cid)}\t{j(role)}\t{j(content)}\t{j(uid)}\t{j('core')}\t{j('auto')}\t"
                    f"{seq_arg}\t{j(None)}\t{j(title)}\tmsg-{seq_id:012x}\t{t_now}\t{round(t_now + 0.1, 2)}"
                )
            elif r < 0.44:
                lim = rng.choice([-2, 0, 1, 2, 5])
                lines.append(f"recent\t{j(cid)}\t{lim}\t{j(rng.choice(users + [None]))}")
            elif r < 0.50:
                lines.append(f"update_summary\t{j(cid)}\t{j(f'upd-{seq_id}')}\t{j(rng.choice(users + [None]))}\t{t_now}")
            elif r < 0.58:
                lines.append(f"set_consent\t{j(uid)}\t{rng.choice([0, 1])}\t{t_now}")
            elif r < 0.66:
                lines.append(f"get_pstate\t{j(uid)}\t{rng.choice([0, 1])}")
            elif r < 0.74:
                msgs = [{"role": rng.choice(["user", "assistant"]), "content": rng.choice(turns)} for _ in range(rng.randint(0, 2))]
                lines.append(f"ingest_personal\t{j(uid)}\t{t_now}\t{j(msgs)}")
            elif r < 0.80:
                lines.append(f"clear_personal\t{j(uid)}\t{j(rng.choice(pkeys))}")
            elif r < 0.88:
                mk = rng.choice(dkeys)
                mv = rng.choice(["Python", "Blood", "Dhaka", "বাংলা", "sk-1234567890abcdef1234"])
                sc = rng.choice([None, cid])
                lines.append(f"upsert_durable\t{j(uid)}\t{j(mk)}\t{j(mv)}\t0.95\t{j(sc)}\tmem-{seq_id:012x}\t{t_now}")
            elif r < 0.94:
                cloud = []
                if rng.random() < 0.5 and uid:
                    cloud.append({
                        "id": f"cl-{seq_id}",
                        "user_id": uid,
                        "memory_key": rng.choice(dkeys),
                        "memory_value": f"cloud-{seq_id}",
                        "confidence": 0.9,
                        "source_conv_id": None,
                        "updated_at": round(t_now - rng.choice([-5.0, 0.0, 5.0]), 2),
                    })
                lines.append(f"get_durable\t{j(uid)}\t{j(cloud)}")
            else:
                msgs = [{"role": "user", "content": rng.choice(turns)} for _ in range(rng.randint(1, 2))]
                lines.append(f"ingest_turn\t{j(uid)}\t{j(cid)}\tmem-r{seq_id:04x}\t{t_now}\t{j(msgs)}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {OUT}")


if __name__ == "__main__":
    main()
