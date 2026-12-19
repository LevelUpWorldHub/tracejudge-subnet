"""Chain backends. LocalChain (default) is an in-memory simulation; TestnetChain is the guarded seam for a real
Bittensor testnet subnet and refuses to run unless Mark has explicitly authorised it (see testnet.py)."""
from .base import ChainBackend
from .local import LocalChain

__all__ = ["ChainBackend", "LocalChain"]
