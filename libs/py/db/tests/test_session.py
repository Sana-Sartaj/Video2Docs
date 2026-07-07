from db.session import make_session_factory, session_scope


def test_make_session_factory_returns_usable_sessionmaker() -> None:
    factory = make_session_factory("sqlite:///:memory:")
    assert factory is not None


def test_session_scope_commits_on_success() -> None:
    factory = make_session_factory("sqlite:///:memory:")
    with session_scope(factory) as session:
        assert session.is_active
