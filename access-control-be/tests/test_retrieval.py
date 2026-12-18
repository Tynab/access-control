from app.catalog import DOCUMENTS, USERS
from app.retrieval import excerpt, rank, score, terms
from app.services import NO_SOURCE_ANSWER, secure_retrieval


def test_terms_keep_vietnamese_words_and_drop_short_ones():
    assert terms("Khung lương Senior là bao nhiêu?") == {"khung", "lương", "senior", "bao", "nhiêu"}


def test_score_is_share_of_terms_found():
    assert score("finance bonus plan", "The finance plan") == round(2 / 3, 3)
    assert score("??", "anything") == 0


def test_rank_orders_by_score_and_drops_misses():
    ranked = rank("Khung lương Senior", DOCUMENTS)
    assert ranked[0][0]["document_id"] == "nova_hr_salary_bands"
    assert all(value > 0 for _, value in ranked)


def test_ties_prefer_the_document_about_the_topic():
    ranked = rank("Hệ số thưởng Finance là bao nhiêu?", [d for d in DOCUMENTS if d["tenant_id"] == "nova"])
    assert ranked[0][0]["document_id"] == "nova_finance_bonus_plan"


def test_excerpt_truncates():
    assert excerpt("a  b", 10) == "a b"
    assert excerpt("x" * 20, 5) == "xxxxx..."


def test_other_tenants_documents_are_never_shown():
    _, sources, candidates, event = secure_retrieval(USERS["hoa.orion.finance"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS)
    ids = {item.document_id for item in candidates} | set(event.denied_document_ids) | set(sources)
    assert ids and all(document_id.startswith("orion_") for document_id in ids)


def test_denied_candidates_reveal_no_score_or_excerpt():
    answer, sources, candidates, _ = secure_retrieval(USERS["an.finance"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS)
    denied = [item for item in candidates if item.decision == "denied"]
    assert "nova_finance_bonus_plan" in {item.document_id for item in denied}
    assert all(item.score is None and item.excerpt is None for item in denied)
    assert "1,2 tỷ" not in answer
    assert "nova_finance_bonus_plan" not in sources


def test_manager_gets_answer_from_confidential_plan():
    answer, sources, _, _ = secure_retrieval(USERS["mai.finance.manager"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS)
    assert sources[0] == "nova_finance_bonus_plan"
    assert "1,2 tỷ" in answer


def test_allowed_documents_are_not_crowded_out_by_denied_ones():
    documents = [
        {"document_id": f"secret_{index}", "title": "Secret", "tenant_id": "nova", "department": "finance",
         "classification": "confidential", "allowed_roles": ["nobody"], "allowed_users": [],
         "text": "budget budget plan"}
        for index in range(8)
    ] + [{"document_id": "open_doc", "title": "Open", "tenant_id": "nova", "department": "all",
          "classification": "public", "allowed_roles": [], "allowed_users": [], "text": "budget"}]
    answer, sources, candidates, _ = secure_retrieval(USERS["an.finance"], "budget plan", documents, candidate_limit=3)
    assert sources == ["open_doc"]
    assert "open_doc" in {item.document_id for item in candidates}
    assert answer != NO_SOURCE_ANSWER


def test_hide_denied_keeps_audit_but_drops_candidates():
    _, _, candidates, event = secure_retrieval(USERS["an.finance"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS, hide_denied=True)
    assert candidates and all(item.decision == "allowed" for item in candidates)
    assert "nova_finance_bonus_plan" in event.denied_document_ids


def test_no_match_gives_fallback_answer():
    answer, sources, candidates, event = secure_retrieval(USERS["an.finance"], "zzzz qqqq", DOCUMENTS)
    assert answer == NO_SOURCE_ANSWER and sources == [] and candidates == []
    assert event.allowed_document_ids == [] and event.denied_document_ids == []
