from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from typer.testing import CliRunner

from memoryos.cli.main import app


def test_cli_full_migration_lifecycle(tmp_path: Path):
    runner = CliRunner()
    src_dir = tmp_path / "pc_old"
    dst_dir = tmp_path / "pc_new_blank"
    export_pkg = tmp_path / "digital_memory_pack.mosenc"

    # Prepare sample ChatGPT conversations.json
    sample_cgpt = tmp_path / "chatgpt_export.json"
    t_2026 = datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc).timestamp()
    sample_cgpt.write_text(
        json.dumps(
            [
                {
                    "id": "cli-conv-001",
                    "title": "CLI迁移实测对话",
                    "create_time": t_2026,
                    "update_time": t_2026,
                    "current_node": "n1",
                    "mapping": {
                        "n1": {
                            "id": "n1",
                            "parent": None,
                            "children": [],
                            "message": {
                                "id": "n1",
                                "author": {"role": "user"},
                                "create_time": t_2026,
                                "content": {"parts": ["我希望十年后依然能通过MemoryOS和2026年的自己对话。"]},
                            },
                        }
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 1. import
    r_imp = runner.invoke(
        app,
        ["import", "--source", str(sample_cgpt), "--type", "chatgpt", "--data-dir", str(src_dir), "--embedding-backend", "local-hash"],
    )
    assert r_imp.exit_code == 0, r_imp.stdout
    assert json.loads(r_imp.stdout)["conversations_imported"] == 1

    # 2. export encrypted package
    r_exp = runner.invoke(
        app,
        ["export", "--output", str(export_pkg), "--data-dir", str(src_dir), "--encrypt", "--passphrase", "CLI-Secret-2026"],
    )
    assert r_exp.exit_code == 0, r_exp.stdout
    assert export_pkg.exists()

    # 3. restore into completely blank new-PC directory
    r_res = runner.invoke(
        app,
        [
            "restore",
            "--archive",
            str(export_pkg),
            "--target-dir",
            str(dst_dir),
            "--passphrase",
            "CLI-Secret-2026",
            "--embedding-backend",
            "local-hash",
        ],
    )
    assert r_res.exit_code == 0, r_res.stdout
    res_json = json.loads(r_res.stdout)
    assert res_json["manifest_verified"] is True
    assert res_json["db_rebuilt"]["conversations"] == 1
    assert res_json["db_rebuilt"]["memories"] >= 1

    # 4. verify & migrate & rebuild-index (new dim 384) & status on restored machine
    r_ver = runner.invoke(app, ["verify", "--data-dir", str(dst_dir)])
    assert r_ver.exit_code == 0, r_ver.stdout
    assert json.loads(r_ver.stdout)["manifest_ok"] is True

    r_mig = runner.invoke(app, ["migrate", "--data-dir", str(dst_dir)])
    assert r_mig.exit_code == 0, r_mig.stdout

    r_reb = runner.invoke(
        app,
        ["rebuild-index", "--data-dir", str(dst_dir), "--embedding-backend", "local-hash", "--hash-dim", "384"],
    )
    assert r_reb.exit_code == 0, r_reb.stdout
    assert json.loads(r_reb.stdout)["vector_index"]["dimension"] == 384

    r_st = runner.invoke(app, ["status", "--data-dir", str(dst_dir)])
    assert r_st.exit_code == 0, r_st.stdout
    st_json = json.loads(r_st.stdout)
    assert st_json["conversations"] == 1
    assert st_json["embedding_dim"] == 384
