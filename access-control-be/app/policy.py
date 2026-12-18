from .schemas import User

CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")


def decide(user: User, document: dict) -> tuple[bool, str]:
    """Decide whether ``user`` may read ``document``. Returns (allowed, reason code).

    - public: everyone in the tenant.
    - internal: the document's department, plus anyone granted by user or role.
    - confidential: users or roles listed on the document, and tenant admins.
    - restricted: only users or roles listed on the document (need to know), not tenant admins.
    Tenant isolation always comes first; an unknown classification is denied.
    """
    if document["tenant_id"] != user.tenant_id:
        return False, "TENANT_MISMATCH"
    classification = document["classification"]
    if classification not in CLASSIFICATIONS:
        return False, "UNKNOWN_CLASSIFICATION"
    if classification == "public":
        return True, "PUBLIC_SAME_TENANT"
    if user.user_id in document.get("allowed_users", []):
        return True, "EXPLICIT_USER_GRANT"
    if set(user.roles).intersection(document.get("allowed_roles", [])):
        return True, "ROLE_MATCH"
    if classification == "restricted":
        return False, "NEED_TO_KNOW"
    if "tenant_admin" in user.roles:
        return True, "TENANT_ADMIN"
    if classification == "internal":
        return (True, "SAME_DEPARTMENT") if document["department"] == user.department else (False, "DEPARTMENT_MISMATCH")
    return False, "INSUFFICIENT_ROLE"
