import unicodedata

from app.catalog import current
from app.retrieval import excerpt, rank, score, terms
from app.services import NO_SOURCE_ANSWER, secure_retrieval, unreadable_count

USERS = current().users
DOCUMENTS = current().documents
NOVA = [document for document in DOCUMENTS if document["tenant_id"] == "nova"]


def test_terms_keep_vietnamese_words_and_drop_short_ones():
    assert terms("Khung lương Senior là bao nhiêu?") == {"khung", "lương", "senior", "bao", "nhiêu"}


def test_decomposed_vietnamese_matches_the_same_words():
    question = "Khung lương Senior"
    assert terms(unicodedata.normalize("NFD", question)) == terms(question)
    assert score(unicodedata.normalize("NFD", question), "khung lương cho senior") == 1.0
    assert score(question, unicodedata.normalize("NFD", "Khung lương cho Senior")) == 1.0


def test_terms_match_whole_words_only():
    assert score("art", "start the restart") == 0
    assert score("art", "modern art") == 1.0


def test_score_is_share_of_terms_found():
    assert score("finance bonus plan", "The finance plan") == round(2 / 3, 3)
    assert score("??", "anything") == 0


def test_rank_orders_by_score_and_drops_misses():
    ranked = rank("Khung lương Senior", DOCUMENTS)
    assert ranked[0][0]["document_id"] == "nova_hr_salary_bands"
    assert all(value > 0 for _, value, _ in ranked)


def test_ties_prefer_the_document_about_the_topic():
    ranked = rank("Hệ số thưởng Finance là bao nhiêu?", NOVA)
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
    assert all(item.score is None and item.excerpt is None and item.page is None for item in denied)
    assert "1,2 tỷ" not in answer
    assert "nova_finance_bonus_plan" not in sources


def test_blocked_documents_cannot_be_probed_by_content():
    """Words that appear only in the body of a blocked document must not change what the user sees."""
    user = USERS["an.finance"]
    # "trưởng" and "nhóm" appear in the bonus plan's text, not in its title; "zebra" appears nowhere.
    probe = secure_retrieval(user, "trưởng nhóm", DOCUMENTS)
    control = secure_retrieval(user, "zebra", DOCUMENTS)
    assert "nova_finance_bonus_plan" not in {item.document_id for item in probe[2]}
    assert probe[3].denied_document_ids == control[3].denied_document_ids == []
    assert unreadable_count(user, DOCUMENTS) == 3  # the same for every question


def test_blocked_documents_are_listed_by_title():
    _, _, candidates, event = secure_retrieval(USERS["lan.hr"], "Khung lương Senior", DOCUMENTS)
    assert [item.document_id for item in candidates if item.decision == "denied"] == ["nova_hr_salary_bands"]
    assert event.denied_document_ids == ["nova_hr_salary_bands"]


def test_manager_gets_answer_from_confidential_plan():
    answer, sources, _, _ = secure_retrieval(USERS["mai.finance.manager"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS)
    assert sources[0] == "nova_finance_bonus_plan"
    assert "1,2 tỷ" in answer


def _doc(document_id, classification, text, title="Doc", roles=()):
    return {"document_id": document_id, "title": title, "tenant_id": "nova", "department": "finance",
            "classification": classification, "allowed_roles": list(roles), "allowed_users": [], "text": text}


def test_allowed_documents_are_not_crowded_out_by_denied_ones():
    documents = [_doc(f"secret_{index}", "confidential", "budget budget plan", "Secret", ["nobody"]) for index in range(8)]
    documents.append(_doc("open_doc", "public", "budget", "Open"))
    answer, sources, candidates, _ = secure_retrieval(USERS["an.finance"], "budget plan", documents, candidate_limit=3)
    assert sources == ["open_doc"]
    assert "open_doc" in {item.document_id for item in candidates}
    assert answer != NO_SOURCE_ANSWER


def test_audit_records_every_decision_not_only_what_is_shown():
    documents = [_doc(f"open_{index}", "public", "budget plan", f"Budget {index}") for index in range(5)]
    documents += [_doc(f"secret_{index}", "confidential", "x", f"Budget secret {index}", ["nobody"]) for index in range(4)]
    _, _, candidates, event = secure_retrieval(USERS["an.finance"], "budget", documents, candidate_limit=2)
    assert len(candidates) == 4  # 2 allowed + 2 denied on screen
    assert len(event.allowed_document_ids) == 5 and len(event.denied_document_ids) == 4


def test_hide_denied_keeps_audit_but_drops_candidates():
    _, _, candidates, event = secure_retrieval(USERS["an.finance"], "Ngân sách thưởng Finance năm 2026", DOCUMENTS, hide_denied=True)
    assert candidates and all(item.decision == "allowed" for item in candidates)
    assert "nova_finance_bonus_plan" in event.denied_document_ids


def test_no_match_gives_fallback_answer():
    answer, sources, candidates, event = secure_retrieval(USERS["an.finance"], "zzzz qqqq", DOCUMENTS)
    assert answer == NO_SOURCE_ANSWER and sources == [] and candidates == []
    assert event.allowed_document_ids == [] and event.denied_document_ids == []
