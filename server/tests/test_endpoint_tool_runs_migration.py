import importlib.util
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config


@pytest.mark.no_db
def test_tool_run_upgrade_reuses_module_columns_and_preserves_existing_rows():
    path = Path(__file__).parents[1] / "app/db/migrations/versions/20261012_148_endpoint_tool_runs.py"
    assert path.exists()
    spec = importlib.util.spec_from_file_location("tool_run_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "148" and module.down_revision == "147"
    class Recorder:
        def __init__(self): self.columns = []; self.tables = []
        def add_column(self, table, column): self.columns.append((table, column.name))
        def create_table(self, table, *args): self.tables.append(table)
        def create_index(self, *args, **kwargs): pass
        def drop_constraint(self, *args, **kwargs): pass
        def create_check_constraint(self, *args, **kwargs): pass
    recorder = Recorder()
    module.op = recorder
    module.upgrade()
    assert recorder.columns == [("endpoint_operation_links", "context_profile"), ("endpoint_operation_links", "endpoint_collection_ref")]
    assert recorder.tables == ["endpoint_tool_runs"]
    with pytest.raises(RuntimeError): module.downgrade()


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("starting_revision", "column_additions"),
    [("167_endpoint_tool_delivery", 0), ("170", 1), ("171_endpoint_tool_delivery", 0)],
)
def test_delivery_snapshot_upgrade_from_each_deployed_revision(
    starting_revision, column_additions, monkeypatch,
):
    server = Path(__file__).parents[1]
    output = StringIO()
    # An ini file would reconfigure logging for the entire pytest process.
    config = Config(output_buffer=output)
    config.set_main_option("script_location", str(server / "app/db/migrations"))
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost/unused_offline")

    command.upgrade(config, f"{starting_revision}:head", sql=True)

    sql = output.getvalue()
    assert sql.count("ALTER TABLE endpoint_tool_runs ADD COLUMN delivery_snapshot_json") == column_additions
    assert "DROP COLUMN delivery_snapshot_json" not in sql
    if starting_revision != "171_endpoint_tool_delivery":
        assert "'171_endpoint_tool_delivery'" in sql


@pytest.mark.no_db
def test_delivery_snapshot_migration_adds_one_nullable_column(monkeypatch):
    from unittest.mock import Mock

    path = Path(__file__).parents[1] / "app/db/migrations/versions/20261204_167_endpoint_tool_delivery.py"
    spec = importlib.util.spec_from_file_location("delivery_snapshot_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    recorder = Mock()
    monkeypatch.setattr(module, "op", recorder)
    module.upgrade()
    table, column = recorder.add_column.call_args.args
    assert (module.revision, module.down_revision) == ("167_endpoint_tool_delivery", "166")
    assert (table, column.name, column.nullable) == ("endpoint_tool_runs", "delivery_snapshot_json", True)
    module.downgrade()
    recorder.drop_column.assert_called_once_with("endpoint_tool_runs", "delivery_snapshot_json")
