from shellsense.error_kb.loader import _read_bundled_entries, load_error_kb


def test_bundled_entries_have_required_fields():
    entries = _read_bundled_entries()
    assert len(entries) >= 20
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids)), "entry ids must be unique"


def test_load_error_kb_builds_collection_once(tmp_path):
    collection = load_error_kb(tmp_path)
    expected_count = len(_read_bundled_entries())
    assert collection.count() == expected_count

    # Calling again should reuse the existing collection, not duplicate entries.
    collection_again = load_error_kb(tmp_path)
    assert collection_again.count() == expected_count


def test_load_error_kb_is_queryable(tmp_path):
    collection = load_error_kb(tmp_path)
    results = collection.query(
        query_texts=["fatal: refusing to merge unrelated histories"], n_results=1
    )
    assert results["ids"][0][0] == "git-unrelated-histories"
