#!/usr/bin/env python3
import argparse
import re
import sqlite3
import time
from pathlib import Path

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH      = PROJECT_ROOT / "database" / "speech_topics.db"
SPEECH_ROOT  = PROJECT_ROOT / "data" / "speaker-data" / "UNGDC_1946-2025" / "TXT"
VOTING_CSV   = PROJECT_ROOT / "data" / "voting-data" / "2026_02_06_ga_voting.csv"

OLLAMA_URL        = "http://localhost:11434/api/generate"
MODEL_NAME        = "llama3.1:8b"
MAX_SPEECH_CHARS  = 6000
TITLES_PER_CALL   = 30

STOPWORDS = frozenset({
    "the", "of", "and", "in", "to", "for", "on", "a", "an", "by", "with",
    "from", "or", "as", "at", "into", "upon", "about", "through", "between", "among",
    "its", "their", "this", "that", "other", "all", "not", "no",
    "be", "is", "are", "was", "were", "been", "has", "have", "had",
    "united", "nations", "general", "assembly", "resolution", "report",
    "secretary", "special", "committee", "international", "question",
    "programme", "activities", "implementation", "session", "item",
    "measures", "situation", "related", "including", "particular",
    "development", "countries",
})

_WORD_RE = re.compile(r"[a-z]{3,}")


def connect_db():
    return sqlite3.connect(str(DB_PATH))


def create_tables(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS speech_summaries (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            country_code     TEXT    NOT NULL,
            session_id       INTEGER NOT NULL,
            resolution_title TEXT    NOT NULL,
            summary          TEXT,
            relevant         INTEGER NOT NULL DEFAULT 1,
            created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
            UNIQUE(country_code, session_id, resolution_title)
        )
    """)
    conn.commit()


def fetch_processed_titles(conn, cc, sid):
    rows = conn.execute(
        "SELECT resolution_title FROM speech_summaries WHERE country_code=? AND session_id=?",
        (cc, sid)
    ).fetchall()
    return {r[0] for r in rows}


def save_summary(conn, cc, sid, title, summary, relevant, replace=False):
    verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
    conn.execute(f"""
        {verb} INTO speech_summaries
            (country_code, session_id, resolution_title, summary, relevant)
        VALUES (?, ?, ?, ?, ?)
    """, (cc, sid, title, summary, 1 if relevant else 0))


def filter_titles_by_keywords(titles, speech_lower):
    candidates = []
    filtered_out = []
    for title in titles:
        keywords = [w for w in _WORD_RE.findall(title.lower()) if w not in STOPWORDS]
        if not keywords or any(kw in speech_lower for kw in keywords):
            candidates.append(title)
        else:
            filtered_out.append(title)
    return candidates, filtered_out


def query_ollama(prompt, num_predict=1024):
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": num_predict},
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=300)
        return resp.json().get("response", "").strip()
    except Exception as e:
        print(f"  Ollama error: {e}")
        return None


def make_prompt(speech_text, titles):
    numbered = "\n".join(f"  {i+1}. \"{t}\"" for i, t in enumerate(titles))
    return f"""For each resolution title below, output exactly one line per title:
- If the speech is relevant: <number>: yes | <brief neutral summary in third person, max 50 words>
- If not relevant: <number>: no

TITLES:
{numbered}

SPEECH:
\"\"\"
{speech_text[:MAX_SPEECH_CHARS]}
\"\"\"

RESPONSE (one line per title, no other text):"""


def parse_llm_response(raw, n_titles):
    results = []
    for line in raw.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if ": yes |" in line:
            summary = line.split(": yes |", 1)[1].strip()
            results.append({"relevant": True, "summary": summary})
        elif ": no" in line:
            results.append({"relevant": False, "summary": None})
    return results if len(results) == n_titles else None


def load_speech_files():
    speeches = {}
    for fp in sorted(SPEECH_ROOT.rglob("*.txt")):
        parts = fp.stem.split("_")
        if len(parts) == 3:
            cc, sid_str, _ = parts
            speeches[(cc, int(sid_str))] = fp.read_text(encoding="utf-8")
    return speeches


def load_voting_tasks(available_speeches):
    df = pd.read_csv(str(VOTING_CSV), low_memory=False)
    df["title"] = df["title"].str.replace(r" : resolution.*$", "", regex=True).str.strip()
    df = df.dropna(subset=["ms_code", "session", "title"])
    df["session"] = df["session"].astype(int)
    df = df[df["ms_vote"] != "A"]
    df = df[df["title"].str.len() > 50]
    mask = [(cc, sid) in available_speeches for cc, sid in zip(df["ms_code"], df["session"])]
    df = df[mask]
    return df[["ms_code", "session", "title"]].drop_duplicates()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Re-process already stored rows")
    args = parser.parse_args()

    conn = connect_db()
    create_tables(conn)

    speeches = load_speech_files()
    tasks = load_voting_tasks(set(speeches.keys()))
    groups = tasks.groupby(["ms_code", "session"])["title"].apply(list).to_dict()
    total = len(groups)

    try:
        for gi, ((cc, sid), all_titles) in enumerate(groups.items()):
            print(f"[{gi+1}/{total}] {cc} s{sid} ({len(all_titles)} titles)", flush=True)

            if args.force:
                pending = all_titles
            else:
                already_done = fetch_processed_titles(conn, cc, sid)
                pending = [t for t in all_titles if t not in already_done]

            if not pending:
                continue

            speech_text = speeches[(cc, sid)]
            candidates, filtered_out = filter_titles_by_keywords(pending, speech_text.lower())

            for title in filtered_out:
                save_summary(conn, cc, sid, title, None, False, replace=args.force)
            if filtered_out:
                conn.commit()

            for chunk_start in range(0, len(candidates), TITLES_PER_CALL):
                chunk = candidates[chunk_start:chunk_start + TITLES_PER_CALL]

                t0 = time.perf_counter()
                raw = query_ollama(make_prompt(speech_text, chunk),
                                   num_predict=max(2048, len(chunk) * 300))
                elapsed = time.perf_counter() - t0

                results = parse_llm_response(raw, len(chunk)) if raw else None
                if results is None:
                    print(f"  parse/LLM fail ({elapsed:.1f}s)")
                    continue

                n_relevant = 0
                for j, title in enumerate(chunk):
                    if j < len(results):
                        r = results[j]
                    else:
                        r = {"relevant": False, "summary": None}
                    save_summary(conn, cc, sid, title, r["summary"], r["relevant"], replace=args.force)
                    if r["relevant"]:
                        n_relevant += 1

                conn.commit()
                print(f"  {n_relevant}/{len(chunk)} relevant ({elapsed:.1f}s)")

    except KeyboardInterrupt:
        print("Interrupted.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
