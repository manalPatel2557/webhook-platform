"""Key providers behind the KeyProvider port: local file in V1.0, OpenBao in V1.1 (FR-SEC-06).

`from_env` builds the provider every process uses:
- WEBHOOK_KEY_PROVIDER=local (default): the master key in WEBHOOK_MASTER_KEY_FILE.
- WEBHOOK_KEY_PROVIDER=openbao: OpenBao Transit at WEBHOOK_OPENBAO_URL, key
  WEBHOOK_OPENBAO_KEY (default `webhooks`), token in WEBHOOK_OPENBAO_TOKEN_FILE. If
  WEBHOOK_MASTER_KEY_FILE is also set, secrets the local key wrapped stay readable.
Either way, unwrapped data keys are cached for at most 5 minutes. Missing settings stop
start-up (fail closed, NFR-SEC-06).
"""

import os
from pathlib import Path

from webhooks.domain.ports import KeyProvider
from webhooks.security.key_provider.cache import CachingKeyProvider, KeyRing
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.security.key_provider.openbao import OpenBaoKeyProvider


def from_env() -> KeyProvider:
    kind = os.environ.get("WEBHOOK_KEY_PROVIDER", "local")
    if kind == "local":
        return CachingKeyProvider(LocalKeyProvider.from_file(os.environ["WEBHOOK_MASTER_KEY_FILE"]))
    if kind != "openbao":
        raise RuntimeError("WEBHOOK_KEY_PROVIDER must be local or openbao.")
    token = Path(os.environ["WEBHOOK_OPENBAO_TOKEN_FILE"]).read_text().strip()
    bao = OpenBaoKeyProvider(
        os.environ["WEBHOOK_OPENBAO_URL"], token, os.environ.get("WEBHOOK_OPENBAO_KEY", "webhooks")
    )
    local_file = os.environ.get("WEBHOOK_MASTER_KEY_FILE")
    others = [LocalKeyProvider.from_file(local_file)] if local_file else []
    return CachingKeyProvider(KeyRing(bao, others))
