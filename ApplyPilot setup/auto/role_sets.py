#!/usr/bin/env python3
"""Role sets: up to three groups of job titles in priority order ("role_sets" in config/settings.json).

  python3 role_sets.py                  -> the sets, and the order the job boards are searched in
  python3 role_sets.py --write-searches -> rewrites the queries: list in config/searches.yaml from the sets

2026-12-06: added. How the priority is used:
  searching  every scan searches every set, round robin (P1 query 1, P2 query 1, P3 query 1, P1 query 2...), so a
             board that starts rate-limiting part way through has still searched each set
  scoring    the scorer takes P1 titles first (settings.role_set_rank), so the daily scoring cap goes to P1 first
  applying   build_queue.py mixes the sets by role_set_weights (default 3:2:1) inside each site group
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from settings import CONFIG, ROLE_SETS, SETTINGS  # noqa: E402

SEARCHES = CONFIG / "searches.yaml"


def round_robin(sets):
    """[(query, priority)] taking one query from each set in turn, highest priority first; duplicates dropped."""
    lists = [[(q, s.get("priority", i + 1)) for q in s.get("queries", [])] for i, s in enumerate(sets)]
    out, seen = [], set()
    for i in range(max(map(len, lists), default=0)):
        for lst in lists:
            if i < len(lst) and lst[i][0].lower() not in seen:
                seen.add(lst[i][0].lower())
                out.append(lst[i])
    return out


def interleave(lists, weights):
    """Merge lists, taking weights[i] items from list i in each turn (3:2:1 -> a a a b b c a a a b b c ...).
    A list that runs out drops out; the order inside each list is kept."""
    lists = [list(x) for x in lists]
    weights = [max(1, int(w)) for w in (list(weights) + [1] * len(lists))[: len(lists)]]
    out, pos = [], [0] * len(lists)
    while any(p < len(lst) for p, lst in zip(pos, lists)):
        for i, lst in enumerate(lists):
            take = lst[pos[i]: pos[i] + weights[i]]
            out += take
            pos[i] += len(take)
    return out


def queries_block(sets):
    """The YAML `queries:` block for searches.yaml, in round-robin order, tier = the set's priority."""
    lines = ["queries:  # written by auto/role_sets.py from role_sets in config/settings.json (round robin)"]
    lines += [f'  - {{query: "{q}", tier: {p}}}' for q, p in round_robin(sets)]
    return "\n".join(lines) + "\n"


def replace_queries(text, block):
    """searches.yaml text with its top-level queries: block (up to the next top-level line) replaced by block."""
    m = re.search(r"^queries:.*?(?=^\S|\Z)", text, re.M | re.S)
    if not m:
        return block + "\n" + text
    rest = text[m.end():]
    return text[: m.start()] + block + ("\n" if rest and not rest.startswith("\n") else "") + rest


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write-searches", action="store_true", help="rewrite queries: in config/searches.yaml")
    a = ap.parse_args()
    if not ROLE_SETS:
        sys.exit('No role sets yet. Add "role_sets" to config/settings.json (see settings.example.json).')
    for s in ROLE_SETS:
        print(f"P{s.get('priority')} {s.get('name', '')}: {', '.join(s.get('queries', []))}  (titles: {s['title_pattern']})")
    print(f"apply mix: {':'.join(str(w) for w in SETTINGS['role_set_weights'][:len(ROLE_SETS)])}")
    block = queries_block(ROLE_SETS)
    if not a.write_searches:
        print("\nsearch order:\n" + block)
        return
    if not SEARCHES.exists():
        sys.exit(f"{SEARCHES} not found: copy config/searches.example.yaml to it first.")
    SEARCHES.write_text(replace_queries(SEARCHES.read_text(), block))
    print(f"wrote {len(round_robin(ROLE_SETS))} queries to {SEARCHES}. Re-run setup.sh to copy it to ~/.applypilot.")


if __name__ == "__main__":
    main()
