# -*- coding: utf-8 -*-
"""
사람인 전수 v2 — 원본 응답(gzip JSON)에서 공고 단위 표를 만든다

  입력: 02_원자료\\전수v2_원본응답\\raw\\*.jsonl.gz, state.json (collect_v2_all.py 산출)
  처리: 모든 필드를 점 이름으로 펼침(position.title, salary.name, read-cnt …) → 공고 id로 중복 제거(가장 나중에 받은 것)
        타임스탬프는 한국시간 날짜·시각 열을 덧붙임
  산출: 02_원자료\\사람인_전수v2_<스냅샷 날짜>.csv       공고 단위 전 필드
        02_원자료\\사람인_전수v2_필드사전.csv             열 이름·채워진 비율·예시 값
        02_원자료\\사람인_전수v2_구간점검.csv             게시일 구간별 API total 대 실제 받은 고유 공고
  실행: py -X utf8 build_v2_table.py            (--dir <원본 폴더> 로 다른 폴더를 읽을 수 있음)
        py -X utf8 build_v2_table.py --v3       (전수 v3: 전수v3_원본응답 → 사람인_전수v3_<날짜>.csv 등)
"""
import csv
import datetime
import glob
import gzip
import json
import os
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
KST = datetime.timezone(datetime.timedelta(hours=9))
VER = "v3" if "--v3" in sys.argv else "v2"     # --v3: collect_v3_all.py 산출(전수v3_원본응답 → 사람인_전수v3_*)
SRC = sys.argv[sys.argv.index("--dir") + 1] if "--dir" in sys.argv else os.path.join(
    os.path.dirname(HERE), "02_원자료", "전수%s_원본응답" % VER)
OUT_DIR = os.path.join(os.path.dirname(HERE), "02_원자료") if "--dir" not in sys.argv else SRC
TS_COLS = ("posting-timestamp", "modification-timestamp", "opening-timestamp", "expiration-timestamp")


def read_lines(path):
    """gzip 끝이 잘렸어도(실행 중 멈춤) 읽을 수 있는 데까지 읽는다."""
    out = []
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    out.append(json.loads(line))
    except (EOFError, OSError, zlib.error, json.JSONDecodeError) as exc:
        print("  (%s: 끝부분 %s — 읽은 %d줄까지 사용)" % (os.path.basename(path), type(exc).__name__, len(out)))
    return out


def flatten(obj, prefix=""):
    flat = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            flat.update(flatten(v, "%s.%s" % (prefix, k) if prefix else k))
    elif isinstance(obj, list):
        flat[prefix] = json.dumps(obj, ensure_ascii=False)
    else:
        flat[prefix] = "" if obj is None else str(obj)
    return flat


def main():
    files = sorted(glob.glob(os.path.join(SRC, "raw", "*.jsonl.gz")) + glob.glob(os.path.join(SRC, "*.jsonl.gz")))
    state = json.load(open(os.path.join(SRC, "state.json"), encoding="utf-8"))
    print("원본 파일 %d개, 수집 %s" % (len(files), "완료" if state.get("finished") else "진행 중"))
    best, pages, in_window = {}, 0, {}
    for f in files:
        for rec in read_lines(f):
            pages += 1
            for j in rec.get("job", []):
                jid = str(j.get("id", ""))
                if not jid:
                    continue
                row = flatten(j)
                row["_fetched_at"], row["_window"] = rec["fetched_at"], "%d-%d" % tuple(rec["window"])
                if jid not in best or best[jid]["_fetched_at"] <= rec["fetched_at"]:
                    best[jid] = row
                in_window.setdefault(tuple(rec["window"]), set()).add(jid)
    for row in best.values():
        for c in TS_COLS:
            v = row.get(c, "")
            if v.isdigit():
                row[c.replace("-timestamp", "_kst")] = datetime.datetime.fromtimestamp(int(v), KST).strftime(
                    "%Y-%m-%d %H:%M")
    cols = sorted({k for r in best.values() for k in r}, key=lambda k: (k.startswith("_"), k))
    snap = datetime.datetime.fromtimestamp(state["snapshot_end"], KST).strftime("%y%m%d")
    out = os.path.join(OUT_DIR, "사람인_전수%s_%s.csv" % (VER, snap))
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in best.values():
            w.writerow(r)

    # 필드 사전
    n = len(best)
    with open(os.path.join(OUT_DIR, "사람인_전수%s_필드사전.csv" % VER), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["열", "채워진 공고", "채워진 비율(%)", "예시"])
        for c in cols:
            vals = [r.get(c, "") for r in best.values()]
            filled = [v for v in vals if v not in ("", "[]")]
            w.writerow([c, len(filled), round(len(filled) / n * 100, 1) if n else 0, (filled[0] if filled else "")[:80]])

    # 구간 점검: 끝난 구간마다 API total 대 받은 고유 공고
    rows = []
    for d in state.get("done", []):
        got = len(in_window.get((d["a"], d["b"]), set()))
        rows.append([d["a"], d["b"], datetime.datetime.fromtimestamp(d["a"], KST).strftime("%Y-%m-%d %H:%M"),
                     datetime.datetime.fromtimestamp(d["b"], KST).strftime("%Y-%m-%d %H:%M"), d["total"],
                     d.get("rows", d.get("uniq")), got,      # v3 state는 rows 대신 uniq(구간 고유 공고)
                     round(got / d["total"] * 100, 1) if d["total"] else ""])
    with open(os.path.join(OUT_DIR, "사람인_전수%s_구간점검.csv" % VER), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["a", "b", "시작", "끝", "API total", "받은 행", "고유 공고", "고유/total(%)"])
        w.writerows(rows)
    tot = sum(r[4] for r in rows)
    got = sum(r[6] for r in rows)
    print("받은 쪽 %d, 고유 공고 %d, 열 %d개 → %s" % (pages, n, len(cols), out))
    print("끝난 구간 %d개: API total 합 %d, 구간별 고유 공고 합 %d (%.1f%%)" % (
        len(rows), tot, got, got / tot * 100 if tot else 0))


if __name__ == "__main__":
    main()
