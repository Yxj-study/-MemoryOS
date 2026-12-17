from __future__ import annotations

import gc
import json
import math
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil

from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel
from memoryos.domain.models import MemoryItem
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import LocalHashEmbeddingProvider


def rss_mb() -> float:
    return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)


def run_scale_tier(n: int, root: Path) -> dict:
    tier_dir = root / f"tier_{n}"
    if tier_dir.exists():
        shutil.rmtree(tier_dir)
    cfg = MemoryOSConfig(data_dir=tier_dir)
    cfg.embedding.backend = "local-hash"
    cfg.embedding.hash_dim = 256
    embedder = LocalHashEmbeddingProvider(model_name="local-hash-256", dimension=256)

    svc = MemoryService(cfg, embedder=embedder)

    base_t = datetime(2020, 1, 1, tzinfo=timezone.utc)
    topics = [
        ("论文实验与交通信号控制", MemoryType.SEMANTIC, ["论文", "交通"]),
        ("具身智能与陪伴小机器人研发", MemoryType.GOAL, ["机器人", "AI"]),
        ("个人阅读笔记与哲学意识探讨", MemoryType.GROWTH, ["意识", "阅读"]),
        ("南京生活与朋友聚餐记录", MemoryType.EPISODIC, ["南京", "生活"]),
        ("工作职业规划与系统架构设计", MemoryType.SEMANTIC, ["职业", "架构"]),
    ]

    # Insert one identifiable "early needle" at index 0 to verify 100k needle-in-haystack recall!
    needle_time = datetime(2020, 1, 2, tzinfo=timezone.utc)
    needle = MemoryItem(
        memory_id=f"mem_needle_{n}",
        memory_type=MemoryType.GOAL,
        content="2020年最早的隐藏目标：希望建造一座个人跨越五十年的开放式记忆图书馆。",
        summary="跨越五十年的记忆图书馆",
        event_time=needle_time,
        source_created_at=needle_time,
        imported_at=needle_time,
        known_at=needle_time,
        valid_from=needle_time,
        importance=0.95,
        privacy_level=PrivacyLevel.PRIVATE,
        tags=["needle", "图书馆"],
        extraction_reason="合成性能测试定位样本",
    )

    t_write0 = time.perf_counter()
    # Stream-write ledger & bulk-insert SQLite in batches of 5,000 for realistic high-throughput import
    batch_size = 5000
    ledger_path = svc.ledger.stream_path("memories")
    id_text_pairs: list[tuple[str, str]] = []

    with open(ledger_path, "a", encoding="utf-8") as lf:
        lf.write(needle.model_dump_json() + "\n")
        svc.db.bulk_upsert_memories([needle])
        id_text_pairs.append((needle.memory_id, f"{needle.summary} {needle.content}"))

        buf: list[MemoryItem] = []
        for i in range(1, n):
            topic_txt, mtype, tags = topics[i % len(topics)]
            dt = base_t + timedelta(minutes=i * 30)
            content = f"[合成数据#{i}] 在第{i}条记录中讨论了{topic_txt}，编号SYN_{i:06d}。"
            item = MemoryItem(
                memory_id=f"mem_syn_{n}_{i:06d}",
                memory_type=mtype,
                content=content,
                summary=f"{topic_txt} #{i}",
                event_time=dt,
                source_created_at=dt,
                imported_at=dt,
                known_at=dt,
                valid_from=dt,
                importance=0.5 + (i % 5) * 0.08,
                privacy_level=PrivacyLevel.PRIVATE,
                tags=tags,
                extraction_reason="合成性能测试记录",
            )
            lf.write(item.model_dump_json() + "\n")
            buf.append(item)
            id_text_pairs.append((item.memory_id, f"{item.summary} {item.content}"))
            if len(buf) >= batch_size:
                svc.db.bulk_upsert_memories(buf)
                buf.clear()
        if buf:
            svc.db.bulk_upsert_memories(buf)
            buf.clear()

    db_ledger_sec = time.perf_counter() - t_write0

    # Atomic FAISS vector indexing
    t_idx0 = time.perf_counter()
    svc.vector_index.rebuild_atomic(id_text_pairs, new_embedder=embedder)
    idx_sec = time.perf_counter() - t_idx0
    total_import_sec = db_ledger_sec + idx_sec
    throughput = round(n / total_import_sec, 1)

    del id_text_pairs
    del svc
    gc.collect()

    # Cold startup measurement (re-open from disk)
    t_boot0 = time.perf_counter()
    svc_cold = MemoryService(cfg, embedder=embedder)
    cold_boot_ms = round((time.perf_counter() - t_boot0) * 1000.0, 2)

    # Retrieval latency benchmark (25 queries including needle-in-haystack)
    queries = [
        "跨越五十年的开放式记忆图书馆",
        "具身智能与陪伴小机器人研发",
        "论文实验与交通信号控制",
        "个人阅读笔记与哲学意识探讨",
        "南京生活与朋友聚餐记录",
    ] * 5
    lats: list[float] = []
    needle_found = False
    for q in queries:
        tq = time.perf_counter()
        hits, _ = svc_cold.retrieval.retrieve(q, top_k=8, record_recall=False)
        lats.append((time.perf_counter() - tq) * 1000.0)
        if q == "跨越五十年的开放式记忆图书馆":
            needle_found = any(h.memory.memory_id == needle.memory_id for h in hits)

    lats.sort()
    p50_ms = round(lats[len(lats) // 2], 2)
    p95_ms = round(lats[min(len(lats) - 1, int(math.ceil(0.95 * len(lats))) - 1)], 2)

    # Duplicate index check
    id_map = svc_cold.vector_index.id_map
    duplicate_index_count = len(id_map) - len(set(id_map))

    # Sizes on disk
    db_mb = round(cfg.db_path.stat().st_size / (1024 * 1024), 2)
    ledger_mb = round(ledger_path.stat().st_size / (1024 * 1024), 2)
    faiss_mb = round((cfg.index_dir / "faiss.index").stat().st_size / (1024 * 1024), 2)
    cur_rss = rss_mb()

    res = {
        "scale": n,
        "dataset_label": "SYNTHETIC_BENCHMARK (local-hash 256d)",
        "db_and_ledger_write_sec": round(db_ledger_sec, 2),
        "faiss_index_build_sec": round(idx_sec, 2),
        "total_import_sec": round(total_import_sec, 2),
        "import_throughput_mem_per_sec": throughput,
        "cold_startup_ms": cold_boot_ms,
        "retrieval_p50_ms": p50_ms,
        "retrieval_p95_ms": p95_ms,
        "early_needle_recalled": needle_found,
        "duplicate_index_entries": duplicate_index_count,
        "sqlite_db_mb": db_mb,
        "jsonl_ledger_mb": ledger_mb,
        "faiss_index_mb": faiss_mb,
        "rss_memory_mb": cur_rss,
    }
    print(f"  [Tier {n:,}] import={total_import_sec:.2f}s ({throughput}/s) | boot={cold_boot_ms}ms | P50={p50_ms}ms P95={p95_ms}ms | needle={needle_found} | DB={db_mb}MB FAISS={faiss_mb}MB RSS={cur_rss}MB")

    # Stability & concurrency checks on 10,000 tier
    if n == 10000:
        rss_start = rss_mb()
        for i in range(150):
            svc_cold.retrieval.retrieve(queries[i % len(queries)], top_k=5, record_recall=False)
        gc.collect()
        rss_end = rss_mb()

        lock_errors = 0
        lock_mu = threading.Lock()

        def worker(tid: int) -> None:
            nonlocal lock_errors
            for step in range(25):
                try:
                    if step % 3 == 0:
                        m = MemoryItem(
                            memory_type=MemoryType.EPISODIC,
                            content=f"并发写入测试 T{tid}-S{step}",
                            summary="并发测试",
                            privacy_level=PrivacyLevel.PRIVATE,
                        )
                        svc_cold.db.upsert_memory(m)
                    else:
                        svc_cold.db.list_memories(limit=20)
                except Exception:
                    with lock_mu:
                        lock_errors += 1

        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(worker, range(8)))

        res["stability_checks"] = {
            "repeated_200_recall_rss_before_mb": rss_start,
            "repeated_200_recall_rss_after_mb": rss_end,
            "rss_drift_mb": round(rss_end - rss_start, 2),
            "concurrent_8threads_200ops_sqlite_lock_errors": lock_errors,
        }

    del svc_cold
    gc.collect()
    shutil.rmtree(tier_dir, ignore_errors=True)
    return res


def main() -> None:
    root = Path(r"E:\MemoryOS\.bench_tmp")
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for tier in (1000, 10000, 100000):
        print(f"Running synthetic benchmark for {tier:,} memories...")
        results.append(run_scale_tier(tier, root))

    shutil.rmtree(root, ignore_errors=True)
    out = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "note": "全部为明确标注的合成测试数据（local-hash 256维）；非真实用户私人数据。",
        "tiers": results,
    }
    out_path = Path(r"E:\MemoryOS\docs\performance_benchmark_results.json")
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved benchmark results to {out_path}")


if __name__ == "__main__":
    main()
