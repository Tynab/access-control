import pytest

from app.catalog import current
from app.policy import decide

USERS = current().users
DOCUMENTS = current().documents


def doc(document_id: str) -> dict:
    return next(item for item in DOCUMENTS if item["document_id"] == document_id)


@pytest.mark.parametrize(
    ("user_id", "document_id", "allowed", "reason"),
    [
        ("hoa.orion.finance", "nova_finance_bonus_plan", False, "TENANT_MISMATCH"),
        ("tuan.nova.admin", "orion_company_handbook", False, "TENANT_MISMATCH"),
        ("tuan.nova.admin", "nova_finance_bonus_plan", True, "TENANT_ADMIN"),
        ("tuan.nova.admin", "nova_hr_leave_policy", True, "TENANT_ADMIN"),
        # Restricted documents are need-to-know: being tenant admin is not enough.
        ("tuan.nova.admin", "nova_hr_salary_bands", False, "NEED_TO_KNOW"),
        ("an.finance", "nova_company_handbook", True, "PUBLIC_SAME_TENANT"),
        ("an.finance", "nova_finance_expense_policy", True, "SAME_DEPARTMENT"),
        ("an.finance", "nova_hr_leave_policy", False, "DEPARTMENT_MISMATCH"),
        ("mai.finance.manager", "nova_hr_salary_bands", True, "EXPLICIT_USER_GRANT"),
        ("binh.hr.manager", "nova_hr_salary_bands", True, "ROLE_MATCH"),
        ("mai.finance.manager", "nova_finance_bonus_plan", True, "ROLE_MATCH"),
        ("an.finance", "nova_finance_bonus_plan", False, "INSUFFICIENT_ROLE"),
        ("lan.hr", "nova_hr_salary_bands", False, "NEED_TO_KNOW"),
    ],
)
def test_decision(user_id, document_id, allowed, reason):
    assert decide(USERS[user_id], doc(document_id)) == (allowed, reason)


def test_internal_documents_honour_user_and_role_grants():
    shared = {**doc("nova_hr_leave_policy"), "allowed_users": ["an.finance"], "allowed_roles": ["finance_manager"]}
    assert decide(USERS["an.finance"], shared) == (True, "EXPLICIT_USER_GRANT")
    assert decide(USERS["mai.finance.manager"], shared) == (True, "ROLE_MATCH")
    assert decide(USERS["lan.hr"], shared) == (True, "SAME_DEPARTMENT")


def test_unknown_classification_is_denied():
    typo = {**doc("nova_company_handbook"), "classification": "Public"}
    assert decide(USERS["tuan.nova.admin"], typo) == (False, "UNKNOWN_CLASSIFICATION")


def test_every_manifest_entry_loads():
    assert len({item["document_id"] for item in DOCUMENTS}) == len(DOCUMENTS)
    for item in DOCUMENTS:
        assert item["text"], item["document_id"]
        assert item["classification"] in {"public", "internal", "confidential", "restricted"}
