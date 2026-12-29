"""Tests for zotero_arxiv_daily.executor: normalize_path_patterns, filter_corpus, fetch_zotero_corpus, E2E."""

import json
from datetime import datetime

import pytest
from omegaconf import OmegaConf

from zotero_arxiv_daily.executor import Executor, normalize_path_patterns
from zotero_arxiv_daily.protocol import CorpusPaper


# ---------------------------------------------------------------------------
# normalize_path_patterns — migrated from test_include_path.py
# ---------------------------------------------------------------------------


def test_normalize_path_patterns_rejects_single_string_for_include_path():
    with pytest.raises(TypeError, match="config.zotero.include_path must be a list"):
        normalize_path_patterns("2026/survey/**", "include_path")


def test_normalize_path_patterns_accepts_list_config_for_include_path():
    include_path = OmegaConf.create(["2026/survey/**", "2026/reading-group/**"])
    assert normalize_path_patterns(include_path, "include_path") == [
        "2026/survey/**",
        "2026/reading-group/**",
    ]


def test_normalize_path_patterns_rejects_single_string_for_ignore_path():
    with pytest.raises(TypeError, match="config.zotero.ignore_path must be a list"):
        normalize_path_patterns("archive/**", "ignore_path")


def test_normalize_path_patterns_accepts_list_config_for_ignore_path():
    ignore_path = OmegaConf.create(["archive/**", "2025/**"])
    assert normalize_path_patterns(ignore_path, "ignore_path") == ["archive/**", "2025/**"]


def test_normalize_path_patterns_accepts_empty_list():
    assert normalize_path_patterns([], "ignore_path") == []


def test_normalize_path_patterns_accepts_none():
    assert normalize_path_patterns(None, "include_path") is None


# ---------------------------------------------------------------------------
# filter_corpus — migrated from test_include_path.py
# ---------------------------------------------------------------------------


def _make_executor(include_patterns=None, ignore_patterns=None):
    executor = Executor.__new__(Executor)
    executor.include_path_patterns = normalize_path_patterns(include_patterns, "include_path") if include_patterns else None
    executor.ignore_path_patterns = normalize_path_patterns(ignore_patterns, "ignore_path") if ignore_patterns else None
    return executor


def test_filter_corpus_matches_any_path_against_any_pattern():
    executor = _make_executor(include_patterns=["2026/survey/**", "2026/reading-group/**"])
    corpus = [
        CorpusPaper(title="Survey Paper", abstract="", added_date=datetime(2026, 1, 1), paths=["2026/survey/topic-a", "archive/misc"]),
        CorpusPaper(title="Reading Group Paper", abstract="", added_date=datetime(2026, 1, 2), paths=["notes/inbox", "2026/reading-group/week-1"]),
        CorpusPaper(title="Excluded Paper", abstract="", added_date=datetime(2026, 1, 3), paths=["2025/other/topic"]),
    ]
    filtered = executor.filter_corpus(corpus)
    assert [p.title for p in filtered] == ["Survey Paper", "Reading Group Paper"]


def test_filter_corpus_excludes_papers_matching_ignore_path():
    executor = _make_executor(ignore_patterns=["archive/**", "2025/**"])
    corpus = [
        CorpusPaper(title="Active Paper", abstract="", added_date=datetime(2026, 1, 1), paths=["2026/survey/topic-a"]),
        CorpusPaper(title="Archived Paper", abstract="", added_date=datetime(2026, 1, 2), paths=["archive/misc"]),
        CorpusPaper(title="Old Paper", abstract="", added_date=datetime(2026, 1, 3), paths=["2025/other/topic"]),
    ]
    filtered = executor.filter_corpus(corpus)
    assert [p.title for p in filtered] == ["Active Paper"]


