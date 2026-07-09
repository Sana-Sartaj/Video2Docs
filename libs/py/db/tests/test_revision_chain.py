"""Unit tests over the Alembic script directory — no database needed."""

from alembic.config import Config
from alembic.script import ScriptDirectory

from db.paths import alembic_ini, migrations_dir

EXPECTED_REVISIONS = ["0001", "0002", "0003", "0004", "0005", "0006", "0007"]


def _script_directory() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(migrations_dir()))
    return ScriptDirectory.from_config(config)


def test_paths_exist() -> None:
    assert migrations_dir().is_dir()
    assert alembic_ini().is_file()


def test_single_head() -> None:
    scripts = _script_directory()
    assert len(scripts.get_heads()) == 1, "branched migration history — merge required"


def test_linear_chain_in_expected_order() -> None:
    scripts = _script_directory()
    # walk_revisions yields head -> base
    chain = [rev.revision for rev in scripts.walk_revisions()]
    assert chain == list(reversed(EXPECTED_REVISIONS))


def test_every_revision_has_downgrade() -> None:
    scripts = _script_directory()
    for rev in scripts.walk_revisions():
        module = scripts.get_revision(rev.revision).module
        assert callable(getattr(module, "downgrade", None)), f"{rev.revision} lacks downgrade()"
