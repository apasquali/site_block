from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validate_domains import (
    comment_invalid_domains,
    find_invalid_domains,
    load_tlds,
    main,
    validate_domain,
)


def test_load_tlds_is_cached(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b"# test list\nCOM\n"

    calls = []

    def fake_urlopen(url, timeout):
        calls.append((url, timeout))
        return Response()

    monkeypatch.setattr("validate_domains.urllib.request.urlopen", fake_urlopen)
    load_tlds.cache_clear()
    try:
        first = load_tlds()
        second = load_tlds()
    finally:
        load_tlds.cache_clear()

    assert first == {"COM"}
    assert second is first
    assert calls == [("https://data.iana.org/TLD/tlds-alpha-by-domain.txt", 20)]


def test_validate_domain_rejects_invalid_examples():
    tlds = {"COM", "ONION"}
    assert validate_domain("example.com", tlds) == []
    assert validate_domain("-example.com", tlds) != []
    assert validate_domain("example-.com", tlds) != []
    assert validate_domain("example..com", tlds) != []
    assert validate_domain("example.com.", tlds) != []
    assert validate_domain("example", tlds) != []
    assert validate_domain("exa_mple.com", tlds) == []
    assert validate_domain("example.c", tlds) != []
    assert validate_domain("example.onion", tlds) == []
    assert validate_domain("my_domain.example.com", tlds) == []


def test_comment_invalid_domains_preserves_entries_with_reasons(tmp_path, monkeypatch):
    domain_file = tmp_path / "list.domains"
    domain_file.write_text(
        "bad..example.com\n"
        "bad.example.zzz\n"
        "example.com\n"
        "# already commented\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("validate_domains.load_tlds", lambda: {"COM"})

    assert comment_invalid_domains(tmp_path) == 2
    assert domain_file.read_text(encoding="utf-8") == (
        "# disabled [improper domain formatting (consecutive dots)]: bad..example.com\n"
        "# disabled [bad TLD]: bad.example.zzz\n"
        "example.com\n"
        "# already commented\n"
    )
    assert comment_invalid_domains(tmp_path) == 0
    assert find_invalid_domains(tmp_path) == []


def test_main_reports_invalid_entries_without_exiting(tmp_path, monkeypatch, capsys):
    domain_file = tmp_path / "list.domains"
    domain_file.write_text("bad.example.zzz\n", encoding="utf-8")
    monkeypatch.setattr("validate_domains.load_tlds", lambda: {"COM"})

    main([], root=tmp_path)

    output = capsys.readouterr().out
    assert "Found 1 invalid domain entries:" in output
    assert "list.domains:1: bad.example.zzz -> tld" in output
    assert "All domain entries passed validation." not in output


def test_all_domains_in_blocklists_are_valid():
    root = Path(__file__).resolve().parents[1]
    invalid = find_invalid_domains(root)
    assert not invalid, (
        "Found invalid domains:\n"
        + "\n".join(
            f"{path.name}:{line}: {domain} -> {', '.join(errors)}"
            for path, line, domain, errors in invalid[:20]
        )
    )