def test_filter_corpus_ignore_path_takes_precedence_over_include_path():
    executor = _make_executor(include_patterns=["2026/**"], ignore_patterns=["2026/ignore/**"])
    corpus = [
        CorpusPaper(title="Included Paper", abstract="", added_date=datetime(2026, 1, 1), paths=["2026/survey/topic-a"]),
        CorpusPaper(title="Ignored Paper", abstract="", added_date=datetime(2026, 1, 2), paths=["2026/ignore/topic-b"]),
    ]
    filtered = executor.filter_corpus(corpus)
    assert [p.title for p in filtered] == ["Included Paper"]


def test_filter_corpus_no_filters_returns_all():
    executor = _make_executor()
    corpus = [
        CorpusPaper(title="Paper A", abstract="", added_date=datetime(2026, 1, 1), paths=["foo"]),
        CorpusPaper(title="Paper B", abstract="", added_date=datetime(2026, 1, 2), paths=["bar"]),
    ]
    filtered = executor.filter_corpus(corpus)
    assert filtered == corpus


# ---------------------------------------------------------------------------
# fetch_zotero_corpus
# ---------------------------------------------------------------------------


def test_fetch_zotero_corpus(config, monkeypatch):
    from tests.canned_responses import make_stub_zotero_client

    stub_zot = make_stub_zotero_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *a, **kw: stub_zot)

    executor = Executor.__new__(Executor)
    executor.config = config
    corpus = executor.fetch_zotero_corpus()

    assert len(corpus) == 2
    assert corpus[0].title == "Stub Paper 1"
    assert "survey/topic-a" in corpus[0].paths[0]


def test_fetch_zotero_corpus_paper_with_zero_collections(config, monkeypatch):
    from tests.canned_responses import make_stub_zotero_client

    items = [
        {
            "data": {
                "title": "No Collection Paper",
                "abstractNote": "Abstract.",
                "dateAdded": "2026-03-01T00:00:00Z",
                "collections": [],
            }
        }
    ]
    stub_zot = make_stub_zotero_client(items=items)
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *a, **kw: stub_zot)

    executor = Executor.__new__(Executor)
    executor.config = config
    corpus = executor.fetch_zotero_corpus()

    assert len(corpus) == 1
    assert corpus[0].paths == []


# ---------------------------------------------------------------------------
# E2E: Executor.run()
# ---------------------------------------------------------------------------


@pytest.fixture
def delivery_files(monkeypatch, tmp_path):
    receipt = tmp_path / "delivery.txt"
    manifest = tmp_path / "papers.json"
    monkeypatch.setenv("DAILY_RECEIPT", str(receipt))
    monkeypatch.setenv("DAILY_MANIFEST", str(manifest))
    monkeypatch.setenv("DAILY_DATE", "2026-12-29")
    return receipt, manifest


