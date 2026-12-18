import pytest

from app.catalog import DOCUMENTS, USERS
from app.policy import decide


def doc(document_id: str) -> dict:
    return next(item for item in DOCUMENTS if item["document_id"] == document_id)


@pytest.mark.parametrize(
    ("user_id", "document_id", "allowed", "reason"),
    [
        ("hoa.orion.finance", "nova_finance_bonus_plan", False, "TENANT_MISMATCH"),
        ("tuan.nova.admin", "orion_company_handbook", False, "TENANT_MISMATCH"),
        ("tuan.nova.admin", "nova_hr_salary_bands", True, "TENANT_ADMIN"),
        ("an.finance", "nova_company_handbook", True, "PUBLIC_SAME_TENANT"),
        ("an.finance", "nova_finance_expense_policy", True, "SAME_DEPARTMENT"),
        ("an.finance", "nova_hr_leave_policy", False, "DEPARTMENT_MISMATCH"),
        ("mai.finance.manager", "nova_hr_salary_bands", True, "EXPLICIT_USER_GRANT"),
        ("binh.hr.manager", "nova_hr_salary_bands", True, "ROLE_MATCH"),
        ("mai.finance.manager", "nova_finance_bonus_plan", True, "ROLE_MATCH"),
        ("an.finance", "nova_finance_bonus_plan", False, "INSUFFICIENT_ROLE"),
        ("lan.hr", "nova_hr_salary_bands", False, "INSUFFICIENT_ROLE"),
    ],
)
def test_decision(user_id, document_id, allowed, reason):
    assert decide(USERS[user_id], doc(document_id)) == (allowed, reason)


def test_every_manifest_entry_loads():
    assert len({item["document_id"] for item in DOCUMENTS}) == len(DOCUMENTS)
    for item in DOCUMENTS:
        assert item["text"], item["document_id"]
        assert item["classification"] in {"public", "internal", "confidential", "restricted"}
