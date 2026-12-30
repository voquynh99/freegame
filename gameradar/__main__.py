from .runner import main
from .http import NetworkError
import sys

try:
    raise SystemExit(main())
except (NetworkError, ValueError, OSError, KeyError) as exc:
    print(f"❌ {exc}", file=sys.stderr)
    raise SystemExit(2)