@pytest.mark.parametrize(
    "url,pdf_url,arxiv_id",
    [
        ("https://arxiv.org/abs/2612.12345v2", "https://arxiv.org/pdf/2612.12345v2", "2612.12345"),
        ("https://example.org/preprint", None, None),
    ],
)
def test_run_end_to_end(config, monkeypatch, delivery_files, url, pdf_url, arxiv_id):
    """Full pipeline: Zotero fetch -> filter -> retrieve -> rerank -> TLDR -> email."""
    import smtplib
    from email import message_from_string, policy
    from types import SimpleNamespace

    from omegaconf import open_dict

    from tests.canned_responses import (
        make_sample_paper,
        make_stub_openai_client,
        make_stub_smtp,
        make_stub_zotero_client,
    )

    # Config: source=["arxiv"], reranker="api", send_empty=false
    with open_dict(config):
        config.executor.source = ["arxiv"]
        config.executor.reranker = "api"
        config.executor.send_empty = False
        config.executor.max_paper_num = 1
        config.email.sender_password = "fake-smtp-password"
    receipt, manifest = delivery_files

    # 1. Stub pyzotero
    stub_zot = make_stub_zotero_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *a, **kw: stub_zot)

    # 2. Stub OpenAI (for reranker + TLDR/affiliations)
    stub_client = make_stub_openai_client()
    # Rank the second candidate first so slicing the retrieval list would fail.
    embed = stub_client.embeddings.create

    def embeddings(**kwargs):
        response = embed(**kwargs)
        if kwargs["input"][0] == "Unrelated abstract":
            response.data[0].embedding = [-0.1, -0.2, -0.3]
        return response

    monkeypatch.setattr(stub_client.embeddings, "create", embeddings)
    # Exercise the stubbed LLM without downloading a tokenizer vocabulary.
    tokenizer = SimpleNamespace(encode=list, decode="".join)
    monkeypatch.setattr("zotero_arxiv_daily.protocol.tiktoken.encoding_for_model", lambda _: tokenizer)
    monkeypatch.setattr("zotero_arxiv_daily.executor.OpenAI", lambda **kw: stub_client)
    monkeypatch.setattr("zotero_arxiv_daily.reranker.api.OpenAI", lambda **kw: stub_client)
    retrieved = [
        make_sample_paper(title="E2E Paper 1", abstract="Unrelated abstract"),
        make_sample_paper(
            title="E2E Paper 2",
            url=url,
            pdf_url=pdf_url,
            abstract="视频生成摘要",
            full_text="Private full text excluded from the daily manifest",
        ),
    ]

    # Import to register the arxiv retriever
    import zotero_arxiv_daily.retriever.arxiv_retriever  # noqa: F401

    from zotero_arxiv_daily.retriever.base import registered_retrievers

    monkeypatch.setattr(
        registered_retrievers["arxiv"],
        "retrieve_papers",
        lambda self: retrieved,
    )

    # 4. Stub SMTP
    sent = []

    class Accept(make_stub_smtp(sent)):
        def sendmail(self, *args):
            assert not receipt.exists()
            assert not manifest.exists()
            super().sendmail(*args)

    monkeypatch.setattr(smtplib, "SMTP", Accept)

    # 5. Stub sleep (reranker/retriever)
    monkeypatch.setattr("zotero_arxiv_daily.retriever.base.sleep", lambda _: None)

    # 6. Run
    executor = Executor(config)
    enriched = []
    monkeypatch.setattr(executor.retrievers["arxiv"], "enrich", enriched.append)
    executor.run()

    # Assertions
    assert len(enriched) == 1
    assert enriched[0].score == max(p.score for p in retrieved)
    assert receipt.read_text() == "SMTP accepted\n"
    assert len(sent) == 1, "Email should have been sent"
    _, _, email_body = sent[0]
    assert "text/html" in email_body
    html = message_from_string(email_body, policy=policy.default).get_content()
    assert "E2E Paper 2" in html and "E2E Paper 1" not in html
    # Compare the entire payload to forbid extra fields such as score or full text.
    raw = manifest.read_text(encoding="utf-8")
    assert json.loads(raw) == {
        "schema_version": 1,
        "date": "2026-12-29",
        "count": 1,
        "papers": [{
            "arxiv_id": arxiv_id,
            "source": "arxiv",
            "title": "E2E Paper 2",
            "authors": ["Author A", "Author B", "Author C"],
            "url": url,
            "pdf_url": pdf_url,
            "abstract": "视频生成摘要",
            "tldr": enriched[0].tldr,
        }],
    }
    assert enriched[0].tldr and enriched[0].tldr != enriched[0].abstract
    for private_value in (
        enriched[0].full_text, config.email.sender, config.email.receiver,
        config.email.sender_password, config.zotero.api_key, config.llm.api.key, config.reranker.api.key,
    ):
        assert private_value not in raw


