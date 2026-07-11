from shellsense.vector_store import get_client, get_or_create_collection, get_embedding_function


def test_embedding_function_is_cached():
    assert get_embedding_function() is get_embedding_function()


def test_get_or_create_collection_is_idempotent(tmp_path):
    client = get_client(tmp_path)
    first = get_or_create_collection(client, "test-collection")
    second = get_or_create_collection(client, "test-collection")
    assert first.name == second.name == "test-collection"


def test_similarity_search_returns_sensible_results(tmp_path):
    client = get_client(tmp_path)
    collection = get_or_create_collection(client, "sample-strings")

    collection.add(
        ids=["git", "pip", "npm"],
        documents=[
            "fatal: refusing to merge unrelated histories in git",
            "pip install fails with a permission denied error",
            "npm ERR! code ENOENT no such file or directory",
        ],
    )

    results = collection.query(
        query_texts=["I got a permission error while installing a python package"],
        n_results=1,
    )

    assert results["ids"][0][0] == "pip"


def test_collection_persists_across_client_instances(tmp_path):
    client_a = get_client(tmp_path)
    get_or_create_collection(client_a, "persisted").add(
        ids=["only"], documents=["bash: command not found"]
    )

    client_b = get_client(tmp_path)
    collection_b = get_or_create_collection(client_b, "persisted")

    assert collection_b.count() == 1
