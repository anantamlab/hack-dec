"""Test-session safety: the tests never read the sealed holdout annotations.

The evaluator (versions 2 and 2.1) loads `annotations.holdout.json` when the environment variable
AUDIT_SEALED_DIR is set. A developer shell can have it set for the protected holdout evaluation. The
variable is removed here, at import, so that module-scoped fixtures are covered too.
"""
import os

os.environ.pop("AUDIT_SEALED_DIR", None)