def test_smtp_rejection_does_not_create_receipt(config, monkeypatch, delivery_files):
    import smtplib
    from tests.canned_responses import make_sample_corpus, make_stub_smtp

    config.executor.send_empty = True
    receipt, manifest = delivery_files
    executor = Executor(config)
    monkeypatch.setattr(executor, "fetch_zotero_corpus", make_sample_corpus)
    monkeypatch.setattr(executor.retrievers["arxiv"], "retrieve_papers", lambda: [])

    class Reject(make_stub_smtp([])):
        def sendmail(self, *_):
            assert not manifest.exists()
            raise smtplib.SMTPDataError(550, b"Rejected")

    monkeypatch.setattr(smtplib, "SMTP", Reject)
    with pytest.raises(smtplib.SMTPDataError):
        executor.run()
    assert not receipt.exists()
    assert not manifest.exists()


def test_run_no_papers_send_empty_false(config, monkeypatch, delivery_files):
    """When no papers are found and send_empty=false, no email is sent."""
    import smtplib

    from omegaconf import open_dict

    from tests.canned_responses import make_stub_openai_client, make_stub_smtp, make_stub_zotero_client

    with open_dict(config):
        config.executor.source = ["arxiv"]
        config.executor.reranker = "api"
        config.executor.send_empty = False

    stub_zot = make_stub_zotero_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *a, **kw: stub_zot)

    stub_client = make_stub_openai_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.OpenAI", lambda **kw: stub_client)
    monkeypatch.setattr("zotero_arxiv_daily.reranker.api.OpenAI", lambda **kw: stub_client)

    import zotero_arxiv_daily.retriever.arxiv_retriever  # noqa: F401

    from zotero_arxiv_daily.retriever.base import registered_retrievers

    monkeypatch.setattr(registered_retrievers["arxiv"], "retrieve_papers", lambda self: [])

    sent = []
    monkeypatch.setattr(smtplib, "SMTP", make_stub_smtp(sent))
    monkeypatch.setattr("zotero_arxiv_daily.retriever.base.sleep", lambda _: None)

    executor = Executor(config)
    executor.run()

    assert len(sent) == 0, "No email should be sent when no papers and send_empty=false"
    receipt, manifest = delivery_files
    assert not receipt.exists()
    assert not manifest.exists()


def test_run_no_papers_send_empty_true(config, monkeypatch, delivery_files):
    """When no papers are found and send_empty=true, empty email is sent."""
    import smtplib

    from omegaconf import open_dict

    from tests.canned_responses import make_stub_openai_client, make_stub_smtp, make_stub_zotero_client

    with open_dict(config):
        config.executor.source = ["arxiv"]
        config.executor.reranker = "api"
        config.executor.send_empty = True

    stub_zot = make_stub_zotero_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.zotero.Zotero", lambda *a, **kw: stub_zot)

    stub_client = make_stub_openai_client()
    monkeypatch.setattr("zotero_arxiv_daily.executor.OpenAI", lambda **kw: stub_client)
    monkeypatch.setattr("zotero_arxiv_daily.reranker.api.OpenAI", lambda **kw: stub_client)

    import zotero_arxiv_daily.retriever.arxiv_retriever  # noqa: F401

    from zotero_arxiv_daily.retriever.base import registered_retrievers

    monkeypatch.setattr(registered_retrievers["arxiv"], "retrieve_papers", lambda self: [])

    sent = []
    monkeypatch.setattr(smtplib, "SMTP", make_stub_smtp(sent))
    monkeypatch.setattr("zotero_arxiv_daily.retriever.base.sleep", lambda _: None)

    executor = Executor(config)
    executor.run()

    assert len(sent) == 1, "Email should be sent even with no papers when send_empty=true"
    _, _, body = sent[0]
    assert "text/html" in body
    receipt, manifest = delivery_files
    assert receipt.read_text() == "SMTP accepted\n"
    assert json.loads(manifest.read_text(encoding="utf-8")) == {
        "schema_version": 1,
        "date": "2026-12-29",
        "count": 0,
        "papers": [],
    }
