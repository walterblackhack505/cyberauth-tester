"""Synthetic lab accounts.

These are fake identities that only exist inside the in-process lab. Their
passwords are published in the UI on purpose: the tester verifies *protection
behaviour* with known credentials, it never tries to discover a password.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from ..config import get_settings
from ..security import hash_password, verify_password


@dataclass(frozen=True)
class SyntheticAccount:
    username: str
    password: str
    role: str
    mfa_enrolled: bool
    display_name: str


SYNTHETIC_ACCOUNTS: tuple[SyntheticAccount, ...] = (
    SyntheticAccount("alice.test", "Lab-Alice#2026", "user", False, "Alice (synthetic user)"),
    SyntheticAccount("bob.test", "Lab-Bob#2026", "user", False, "Bob (synthetic user)"),
    SyntheticAccount("carol.admin", "Lab-Carol#2026", "admin", True, "Carol (synthetic admin, MFA)"),
)

# Fixed, published wrong passwords used for failed-login checks. No wordlists.
FIXED_WRONG_PASSWORDS: tuple[str, ...] = tuple(f"wrong-password-{i:02d}" for i in range(1, 51))


@dataclass(frozen=True)
class _StoredCredential:
    account: SyntheticAccount
    salt: bytes
    digest: bytes


class AccountStore:
    def __init__(self, iterations: int):
        self.iterations = iterations
        self._by_name: dict[str, _StoredCredential] = {}
        for acc in SYNTHETIC_ACCOUNTS:
            salt, digest = hash_password(acc.password, iterations)
            self._by_name[acc.username] = _StoredCredential(acc, salt, digest)
        # Used to burn the same CPU time when a user does not exist.
        self._dummy_salt, self._dummy_digest = hash_password("dummy-password-not-used", iterations)

    def get(self, username: str) -> SyntheticAccount | None:
        cred = self._by_name.get(username.lower())
        return cred.account if cred else None

    def verify(self, username: str, password: str) -> bool:
        cred = self._by_name.get(username.lower())
        if cred is None:
            return False
        return verify_password(password, cred.salt, cred.digest, self.iterations)

    def burn_dummy(self, password: str) -> None:
        verify_password(password, self._dummy_salt, self._dummy_digest, self.iterations)


@lru_cache
def get_account_store() -> AccountStore:
    return AccountStore(get_settings().lab_hash_iterations)
